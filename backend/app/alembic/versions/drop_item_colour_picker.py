"""Remove the item colour picker feature and its stored drafts/publications.

Picker images already uploaded to storage (the ``colour-pickers`` folder) are
not deleted by this migration.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "drop_item_colour_picker"
down_revision = "merge_filament_colours"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DROP TABLE IF EXISTS colourpickergarbage")
    op.execute("DROP TABLE IF EXISTS itemcolourpicker")


def downgrade() -> None:
    # Recreates empty tables only; dropped picker data cannot be restored.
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
