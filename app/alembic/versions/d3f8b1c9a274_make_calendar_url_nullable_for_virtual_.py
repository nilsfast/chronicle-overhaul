"""make calendar url nullable for virtual calendars

Revision ID: d3f8b1c9a274
Revises: 99f6afe374f8
Create Date: 2026-08-02 00:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "d3f8b1c9a274"
down_revision: Union[str, Sequence[str], None] = "99f6afe374f8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.alter_column(
        "calendars", "url", existing_type=sa.String(length=2048), nullable=True
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.alter_column(
        "calendars", "url", existing_type=sa.String(length=2048), nullable=False
    )
