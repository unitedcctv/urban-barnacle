"""Add enquiry_analysis table for AI-assisted enquiry review.

Stores the structured extraction, draft reply, prompt version, token/cost
metrics and review/send state for each contact-form enquiry.

Revision ID: add_enquiry_analysis
Revises: item_materials_to_products
"""
import sqlalchemy as sa
from alembic import op

revision = "add_enquiry_analysis"
down_revision = "item_materials_to_products"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    if "enquiry_analysis" in inspector.get_table_names():
        return
    op.create_table(
        "enquiry_analysis",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "enquiry_id",
            sa.Uuid(),
            sa.ForeignKey("contactenquiry.id"),
            unique=True,
            nullable=False,
        ),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("extraction", sa.JSON(), nullable=True),
        sa.Column("draft_subject", sa.String(length=500), nullable=True),
        sa.Column("draft_body", sa.String(), nullable=True),
        sa.Column("prompt_version", sa.Integer(), nullable=True),
        sa.Column("model", sa.String(length=100), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("cost_usd", sa.Float(), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("error", sa.String(), nullable=True),
        sa.Column("reviewed_by", sa.Uuid(), sa.ForeignKey("user.id"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_enquiry_analysis_enquiry_id", "enquiry_analysis", ["enquiry_id"])


def downgrade() -> None:
    op.drop_index("ix_enquiry_analysis_enquiry_id", table_name="enquiry_analysis")
    op.drop_table("enquiry_analysis")
