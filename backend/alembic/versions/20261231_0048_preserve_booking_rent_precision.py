"""保留订单原币租金总额的小数位。

Revision ID: 20261231_0048
Revises: 20260813_0047

部署新后端前升级到此版本。历史整数金额原样保留，不能恢复曾经丢失的小数。
"""
import sqlalchemy as sa
from alembic import op

revision = "20261231_0048"
down_revision = "20260813_0047"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """沿用原币主单位，允许两位小数。"""
    with op.batch_alter_table("bookings") as batch:
        batch.alter_column("total_rent", existing_type=sa.Integer(), type_=sa.Numeric(14, 2))


def downgrade() -> None:
    """仅在全部历史金额可由旧整型字段无损表示时恢复旧类型。"""
    invalid = op.get_bind().scalar(sa.text("""
        SELECT COUNT(*) FROM bookings WHERE total_rent <> ROUND(total_rent)
           OR total_rent NOT BETWEEN -2147483648 AND 2147483647
    """))
    if invalid:
        raise RuntimeError("订单包含小数或超出旧整型范围的金额，无法无损降级。")
    with op.batch_alter_table("bookings") as batch:
        batch.alter_column("total_rent", existing_type=sa.Numeric(14, 2), type_=sa.Integer())
