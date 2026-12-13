"""Allow administrators to curate the public stool colour palette."""

import sqlalchemy as sa
from alembic import op

revision = "add_stool_palette"
down_revision = "add_filament_supplier"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "filament",
        sa.Column(
            "available_for_stools",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )


def downgrade() -> None:
    op.drop_column("filament", "available_for_stools")
