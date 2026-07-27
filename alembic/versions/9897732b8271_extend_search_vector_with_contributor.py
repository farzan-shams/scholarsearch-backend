from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa



revision: str = '9897732b8271'
down_revision: Union[str, Sequence[str], None] = '7aca77b24cf4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    op.add_column('papers', sa.Column('contributor_text', sa.Text(), nullable=True))
   
    op.execute("ALTER TABLE papers DROP COLUMN search_vector")
    op.execute(
        "ALTER TABLE papers ADD COLUMN search_vector tsvector "
        "GENERATED ALWAYS AS ("
        "setweight(to_tsvector('english', coalesce(title, '')), 'A') || "
        "setweight(to_tsvector('english', coalesce(abstract, '')), 'B') || "
        "setweight(to_tsvector('english', coalesce(contributor_text, '')), 'C')"
        ") STORED"
    )
    op.execute("CREATE INDEX ix_papers_search_vector ON papers USING GIN (search_vector)")


def downgrade() -> None:

    op.execute("ALTER TABLE papers DROP COLUMN search_vector")
    op.execute(
        "ALTER TABLE papers ADD COLUMN search_vector tsvector "
        "GENERATED ALWAYS AS ("
        "setweight(to_tsvector('english', coalesce(title, '')), 'A') || "
        "setweight(to_tsvector('english', coalesce(abstract, '')), 'B')"
        ") STORED"
    )
    op.execute("CREATE INDEX ix_papers_search_vector ON papers USING GIN (search_vector)")

    op.drop_column('papers', 'contributor_text')
