"""drop and recreate schema

Revision ID: 0bd29c33352c
Revises: bea7d83f7703
Create Date: 2026-04-08 13:10:31.237727

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0bd29c33352c'
down_revision: Union[str, Sequence[str], None] = 'bea7d83f7703'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("DROP SCHEMA public CASCADE;")
    op.execute("CREATE SCHEMA public;")

    current_rev = '0bd29c33352c'
    op.execute(f"CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL);")
    op.execute(f"INSERT INTO alembic_version (version_num) VALUES ('{current_rev}');")


def downgrade() -> None:
    """Downgrade schema."""
    pass
