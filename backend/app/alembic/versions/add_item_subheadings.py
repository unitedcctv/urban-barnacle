"""Add item.subheadings JSON column

Items can have zero or more sub headings stored as a JSON array of
strings. This migration is idempotent so it is safe on databases rebuilt
from scratch as well as existing ones.

Revision ID: add_item_subheadings
Revises: widen_item_description
"""
from alembic import op
import sqlalchemy as sa

revision = 'add_item_subheadings'
down_revision = 'widen_item_description'
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = inspector.get_table_names()

    if 'item' in existing_tables:
        item_columns = [c['name'] for c in inspector.get_columns('item')]
        if 'subheadings' not in item_columns:
            op.add_column('item', sa.Column('subheadings', sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column('item', 'subheadings')
