"""Add append-only compliance configuration, evaluation, and review records.

Revision ID: 0004_compliance_management
Revises: 0003_alert_dismissed_at
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0004_compliance_management"
down_revision = "0003_alert_dismissed_at"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "work_area_policy_assignments",
        sa.Column("assignment_id", sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column("work_area", sa.Text(), nullable=False),
        sa.Column("work_area_key", sa.String(255), nullable=False),
        sa.Column("rule_id", sa.String(16), nullable=False),
        sa.Column("policy_version", sa.String(64), nullable=False),
        sa.Column("applicability", sa.String(24), nullable=False),
        sa.Column("source_reference", sa.Text(), nullable=False),
        sa.Column("required_components", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("supersedes_assignment_id", sa.BigInteger(), nullable=True),
        sa.Column("configured_by_user_id", sa.String(36), nullable=False),
        sa.Column("configured_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("verification_state", sa.String(24), nullable=False, server_default="unverified"),
        sa.Column("verified_by_user_id", sa.String(36), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("applicability IN ('applicable', 'not_applicable')", name="ck_work_area_policy_applicability"),
        sa.CheckConstraint("verification_state IN ('unverified', 'verified')", name="ck_work_area_policy_verification"),
        sa.CheckConstraint("revision >= 1", name="ck_work_area_policy_revision"),
        sa.UniqueConstraint("work_area_key", "rule_id", "policy_version", "revision", name="uq_work_area_policy_revision"),
        sa.ForeignKeyConstraint(["supersedes_assignment_id"], ["work_area_policy_assignments.assignment_id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["configured_by_user_id"], ["user_accounts.user_id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["verified_by_user_id"], ["user_accounts.user_id"], ondelete="RESTRICT"),
    )
    op.create_index("ix_work_area_policy_assignments_work_area_key", "work_area_policy_assignments", ["work_area_key"])
    op.create_index("ix_work_area_policy_assignments_rule_id", "work_area_policy_assignments", ["rule_id"])

    op.create_table(
        "compliance_evaluations",
        sa.Column("evaluation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("observation_id", sa.String(255), nullable=False),
        sa.Column("work_area", sa.Text(), nullable=True),
        sa.Column("policy_version", sa.String(64), nullable=False),
        sa.Column("evaluation_status", sa.String(24), nullable=False),
        sa.Column("idempotency_key", sa.String(64), nullable=False),
        sa.Column("request_fingerprint", sa.String(64), nullable=False),
        sa.Column("created_by_user_id", sa.String(36), nullable=False),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("event_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.CheckConstraint("evaluation_status IN ('completed', 'needs_review')", name="ck_compliance_evaluation_status"),
        sa.PrimaryKeyConstraint("evaluation_id"),
        sa.UniqueConstraint("created_by_user_id", "idempotency_key", name="uq_compliance_eval_actor_idempotency"),
        sa.ForeignKeyConstraint(["observation_id"], ["observations.observation_id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["user_accounts.user_id"], ondelete="RESTRICT"),
    )
    op.create_index("ix_compliance_evaluations_observation_id", "compliance_evaluations", ["observation_id"])

    op.create_table(
        "compliance_evaluation_results",
        sa.Column("evaluation_result_id", sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column("evaluation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("rule_id", sa.String(16), nullable=False),
        sa.Column("policy_version", sa.String(64), nullable=False),
        sa.Column("check_id", sa.String(64), nullable=False),
        sa.Column("result", sa.String(24), nullable=False),
        sa.Column("review_required", sa.Boolean(), nullable=False),
        sa.Column("snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.CheckConstraint("result IN ('Pass', 'Violation', 'Needs Review', 'Not Applicable')", name="ck_compliance_result_value"),
        sa.ForeignKeyConstraint(["evaluation_id"], ["compliance_evaluations.evaluation_id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("evaluation_id", "check_id", name="uq_compliance_eval_check"),
    )
    op.create_index("ix_compliance_evaluation_results_evaluation_id", "compliance_evaluation_results", ["evaluation_id"])
    op.create_index("ix_compliance_evaluation_results_rule_id", "compliance_evaluation_results", ["rule_id"])

    op.create_table(
        "compliance_reviews",
        sa.Column("review_id", sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column("evaluation_result_id", sa.BigInteger(), nullable=False),
        sa.Column("reviewer_user_id", sa.String(36), nullable=False),
        sa.Column("decision", sa.String(24), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("evidence_reference", sa.Text(), nullable=True),
        sa.Column("idempotency_key", sa.String(64), nullable=False),
        sa.Column("request_fingerprint", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("decision IN ('approved', 'rejected', 'more_evidence')", name="ck_compliance_review_decision"),
        sa.ForeignKeyConstraint(["evaluation_result_id"], ["compliance_evaluation_results.evaluation_result_id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reviewer_user_id"], ["user_accounts.user_id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("reviewer_user_id", "idempotency_key", name="uq_compliance_review_actor_idempotency"),
    )
    op.create_index("ix_compliance_reviews_evaluation_result_id", "compliance_reviews", ["evaluation_result_id"])


def downgrade() -> None:
    op.drop_index("ix_compliance_reviews_evaluation_result_id", table_name="compliance_reviews")
    op.drop_table("compliance_reviews")
    op.drop_index("ix_compliance_evaluation_results_rule_id", table_name="compliance_evaluation_results")
    op.drop_index("ix_compliance_evaluation_results_evaluation_id", table_name="compliance_evaluation_results")
    op.drop_table("compliance_evaluation_results")
    op.drop_index("ix_compliance_evaluations_observation_id", table_name="compliance_evaluations")
    op.drop_table("compliance_evaluations")
    op.drop_index("ix_work_area_policy_assignments_rule_id", table_name="work_area_policy_assignments")
    op.drop_index("ix_work_area_policy_assignments_work_area_key", table_name="work_area_policy_assignments")
    op.drop_table("work_area_policy_assignments")
