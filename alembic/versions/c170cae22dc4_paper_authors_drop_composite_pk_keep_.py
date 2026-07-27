"""paper_authors: drop composite pk, keep surrogate id

Revision ID: c170cae22dc4
Revises: d4d0d41cc9dd
Create Date: 2026-07-27 18:54:53.787410

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c170cae22dc4'
down_revision: Union[str, Sequence[str], None] = 'd4d0d41cc9dd'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
