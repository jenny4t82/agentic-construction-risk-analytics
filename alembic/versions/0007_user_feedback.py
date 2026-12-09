"""Append-only user feedback.

Revision ID: 0007_user_feedback
Revises: 0006_insurance_integrity

Adds one table. Downgrade drops it and every feedback entry; nothing else changes.
"""

from alembic import op
import sqlalchemy as sa

revision = "0007_user_feedback"
down_revision = "0006_insurance_integrity"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "user_feedback",
        sa.Column("feedback_id", sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("user_accounts.user_id", ondelete="RESTRICT"), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("target", sa.String(length=32), nullable=False),
        sa.Column("comment", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "category IN ('satisfied', 'area_to_improve', 'not_satisfied', 'problem_not_addressed')",
            name="ck_user_feedback_category",
        ),
        sa.CheckConstraint(
            "target IN ('compliance', 'insurance', 'reporting', 'safety_agent', 'observations')",
            name="ck_user_feedback_target",
        ),
        sa.CheckConstraint("comment IS NULL OR length(comment) <= 500", name="ck_user_feedback_comment_length"),
    )
    op.create_index("ix_user_feedback_created_at", "user_feedback", ["created_at"])


def downgrade():
    op.drop_index("ix_user_feedback_created_at", table_name="user_feedback")
    op.drop_table("user_feedback")
