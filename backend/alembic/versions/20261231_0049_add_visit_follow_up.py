"""为看房申请增加选房需求及跟进记录。

Revision ID: 20261231_0049
Revises: 20261231_0048

原记录统一按待跟进处理，保留已读状态。降级前请导出新增字段。
"""
import sqlalchemy as sa
from alembic import op

revision = "20261231_0049"
down_revision = "20261231_0048"
branch_labels = None
depends_on = None

_TABLE = "apartment_visit_messages"


def upgrade() -> None:
    """添加需求字段，历史申请的更新时间以原创建时间为准。"""
    with op.batch_alter_table(_TABLE) as batch:
        batch.add_column(sa.Column("unit_type_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("move_in_date", sa.Date(), nullable=True))
        batch.add_column(sa.Column("lease_months", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("follow_up_status", sa.String(16), server_default="pending", nullable=False))
        batch.add_column(sa.Column("follow_up_note", sa.String(500), nullable=True))
        batch.add_column(sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False,
        ))
        batch.create_foreign_key("fk_visit_unit_type", "unit_types", ["unit_type_id"], ["id"], ondelete="SET NULL")
        batch.create_check_constraint(
            "ck_visit_follow_up_status", "follow_up_status IN ('pending', 'contacted', 'scheduled', 'closed')",
        )
        batch.create_check_constraint("ck_visit_lease_months", "lease_months > 0")
    op.execute("UPDATE apartment_visit_messages SET updated_at = created_at")


def downgrade() -> None:
    """移除新增字段，保留原看房咨询及已读标识。"""
    with op.batch_alter_table(_TABLE) as batch:
        batch.drop_constraint("fk_visit_unit_type", type_="foreignkey")
        batch.drop_constraint("ck_visit_follow_up_status", type_="check")
        batch.drop_constraint("ck_visit_lease_months", type_="check")
        for column in ("unit_type_id", "move_in_date", "lease_months", "follow_up_status", "follow_up_note", "updated_at"):
            batch.drop_column(column)
