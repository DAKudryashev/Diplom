"""drop_target_types

Revision ID: c928513140fc
Revises: 4be8bddfdc7c
Create Date: 2026-04-06 19:07:51.395098

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c928513140fc'
down_revision: Union[str, Sequence[str], None] = '4be8bddfdc7c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.drop_table('target_types')


def downgrade() -> None:
    """Downgrade schema."""
    raise NotImplementedError("Downgrade is not supported for this migration")
