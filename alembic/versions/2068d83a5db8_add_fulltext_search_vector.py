from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '2068d83a5db8'
down_revision: Union[str, Sequence[str], None] = '362abcef4e2a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    op.add_column('papers', sa.Column('search_vector', postgresql.TSVECTOR(), sa.Computed("setweight(to_tsvector('english', coalesce(title, '')), 'A') || setweight(to_tsvector('english', coalesce(abstract, '')), 'B')", persisted=True), nullable=True))

    op.execute("CREATE INDEX ix_papers_search_vector ON papers USING GIN (search_vector)")


def downgrade() -> None:

    op.execute("DROP INDEX IF EXISTS ix_papers_search_vector")
    op.drop_column('papers', 'search_vector')