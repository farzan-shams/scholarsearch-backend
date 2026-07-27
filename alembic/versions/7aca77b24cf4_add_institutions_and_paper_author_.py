from typing import Sequence, Union
 
from alembic import op
import sqlalchemy as sa

revision: str = '7aca77b24cf4'
down_revision: Union[str, Sequence[str], None] = '2068d83a5db8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:

    op.add_column('paper_authors', sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False))
    op.create_unique_constraint('uq_paper_authors_paper_author', 'paper_authors', ['paper_id', 'author_id'])

    op.drop_constraint('paper_authors_pkey', 'paper_authors', type_='primary')
    op.create_primary_key('paper_authors_pkey', 'paper_authors', ['id'])
 
    op.create_table('institutions',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('name', sa.String(), nullable=False),
    sa.Column('country_code', sa.String(length=2), nullable=True),
    sa.Column('ror_id', sa.String(), nullable=True),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('ror_id')
    )
    op.create_table('paper_author_institutions',
    sa.Column('paper_author_id', sa.UUID(), nullable=False),
    sa.Column('institution_id', sa.UUID(), nullable=False),
    sa.ForeignKeyConstraint(['institution_id'], ['institutions.id'], ),
    sa.ForeignKeyConstraint(['paper_author_id'], ['paper_authors.id'], ),
    sa.PrimaryKeyConstraint('paper_author_id', 'institution_id')
    )
 
 
def downgrade() -> None:
    op.drop_table('paper_author_institutions')
    op.drop_table('institutions')
    op.drop_constraint('paper_authors_pkey', 'paper_authors', type_='primary')
    op.create_primary_key('paper_authors_pkey', 'paper_authors', ['paper_id', 'author_id'])
    op.drop_constraint('uq_paper_authors_paper_author', 'paper_authors', type_='unique')
    op.drop_column('paper_authors', 'id')