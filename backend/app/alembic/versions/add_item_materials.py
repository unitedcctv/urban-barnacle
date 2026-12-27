"""Add item.materials JSON column

Items can be assigned filament material types so the item page can show
the colours available for each material. This migration is idempotent so
it is safe on databases rebuilt from scratch as well as existing ones.

Revision ID: add_item_materials
Revises: drop_item_colour_picker
"""
from alembic import op
import sqlalchemy as sa

revision = 'add_item_materials'
down_revision = 'drop_item_colour_picker'
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = inspector.get_table_names()

    if 'item' in existing_tables:
        item_columns = [c['name'] for c in inspector.get_columns('item')]
        if 'materials' not in item_columns:
            op.add_column('item', sa.Column('materials', sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column('item', 'materials')
