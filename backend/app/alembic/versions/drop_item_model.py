"""Drop item.model column

3MF model uploads were removed from the domain model.
This migration is idempotent so it is safe on databases rebuilt from
scratch as well as existing ones.

Revision ID: drop_item_model
Revises: add_item_colour_picker
"""
from alembic import op
import sqlalchemy as sa

revision = 'drop_item_model'
down_revision = 'add_item_colour_picker'
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = inspector.get_table_names()

    if 'item' in existing_tables:
        item_columns = [c['name'] for c in inspector.get_columns('item')]
        if 'model' in item_columns:
            op.drop_column('item', 'model')


def downgrade() -> None:
    # Destructive migration: model data cannot be restored.
    pass
