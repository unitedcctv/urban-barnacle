"""Widen item.description to unbounded text

The 255-char limit on item descriptions was removed; the column becomes
TEXT so descriptions of any length can be stored.

Revision ID: widen_item_description
Revises: drop_item_model
"""
from alembic import op
import sqlalchemy as sa

revision = 'widen_item_description'
down_revision = 'drop_item_model'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column('item', 'description', type_=sa.Text())


def downgrade() -> None:
    # Existing values longer than 255 chars will fail to narrow back.
    op.alter_column('item', 'description', type_=sa.String(length=255))
