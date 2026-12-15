"""drop neon demo table

Revision ID: 89edc6b473ad
Revises: a0a9d2cbc640
Create Date: 2026-07-05 11:09:41.213599

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '89edc6b473ad'
down_revision: Union[str, Sequence[str], None] = 'a0a9d2cbc640'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Drop Neon's default demo table, if it's still there. Guarded with
    IF EXISTS so this migration is safe to run against any Neon branch —
    fresh branches, or ones where it's already been removed — instead of
    assuming it's always present."""
    op.execute("DROP TABLE IF EXISTS playing_with_neon")


def downgrade() -> None:
    """Recreate the demo table, matching Neon's default shape. Rarely
    run in practice — this is cosmetic, not app data."""
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS playing_with_neon (
            id SERIAL PRIMARY KEY,
            name TEXT NOT NULL,
            value REAL
        )
        """
    )