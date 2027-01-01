"""预约看房消息模型"""
from datetime import date, datetime, timezone

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.db.session import Base


class VisitMessage(Base):
    __tablename__ = "apartment_visit_messages"
    __table_args__ = (
        CheckConstraint(
            "follow_up_status IN ('pending', 'contacted', 'scheduled', 'closed')",
            name="ck_visit_follow_up_status",
        ),
        CheckConstraint("lease_months > 0", name="ck_visit_lease_months"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    apartment_id: Mapped[int] = mapped_column(ForeignKey("institutes.id", ondelete="CASCADE"), index=True, nullable=False)
    unit_type_id: Mapped[int | None] = mapped_column(
        ForeignKey("unit_types.id", ondelete="SET NULL", name="fk_visit_unit_type"),
    )
    move_in_date: Mapped[date | None] = mapped_column(Date)
    lease_months: Mapped[int | None] = mapped_column(Integer)
    guest_phone: Mapped[str] = mapped_column(String(32), nullable=False)
    guest_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    follow_up_status: Mapped[str] = mapped_column(String(16), server_default="pending", default="pending")
    follow_up_note: Mapped[str | None] = mapped_column(String(500))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=lambda: datetime.now(timezone.utc)
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
