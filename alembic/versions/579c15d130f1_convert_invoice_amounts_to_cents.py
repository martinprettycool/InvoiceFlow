"""convert invoice amounts to cents

Revision ID: 579c15d130f1
Revises: 1270a016d069
Create Date: 2026-12-17 07:50:49.837416

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '579c15d130f1'
down_revision: Union[str, Sequence[str], None] = '1270a016d069'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
