"""学生跨校区定位和看房联系方式回归。"""
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import HTTPException

from app.api.v1.routes.visit_messages import SubmitVisitApply, submit_visit_apply
from app.models.university import University


@pytest.mark.asyncio
async def test_university_id_ignores_popularity_and_preserves_zero(client, session_maker):
    async with session_maker() as db:
        db.add_all([
            University(id=i, name=f"Campus {i}", is_hot=i <= 50, is_active=i != 52,
                       latitude=51.54, longitude=0, aliases=["farcampus"] if i == 51 else [])
            for i in range(1, 53)
        ])
        await db.commit()

    url = "/api/v1/universities"
    assert 51 not in [u["id"] for u in (await client.get(url + "?limit=50")).json()]
    for query in ("?university_id=51&limit=1", "?q=FARcampus"):
        matches = (await client.get(url + query)).json()
        assert [u["id"] for u in matches] == [51]
        assert matches[0]["longitude"] == 0
    assert (await client.get(url + "?university_id=52")).json() == []
    assert (await client.get(url + "?university_id=999")).json() == []


@pytest.mark.asyncio
async def test_visit_international_number():
    session = SimpleNamespace(get=AsyncMock(return_value=SimpleNamespace(id=3, bm_id=1)),
                              add=Mock(), flush=AsyncMock(), commit=AsyncMock())
    await submit_visit_apply(SubmitVisitApply(apartmentId=3, guestPhone="+44 7700 900-123"), session)
    assert session.add.call_args_list[0].args[0].guest_phone == "+447700900123"
    for value in ("+", "+00001234", "123", "1381234567A"):
        with pytest.raises(HTTPException):
            await submit_visit_apply(SubmitVisitApply(apartmentId=3, guestPhone=value), session)
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_london_calendar_matches_move_in_validation(client, session_maker, monkeypatch):
    """跨月占用、取消订单、伦敦本地跨日与到期日不应在两个接口出现不同结果。"""
    from datetime import date, datetime, timezone
    from zoneinfo import ZoneInfo

    from app.models.booking import Booking, BookingStatus
    from app.models.institute import Institute
    from app.models.unit_type import UnitType, UnitTypeStatus
    from app.models.user import User
    from app.services.booking_availability_service import BookingAvailabilityService

    instant = datetime(2031, 8, 31, 21, tzinfo=timezone.utc)
    monkeypatch.setattr(BookingAvailabilityService, "local_today",
                        staticmethod(lambda tz: instant.astimezone(ZoneInfo(tz)).date()))
    async with session_maker() as db:
        db.add(User(id=1, username="owner", role="landlord"))
        await db.flush()
        db.add(Institute(id=1, name="英国公寓", country="GB", created_by=1, status="active"))
        await db.flush()
        db.add(UnitType(id=1, institute_id=1, name="Studio", base_rent=1000,
                        has_vacancy=True, available_count=1, status=UnitTypeStatus.available))
        await db.flush()
        db.add_all([
            Booking(user_id=1, unit_type_id=1, scheduled_date="2031-09-02", lease_months=1,
                    status=BookingStatus.paid),
            Booking(user_id=1, unit_type_id=1, scheduled_date="2031-10-02", lease_months=1,
                    status=BookingStatus.cancelled),
        ])
        await db.commit()
    url = "/api/v1/unit-types/1"
    response = await client.get(url + "/booking-availability?year=2031&month=10")
    assert response.status_code == 200
    calendar = response.json()
    assert calendar["timezone"] == "Europe/London"
    assert calendar["local_today"] == "2031-08-31"
    assert calendar["blocked_dates"] == ["2031-10-01"]
    for day, valid in [("2031-08-30", False), ("2031-08-31", True), ("2031-10-01", False),
                       ("2031-10-02", True), ("2031-02-29", False), (123, False)]:
        result = await client.post(url + "/validate-booking-date", json={"move_in_date": day})
        assert result.status_code == 200
        assert result.json()["available"] is valid, (day, result.text)
