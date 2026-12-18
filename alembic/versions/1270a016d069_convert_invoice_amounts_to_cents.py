"""convert invoice amounts to cents

Revision ID: 1270a016d069
Revises: 8188bd2a54bd
Create Date: 2026-12-17 07:50:45.191194

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import text

MAX_BIGINT = 9223372036854775807
MAX_SAFE_AMOUNT = MAX_BIGINT // 100


# revision identifiers, used by Alembic.
revision: str = '1270a016d069'
down_revision: Union[str, Sequence[str], None] = '8188bd2a54bd'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    connection = op.get_bind()
    stmt = text("SELECT COUNT(*) FROM invoices WHERE amount > :max_amount")
    invalid_count = connection.scalar(stmt, {"max_amount": MAX_SAFE_AMOUNT})
    if invalid_count > 0:
        raise RuntimeError("Migration would cause monetary overflow")
    op.execute("UPDATE invoices SET amount = amount * 100")
    op.alter_column("invoices", "amount", new_column_name="amount_cents")


def downgrade() -> None:
    connection = op.get_bind()
    stmt = text("SELECT COUNT(*) FROM invoices WHERE amount_cents % 100 != 0")
    invalid_count = connection.scalar(stmt)

    if invalid_count > 0:
        raise RuntimeError("Downgrade would cause monetary precision loss")

    op.execute("UPDATE invoices SET amount_cents = amount_cents / 100")
    op.alter_column("invoices", "amount_cents", new_column_name="amount")
