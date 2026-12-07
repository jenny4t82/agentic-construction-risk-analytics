"""Add auditable insurance drafts, immutable reports, and review history.

Revision ID: 0005_insurance_persistence
Revises: 0004_compliance_management
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0005_insurance_persistence"
down_revision = "0004_compliance_management"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "insurance_incident_drafts",
        sa.Column("incident_id", sa.String(128), primary_key=True),
        sa.Column("observation_id", sa.String(255), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("draft_revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("severity_evidence", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("financial_inputs", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_by_user_id", sa.String(36), nullable=False),
        sa.Column("updated_by_user_id", sa.String(36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("draft_revision >= 1", name="ck_insurance_draft_revision"),
        sa.ForeignKeyConstraint(["observation_id"], ["observations.observation_id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["user_accounts.user_id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["user_accounts.user_id"], ondelete="RESTRICT"),
    )
    op.create_index("ix_insurance_incident_drafts_observation_id", "insurance_incident_drafts", ["observation_id"])

    op.create_table(
        "insurance_incident_draft_revisions",
        sa.Column("draft_revision_id", sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column("incident_id", sa.String(128), nullable=False),
        sa.Column("revision_number", sa.Integer(), nullable=False),
        sa.Column("mutation_type", sa.String(16), nullable=False),
        sa.Column("actor_user_id", sa.String(36), nullable=False),
        sa.Column("idempotency_key", sa.String(64), nullable=False),
        sa.Column("request_fingerprint", sa.String(64), nullable=False),
        sa.Column("draft_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("revision_number >= 1", name="ck_insurance_draft_revision_number"),
        sa.CheckConstraint("mutation_type IN ('created', 'updated')", name="ck_insurance_draft_mutation_type"),
        sa.ForeignKeyConstraint(["incident_id"], ["insurance_incident_drafts.incident_id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["user_accounts.user_id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("incident_id", "revision_number", name="uq_insurance_draft_revision"),
        sa.UniqueConstraint("actor_user_id", "idempotency_key", name="uq_insurance_draft_actor_idempotency"),
    )
    op.create_index("ix_insurance_incident_draft_revisions_incident_id", "insurance_incident_draft_revisions", ["incident_id"])

    op.create_table(
        "insurance_assessment_snapshots",
        sa.Column("assessment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("incident_id", sa.String(128), nullable=False),
        sa.Column("assessment_version", sa.Integer(), nullable=False),
        sa.Column("observation_id", sa.String(255), nullable=True),
        sa.Column("compliance_evaluation_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("report_schema_version", sa.String(64), nullable=False),
        sa.Column("severity_rule_version", sa.String(64), nullable=False),
        sa.Column("exposure_rule_version", sa.String(64), nullable=False),
        sa.Column("input_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("report_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("source_references", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_by_user_id", sa.String(36), nullable=False),
        sa.Column("idempotency_key", sa.String(64), nullable=False),
        sa.Column("request_fingerprint", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("assessment_version >= 1", name="ck_insurance_assessment_version"),
        sa.ForeignKeyConstraint(["incident_id"], ["insurance_incident_drafts.incident_id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["observation_id"], ["observations.observation_id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["compliance_evaluation_id"], ["compliance_evaluations.evaluation_id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["user_accounts.user_id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("assessment_id"),
        sa.UniqueConstraint("incident_id", "assessment_version", name="uq_insurance_assessment_version"),
        sa.UniqueConstraint("created_by_user_id", "idempotency_key", name="uq_insurance_assessment_actor_idempotency"),
    )
    op.create_index("ix_insurance_assessment_snapshots_incident_id", "insurance_assessment_snapshots", ["incident_id"])
    op.create_index("ix_insurance_assessment_snapshots_observation_id", "insurance_assessment_snapshots", ["observation_id"])
    op.create_index("ix_insurance_assessment_snapshots_compliance_evaluation_id", "insurance_assessment_snapshots", ["compliance_evaluation_id"])

    op.create_table(
        "insurance_human_reviews",
        sa.Column("review_id", sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column("assessment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("reviewer_user_id", sa.String(36), nullable=False),
        sa.Column("decision", sa.String(32), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("evidence_reference", sa.Text(), nullable=True),
        sa.Column("idempotency_key", sa.String(64), nullable=False),
        sa.Column("request_fingerprint", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "decision IN ('reviewed', 'more_information_required')",
            name="ck_insurance_human_review_decision",
        ),
        sa.ForeignKeyConstraint(["assessment_id"], ["insurance_assessment_snapshots.assessment_id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reviewer_user_id"], ["user_accounts.user_id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("reviewer_user_id", "idempotency_key", name="uq_insurance_review_actor_idempotency"),
    )
    op.create_index("ix_insurance_human_reviews_assessment_id", "insurance_human_reviews", ["assessment_id"])


def downgrade() -> None:
    op.drop_index("ix_insurance_human_reviews_assessment_id", table_name="insurance_human_reviews")
    op.drop_table("insurance_human_reviews")
    op.drop_index("ix_insurance_assessment_snapshots_compliance_evaluation_id", table_name="insurance_assessment_snapshots")
    op.drop_index("ix_insurance_assessment_snapshots_observation_id", table_name="insurance_assessment_snapshots")
    op.drop_index("ix_insurance_assessment_snapshots_incident_id", table_name="insurance_assessment_snapshots")
    op.drop_table("insurance_assessment_snapshots")
    op.drop_index("ix_insurance_incident_draft_revisions_incident_id", table_name="insurance_incident_draft_revisions")
    op.drop_table("insurance_incident_draft_revisions")
    op.drop_index("ix_insurance_incident_drafts_observation_id", table_name="insurance_incident_drafts")
    op.drop_table("insurance_incident_drafts")
