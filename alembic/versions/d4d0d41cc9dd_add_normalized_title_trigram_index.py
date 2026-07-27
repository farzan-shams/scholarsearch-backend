"""add normalized_title trigram index

Revision ID: d4d0d41cc9dd
Revises: 0ab4c395ddbb
Create Date: 2026-07-02 07:33:55.297913

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd4d0d41cc9dd'
down_revision: Union[str, Sequence[str], None] = '0ab4c395ddbb'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
 
    op.add_column(
        "papers",
        sa.Column(
            "normalized_title",
            sa.Text(),
            sa.Computed(
                "regexp_replace(lower(coalesce(title, '')), '[^a-z0-9\\s]', '', 'g')",
                persisted=True,
            ),
            nullable=True,
        ),
    )
 
    op.execute(
        "CREATE INDEX ix_papers_normalized_title_trgm "
        "ON papers USING gin (normalized_title gin_trgm_ops)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_papers_normalized_title_trgm")
    op.drop_column("papers", "normalized_title")
