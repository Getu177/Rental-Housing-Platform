"""户型可用性校验 — UnitType 中心的日期/租期冲突检查。"""
import calendar
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.booking import Booking, BookingStatus
from app.models.unit_type import UnitType
from app.services.lease_pricing_service import LeasePricingService
from app.services.listing_visibility import is_listable

_OCCUPIED = (
    BookingStatus.pending, BookingStatus.approved, BookingStatus.contract_ready,
    BookingStatus.contract_signed, BookingStatus.payment_pending, BookingStatus.payment_processing,
    BookingStatus.paid, BookingStatus.completed,
)


class BookingAvailabilityService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_unit_type(self, unit_type_id: int) -> UnitType | None:
        """按 ID 获取 UnitType，加载关联 Institute 信息。"""
        from sqlalchemy.orm import selectinload
        return await self.session.get(UnitType, unit_type_id, options=[selectinload(UnitType.institute)],
                                      populate_existing=True)

    async def get_property(self, unit_type_id: int):
        """兼容旧调用 — 等同于 get_unit_type。"""
        return await self.get_unit_type(unit_type_id)

    @staticmethod
    def timezone_for_country(country: str | None) -> str:
        """按公寓国家识别时区，未配置的地区沿用原有上海时区。"""
        code = (country or "").strip().upper()
        if code in {"UK", "GB", "GBR", "UNITED KINGDOM", "BRITAIN", "英国"}:
            return "Europe/London"
        return "Asia/Shanghai"

    @staticmethod
    def local_today(timezone_name: str) -> date:
        return datetime.now(ZoneInfo(timezone_name)).date()

    async def _occupied_intervals(self, unit_type_id: int) -> list[tuple[date, date]]:
        """与支付复核统一为含入住日、不含退租日。缺少租期时仅占用当天。"""
        rows = await self.session.scalars(select(Booking).where(
            Booking.unit_type_id == unit_type_id, Booking.status.in_(_OCCUPIED),
        ))
        intervals = []
        for booking in rows:
            if booking.contract_start and booking.contract_end:
                start, end = booking.contract_start, booking.contract_end
            else:
                try:
                    start = date.fromisoformat(booking.scheduled_date)
                except (TypeError, ValueError):
                    continue
                end = (LeasePricingService.add_calendar_months(start, booking.lease_months)
                       if booking.lease_months else start)
            intervals.append((start, end if end > start else start + timedelta(days=1)))
        return intervals

    async def has_conflicting_booking(self, unit_type_id: int, move_in: date) -> bool:
        intervals = await self._occupied_intervals(unit_type_id)
        return any(start <= move_in < end for start, end in intervals)

    async def get_month_availability(self, ut: UnitType, year: int, month: int) -> dict:
        """仅遍历本月内与已有订单重叠的部分。"""
        zone = self.timezone_for_country(ut.institute.country if ut.institute else None)
        first = date(year, month, 1)
        after = first + timedelta(days=calendar.monthrange(year, month)[1])
        blocked = set()
        for start, end in await self._occupied_intervals(ut.id):
            day = max(start, first)
            while day < min(end, after):
                blocked.add(day.isoformat())
                day += timedelta(days=1)
        return {
            "property_id": ut.id,
            "timezone": zone,
            "local_today": self.local_today(zone).isoformat(),
            "available_from": ut.available_from.isoformat() if ut.available_from else None,
            "blocked_dates": sorted(blocked),
        }

    async def validate(self, ut: UnitType, move_in_date_str: str | date) -> tuple[bool, str | None, str]:
        """统一校验预订日历、草稿和确认步骤的入住日。"""
        zone = self.timezone_for_country(ut.institute.country if ut.institute else None)
        try:
            move_in = (move_in_date_str if type(move_in_date_str) is date
                       else date.fromisoformat(move_in_date_str))
        except (ValueError, TypeError):
            return False, "日期格式不正确", zone
        if move_in < self.local_today(zone):
            return False, "入住日期不能早于房源所在地的今天", zone
        if not ut.has_vacancy or ut.available_count <= 0:
            return False, "该户型暂无空房", zone
        if not is_listable(ut):
            return False, "该户型当前不可预订", zone
        if ut.available_from and move_in < ut.available_from:
            return False, "入住日期早于房源可入住日期", zone
        if await self.has_conflicting_booking(ut.id, move_in):
            return False, "该日期已有有效预订，暂不可入住", zone
        return True, None, zone

    async def check_conflict(self, unit_type_id: int, move_in: date, lease_months: int) -> bool:
        """检查 UnitType 在给定租期内是否有冲突。"""
        end_date = LeasePricingService.add_calendar_months(move_in, lease_months)
        candidates = await self.session.scalars(
            select(Booking).where(
                Booking.unit_type_id == unit_type_id,
                Booking.status.in_([
                    BookingStatus.contract_signed, BookingStatus.payment_pending,
                    BookingStatus.payment_processing, BookingStatus.paid,
                ]),
            )
        )
        for b in candidates:
            if not b.scheduled_date or not b.lease_months:
                continue
            try:
                b_start = date.fromisoformat(b.scheduled_date)
                b_end = LeasePricingService.add_calendar_months(b_start, b.lease_months)
                if move_in < b_end and b_start < end_date:
                    return True
            except (ValueError, TypeError):
                continue
        return False
