"""预约看房申请接口测试。"""
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from sqlalchemy import select

from app.core.security import create_access_token
from app.models.institute import Institute, InstituteStatus
from app.models.unit_type import UnitType, UnitTypeStatus
from app.models.user import User, UserRole

from app.api.v1.routes.visit_messages import SubmitVisitApply, submit_visit_apply
from app.models.notification import Notification
from app.models.visit_message import VisitMessage


@pytest.mark.asyncio
async def test_submit_visit_apply_creates_message_and_notification():
    session = SimpleNamespace(
        get=AsyncMock(return_value=SimpleNamespace(id=254, bm_id=40, created_by=12)),
        add=Mock(),
        flush=AsyncMock(),
        commit=AsyncMock(),
    )
    data = SubmitVisitApply(apartmentId=254, guestPhone="13671721835", guestMessage="周六下午看房")

    result = await submit_visit_apply(data, session)

    assert result["ok"] is True
    added = [call.args[0] for call in session.add.call_args_list]
    assert any(isinstance(item, VisitMessage) for item in added)
    notification = next(item for item in added if isinstance(item, Notification))
    assert notification.user_id == 40
    assert notification.entity_type == "visit_message"
    assert notification.entity_id is not None
    assert notification.unit_type_id is None
    session.commit.assert_awaited_once()


_ROOT = "/api/v1/apartment"
_LIST = f"{_ROOT}/admin/getVisitMessageList"
_SUBMIT = f"{_ROOT}/submitVisitApply"


async def _seed_consultations(session_maker):
    """创建各角色测试账号和两栋公寓，接口仍使用正常的认证与权限依赖。"""
    async with session_maker() as db:
        users = {
            name: User(username=name, role=role) for name, role in (
                ("owner", UserRole.landlord), ("manager", UserRole.landlord),
                ("other", UserRole.landlord), ("admin", UserRole.admin), ("student", UserRole.tenant),
            )
        }
        db.add_all(users.values())
        await db.flush()
        db.add_all([
            Institute(id=1, name="甲公寓", created_by=users["owner"].id,
                      bm_id=users["manager"].id, status=InstituteStatus.active),
            Institute(id=2, name="乙公寓", created_by=users["other"].id, status=InstituteStatus.active),
        ])
        await db.flush()
        db.add_all([
            UnitType(id=1, name="朝南单间", base_rent=3000, institute_id=1),
            UnitType(id=2, name="其他公寓", base_rent=2000, institute_id=2),
            UnitType(id=3, name="已下架", base_rent=2500, institute_id=1, status=UnitTypeStatus.offline),
        ])
        await db.commit()
        return {
            name: {"Authorization": f"Bearer {create_access_token(str(user.id))}"}
            for name, user in users.items()
        }


@pytest.mark.asyncio
async def test_visit_follow_up_api(client, session_maker):
    """验证提交回执、跟进、关闭、重开、已读以及联系方式最小披露。"""
    headers = await _seed_consultations(session_maker)
    response = await client.post(_SUBMIT, json={
        "apartmentId": 1, "unitTypeId": 1, "guestPhone": "+44 7700 900-123", "guestMessage": "视频看房",
        "moveInDate": "2030-09-12", "leaseMonths": 9,
    })
    assert response.status_code == 201, response.text
    receipt = response.json()
    assert set(receipt) == {"id", "ok", "message"} and receipt["ok"] and receipt["id"]
    assert "视频看房" not in response.text and "7700" not in response.text
    async with session_maker() as db:
        notification = (await db.scalars(select(Notification))).one()
        assert notification.user_id == await db.scalar(select(User.id).where(User.username == "manager"))
        assert notification.entity_id == str(receipt["id"])
        for text in [notification.content, notification.body]:
            assert "视频看房" not in text and "7700" not in text

    first, = (await client.get(_LIST, headers=headers["manager"])).json()
    assert first["id"] == receipt["id"] and first["guest_phone"] == "+447700900123"
    assert first["guest_message"] == "视频看房" and first["apartment_name"] == "甲公寓"
    assert first["unit_type_id"] == 1 and first["unit_type_name"] == "朝南单间"
    assert first["move_in_date"] == "2030-09-12" and first["lease_months"] == 9
    assert first["follow_up_status"] == "pending" and first["follow_up_note"] is None
    assert first["updated_at"] and not first["is_read"]
    for key in ("created_at", "updated_at"):
        assert first[key].endswith(("Z", "+00:00"))
    patch = f"{_ROOT}/admin/visit-messages/{receipt['id']}"
    for role, status in [("manager", "contacted"), ("owner", "scheduled"), ("admin", "closed"), ("manager", "pending")]:
        body = {"follow_up_status": status}
        if status == "contacted":
            body["follow_up_note"] = "  已联系  "
        changed = await client.patch(patch, json=body, headers=headers[role])
        assert changed.status_code == 200, changed.text
        updated = changed.json()
        assert updated["id"] == receipt["id"] and updated["unit_type_name"] == first["unit_type_name"]
        assert updated["follow_up_status"] == status and updated["follow_up_note"] == "已联系"
        assert updated["updated_at"] != first["updated_at"] and not updated["is_read"]

    read = await client.put(f"{_ROOT}/admin/markVisitMsgRead", params={"messageId": receipt["id"]},
                            headers=headers["manager"])
    assert read.status_code == 200
    cleared = await client.patch(patch, headers=headers["manager"],
                                 json={"follow_up_status": "pending", "follow_up_note": None})
    assert cleared.json()["is_read"] and cleared.json()["follow_up_note"] is None
    latest, = (await client.get(_LIST, headers=headers["owner"], params={"apartmentId": 1})).json()
    assert latest["is_read"] and latest["follow_up_status"] == "pending" and latest["follow_up_note"] is None


@pytest.mark.asyncio
async def test_visit_scope_and_validation(client, session_maker):
    """跨公寓、下架户型、越权和非法状态不能写入；旧版请求仍可用。"""
    headers = await _seed_consultations(session_maker)
    legacy = {"apartmentId": 1, "guestPhone": "13800000000"}
    for invalid in [{"unitTypeId": 2}, {"unitTypeId": 3}, {"unitTypeId": 999},
                    {"moveInDate": "2030-02-30"}, {"leaseMonths": 0}, {"leaseMonths": 121}, {"leaseMonths": True}]:
        result = await client.post(_SUBMIT, json={**legacy, **invalid})
        assert result.status_code == 422, result.text

    receipt = await client.post(_SUBMIT, json=legacy)
    assert receipt.status_code == 201
    message_id = receipt.json()["id"]
    patch = f"{_ROOT}/admin/visit-messages/{message_id}"
    body = {"follow_up_status": "closed", "follow_up_note": "无权限"}
    assert (await client.patch(patch, json=body)).status_code == 401
    for role in ["student", "other"]:
        assert (await client.patch(patch, json=body, headers=headers[role])).status_code == 403
        assert (await client.put(f"{_ROOT}/admin/markVisitMsgRead", params={"messageId": message_id},
                                 headers=headers[role])).status_code == 403
    assert (await client.get(_LIST, headers=headers["other"])).json() == []
    assert (await client.get(_LIST, params={"apartmentId": 1}, headers=headers["other"])).status_code == 403
    for invalid in [{"follow_up_status": "invalid"}, {**body, "follow_up_note": "长" * 501}]:
        assert (await client.patch(patch, json=invalid, headers=headers["owner"])).status_code == 422
    only, = (await client.get(_LIST, headers=headers["owner"])).json()
    assert only["unit_type_id"] is None and only["move_in_date"] is None and only["lease_months"] is None
    assert only["follow_up_status"] == "pending" and only["follow_up_note"] is None and not only["is_read"]
