"""Add itemcolourpicker table for click-guided colour-zone recolouring.

Stores the normalized source image, per-zone mask asset URLs and the
editor recipe (sample points/tolerances) so masks can be regenerated.

The previous colour picker of the same table name was removed by the
drop_item_colour_picker migration, so the name is free again.

Revision ID: add_colour_zone_picker
Revises: add_enquiry_analysis
"""
import sqlalchemy as sa
from alembic import op

revision = "add_colour_zone_picker"
down_revision = "add_enquiry_analysis"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    if "itemcolourpicker" in inspector.get_table_names():
        return
    op.create_table(
        "itemcolourpicker",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "item_id",
            sa.Uuid(),
            sa.ForeignKey("item.id", ondelete="CASCADE"),
            unique=True,
            nullable=False,
        ),
        sa.Column("source_path", sa.String(length=500), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("zones", sa.JSON(), nullable=True),
        sa.Column("recipe", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_itemcolourpicker_item_id", "itemcolourpicker", ["item_id"])


def downgrade() -> None:
    op.drop_index("ix_itemcolourpicker_item_id", table_name="itemcolourpicker")
    op.drop_table("itemcolourpicker")
