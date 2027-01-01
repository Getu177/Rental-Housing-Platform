"""预约看房消息 API。"""
import re
from datetime import date, datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import and_, desc, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db_session, require_landlord
from app.models.institute import Institute, InstituteStatus
from app.models.unit_type import UnitType, UnitTypeStatus
from app.models.user import User
from app.models.visit_message import VisitMessage

router = APIRouter(prefix="/apartment", tags=["visit-messages"])


FollowUpStatus = Literal["pending", "contacted", "scheduled", "closed"]


class SubmitVisitApply(BaseModel):
    apartment_id: int = Field(..., alias="apartmentId")
    unit_type_id: int | None = Field(default=None, alias="unitTypeId", gt=0)
    move_in_date: date | None = Field(default=None, alias="moveInDate")
    lease_months: int | None = Field(default=None, alias="leaseMonths", ge=1, le=120, strict=True)
    guest_phone: str = Field(..., alias="guestPhone", min_length=1, max_length=32)
    guest_message: str = Field(default="", alias="guestMessage", max_length=500)


class VisitFollowUp(BaseModel):
    follow_up_status: FollowUpStatus
    follow_up_note: str | None = Field(default=None, max_length=500)


class VisitMessageRead(BaseModel):
    id: int
    apartment_id: int
    apartment_name: str | None = None
    unit_type_id: int | None = None
    unit_type_name: str | None = None
    move_in_date: date | None = None
    lease_months: int | None = None
    follow_up_status: FollowUpStatus
    follow_up_note: str | None = None
    updated_at: datetime
    guest_phone: str
    guest_message: str | None = None
    is_read: bool
    created_at: datetime
    model_config = {"from_attributes": True}

    @field_validator("created_at", "updated_at")
    @classmethod
    def with_timezone(cls, value: datetime) -> datetime:
        # SQLite 会丢失 UTC 时区标记，避免浏览器将其当成用户所在时区。
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _can_manage_apartment(apt: Institute | None, user: User) -> bool:
    """判断当前用户是否有权查看或处理该公寓的看房申请。"""
    if not apt:
        return False
    if user.role.value == "admin":
        return True
    return apt.created_by == user.id or apt.bm_id == user.id


@router.post("/submitVisitApply", status_code=201)
async def submit_visit_apply(data: SubmitVisitApply, session: AsyncSession = Depends(get_db_session)):
    """租客提交预约看房申请。"""
    apt = await session.get(Institute, data.apartment_id)
    if not apt or getattr(apt, "status", InstituteStatus.active) != InstituteStatus.active:
        raise HTTPException(400, "公寓不存在或已下架")
    if data.unit_type_id is not None:
        # 已租满的公开户型也可咨询，不接受其他公寓、已删除或下架的户型。
        unit_id = await session.scalar(select(UnitType.id).where(
            UnitType.id == data.unit_type_id,
            UnitType.institute_id == apt.id,
            UnitType.deleted_at.is_(None),
            UnitType.status != UnitTypeStatus.offline,
        ))
        if unit_id is None:
            raise HTTPException(422, "该户型不属于所选公寓或已下架，请重新选择")

    # 兼容大陆手机号与带国际区号的号码，统一存储，便于按号码查询。
    phone = re.sub(r"[ ()（）-]", "", data.guest_phone.strip())
    if not re.fullmatch(r"(?:1[3-9][0-9]{9}|[+][1-9][0-9]{6,14})", phone):
        raise HTTPException(400, "请填写大陆手机号或带 + 国际区号的电话号码")

    message = data.guest_message.strip()
    msg = VisitMessage(
        apartment_id=data.apartment_id,
        unit_type_id=data.unit_type_id,
        move_in_date=data.move_in_date,
        lease_months=data.lease_months,
        guest_phone=phone,
        guest_message=message or None,
    )
    session.add(msg)
    await session.flush()

    # 新申请优先通知负责 BM；没有 BM 时回退给公寓创建者。
    from app.models.notification import Notification, NotificationType

    # 联系方式和留言只保存在原申请，避免在通知或公共回执中重复披露。
    message_id = msg.id
    content = f"收到新的看房咨询 #{message_id}，请在咨询列表中查看并跟进。"
    session.add(Notification(
        user_id=apt.bm_id or apt.created_by,
        type=NotificationType.system,
        title="新的预约看房申请",
        content=content,
        body=content,
        entity_type="visit_message",
        entity_id=str(message_id),
        unit_type_id=None,
    ))

    await session.commit()
    return {"ok": True, "id": message_id, "message": "咨询已提交，公寓管理员将跟进您的需求。"}


def _message_query():
    """组装顾问列表和更新回执，户型移除后仍保留原咨询。"""
    return (
        select(VisitMessage, Institute.name, UnitType.name)
        .join(Institute, VisitMessage.apartment_id == Institute.id)
        .outerjoin(UnitType, and_(
            UnitType.id == VisitMessage.unit_type_id,
            UnitType.institute_id == VisitMessage.apartment_id,
        ))
    )


def _message_read(msg: VisitMessage, apartment_name: str, unit_type_name: str | None) -> VisitMessageRead:
    return VisitMessageRead.model_validate(msg).model_copy(
        update={"apartment_name": apartment_name, "unit_type_name": unit_type_name},
    )


async def _managed_message(session: AsyncSession, message_id: int, user: User) -> VisitMessage:
    """跟进和已读操作统一按当前公寓归属鉴权。"""
    msg = await session.get(VisitMessage, message_id)
    if not msg:
        raise HTTPException(404, "消息不存在")
    apt = await session.get(Institute, msg.apartment_id)
    if not _can_manage_apartment(apt, user):
        raise HTTPException(403, "无权操作")
    return msg


@router.get("/admin/getVisitMessageList", response_model=list[VisitMessageRead])
async def get_visit_message_list(
    apartment_id: int | None = Query(default=None, alias="apartmentId"),
    session: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(require_landlord),
):
    """管理员查看看房申请；不传 apartmentId 时返回自己负责的全部公寓。"""
    stmt = _message_query()
    if apartment_id is not None:
        apt = await session.get(Institute, apartment_id)
        if not _can_manage_apartment(apt, current_user):
            raise HTTPException(403, "无权查看该公寓的预约消息")
        stmt = stmt.where(VisitMessage.apartment_id == apartment_id)
    elif current_user.role.value != "admin":
        stmt = stmt.where(or_(Institute.created_by == current_user.id, Institute.bm_id == current_user.id))

    rows = await session.execute(stmt.order_by(desc(VisitMessage.created_at), desc(VisitMessage.id)))
    return [_message_read(*row) for row in rows]


@router.patch("/admin/visit-messages/{message_id}", response_model=VisitMessageRead)
async def update_visit_follow_up(
    message_id: int,
    data: VisitFollowUp,
    session: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(require_landlord),
) -> VisitMessageRead:
    """更新跟进状态，允许重新打开。省略备注予以保留，显式传空则清除。"""
    msg = await _managed_message(session, message_id, current_user)
    msg.follow_up_status = data.follow_up_status
    if "follow_up_note" in data.model_fields_set:
        msg.follow_up_note = (data.follow_up_note or "").strip() or None
    msg.updated_at = datetime.now(timezone.utc)
    await session.flush()
    row = (await session.execute(_message_query().where(VisitMessage.id == message_id))).one()
    result = _message_read(*row)
    await session.commit()
    return result


@router.put("/admin/markVisitMsgRead")
async def mark_visit_msg_read(
    message_id: int = Query(..., alias="messageId"),
    session: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(require_landlord),
):
    """将看房申请标记为已读。"""
    msg = await _managed_message(session, message_id, current_user)
    msg.is_read = True
    await session.commit()
    return {"ok": True}
