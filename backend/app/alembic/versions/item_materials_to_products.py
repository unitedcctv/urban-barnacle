"""Rename item.materials to item.products

Items are assigned Bambu product subtypes (e.g. "PLA Matte") rather than
generic material types, so the column is renamed to reflect what it holds.
Idempotent so it is safe on databases rebuilt from scratch as well as
existing ones.

Revision ID: item_materials_to_products
Revises: add_item_materials
"""
from alembic import op
import sqlalchemy as sa

revision = 'item_materials_to_products'
down_revision = 'add_item_materials'
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)

    if 'item' in inspector.get_table_names():
        item_columns = [c['name'] for c in inspector.get_columns('item')]
        if 'materials' in item_columns and 'products' not in item_columns:
            op.alter_column('item', 'materials', new_column_name='products')


def downgrade() -> None:
    op.alter_column('item', 'products', new_column_name='materials')
