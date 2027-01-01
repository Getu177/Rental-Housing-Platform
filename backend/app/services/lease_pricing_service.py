"""租期价格计算服务 — 根据户型 UnitType、入住日期、汇率生成不可变价格快照。"""
import calendar
from datetime import date, datetime, timezone
from decimal import Decimal
from pydantic import BaseModel

from app.services.exchange_rate_service import ExchangeRateService
from app.core.config import get_settings


class Money(BaseModel):
    currency: str = "CNY"
    minor_units: int = 0
    minor_unit_exponent: int = 2
    decimal: str = "0.00"


class FeeBucket(BaseModel):
    local: Money = Money()
    cny: Money = Money()


class PriceSet(BaseModel):
    # deposit/service_fee 为历史快照兼容键；新接口请使用 booking_deposit。
    booking_deposit: FeeBucket = FeeBucket()
    deposit: FeeBucket = FeeBucket()
    service_fee: FeeBucket = FeeBucket()
    monthly_rent: FeeBucket = FeeBucket()
    amount_due_now: FeeBucket = FeeBucket()
    rent_total: FeeBucket = FeeBucket()


class PricingOption(BaseModel):
    months: int
    end_date: str
    prices: PriceSet


class LeasePricing(BaseModel):
    property_id: int
    calculation_date: str
    move_in_date: str
    local_currency: str
    exchange_rate_to_cny: str
    exchange_rate_at: str
    exchange_rate_source: str = "platform snapshot"
    options: list[PricingOption]


def pricing_notice(unit_type) -> str | None:
    """未确认计价规则的房型可以展示原价，但不能生成月租报价或订单。"""
    period = getattr(unit_type, "rent_period", "monthly")
    if getattr(period, "value", period) != "monthly":
        return "该户型按周或其他周期计租，暂不支持在线预订，请联系顾问确认租期和总价。"
    if not getattr(unit_type, "currency", None) or not unit_type.base_rent or unit_type.base_rent <= 0:
        return "该户型租金或币种待核实，请联系顾问确认。"
    return None


class LeasePricingService:
    """根据房源、租期计算价格选项。"""

    @staticmethod
    def add_calendar_months(start: date, months: int) -> date:
        """添加自然月（1月31日 + 1月 = 2月28/29日）。"""
        month = start.month - 1 + months
        year = start.year + month // 12
        month = month % 12 + 1
        day = min(start.day, calendar.monthrange(year, month)[1])
        return date(year, month, day)

    @staticmethod
    async def calculate(
        unit_type, move_in_date_str: str | date, *, lease_months: int | None = None,
    ) -> LeasePricing:
        """为指定 UnitType 和入住日期生成价格选项。"""
        notice = pricing_notice(unit_type)
        if notice:
            raise ValueError(notice)
        move_in = date.fromisoformat(move_in_date_str) if isinstance(move_in_date_str, str) else move_in_date_str

        # 直接从 UnitType 读取价格
        monthly = Decimal(str(unit_type.base_rent)).quantize(Decimal("0.01"))
        currency = str(unit_type.currency).strip().upper()
        quote = await ExchangeRateService.quote_to_cny(currency)
        min_stay = int(getattr(unit_type, "min_stay_months", 3) or 3)
        settings = get_settings()
        booking_deposit_cny = settings.booking_deposit_amount_cny
        booking_deposit_minor = int(booking_deposit_cny * 100)

        # 租期选项：基于最短租期生成（最少3个月起步）
        min_months = max(3, min_stay)
        candidate_months = [3, 6, 9, 12, 24]
        term_months = [m for m in candidate_months if m >= min_months]
        if not term_months:
            term_months = [min_months]

        # 保存实际选择的自定义租期，避免订单与合同重新拼算金额。
        if lease_months is not None and lease_months not in term_months:
            if lease_months < max(1, min_stay):
                raise ValueError(f"租期至少为 {min_stay} 个月")
            term_months = sorted([*term_months, lease_months])

        options = []
        for months in term_months:
            end = LeasePricingService.add_calendar_months(move_in, months)
            rent_total = monthly * months

            def _mk(amount: Decimal | int, target_currency: str = currency) -> Money:
                return Money(
                    currency=target_currency,
                    minor_units=int(amount * 100),
                    minor_unit_exponent=2,
                    decimal=f"{amount:.2f}",
                )

            def _cny(amount: Decimal | int) -> Money:
                converted = (Decimal(amount) * quote.rate_to_cny).quantize(Decimal("0.01"))
                return Money(
                    currency="CNY",
                    minor_units=int(converted * 100),
                    minor_unit_exponent=2,
                    decimal=f"{converted:.2f}",
                )

            booking_deposit = Money(
                currency=settings.booking_deposit_currency,
                minor_units=booking_deposit_minor,
                minor_unit_exponent=2,
                decimal=f"{booking_deposit_cny:.2f}",
            )

            options.append(PricingOption(
                months=months,
                end_date=end.isoformat(),
                prices=PriceSet(
                    booking_deposit=FeeBucket(local=booking_deposit, cny=booking_deposit),
                    # 历史字段不再表示房屋押金，仅镜像预订金以兼容旧客户端。
                    deposit=FeeBucket(local=booking_deposit, cny=booking_deposit),
                    service_fee=FeeBucket(local=_mk(0), cny=_cny(0)),
                    monthly_rent=FeeBucket(local=_mk(monthly), cny=_cny(monthly)),
                    amount_due_now=FeeBucket(local=booking_deposit, cny=booking_deposit),
                    rent_total=FeeBucket(local=_mk(rent_total), cny=_cny(rent_total)),
                ),
            ))

        return LeasePricing(
            property_id=unit_type.id,
            calculation_date=datetime.now(timezone.utc).date().isoformat(),
            move_in_date=move_in.isoformat(),
            local_currency=currency,
            exchange_rate_to_cny=str(quote.rate_to_cny),
            exchange_rate_at=quote.quoted_at.isoformat(),
            exchange_rate_source=quote.source,
            options=options,
        )
