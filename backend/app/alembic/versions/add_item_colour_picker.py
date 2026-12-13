"""Persist editable and published item colour pickers."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "add_item_colour_picker"
down_revision = "add_stool_palette"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "itemcolourpicker",
        sa.Column("item_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("draft", sa.JSON(), nullable=True),
        sa.Column("published", sa.JSON(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["item_id"], ["item.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("item_id"),
    )
    op.create_table(
        "colourpickergarbage",
        sa.Column("key", sa.String(250), nullable=False),
        sa.PrimaryKeyConstraint("key"),
    )


def downgrade() -> None:
    op.drop_table("colourpickergarbage")
    op.drop_table("itemcolourpicker")
