"""Enforce Insurance source relationships and append-only history.

Revision ID: 0006_insurance_integrity
Revises: 0005_insurance_persistence

Existing snapshots are never rewritten. Invalid legacy links/revision metadata
abort the transactional upgrade for explicit repair planning.
"""

from alembic import op
import sqlalchemy as sa

revision = "0006_insurance_integrity"
down_revision = "0005_insurance_persistence"
branch_labels = None
depends_on = None

HISTORY_TABLES = (
    "insurance_assessment_snapshots", "insurance_incident_draft_revisions", "insurance_human_reviews",
)


def upgrade():
    op.create_unique_constraint("uq_compliance_eval_observation", "compliance_evaluations", ["evaluation_id", "observation_id"])
    op.add_column("insurance_assessment_snapshots", sa.Column("draft_revision_number", sa.Integer(), nullable=True))
    # Populate only the new relational column from the original immutable input.
    # Missing, invalid, or dangling provenance fails the following constraints.
    op.execute("UPDATE insurance_assessment_snapshots SET draft_revision_number = (input_snapshot->>'draft_revision')::integer")
    op.alter_column("insurance_assessment_snapshots", "draft_revision_number", nullable=False)
    op.create_check_constraint("ck_insurance_assessment_draft_revision", "insurance_assessment_snapshots", "draft_revision_number >= 1")
    op.create_check_constraint("ck_insurance_compliance_observation", "insurance_assessment_snapshots", "compliance_evaluation_id IS NULL OR observation_id IS NOT NULL")
    op.create_foreign_key(
        "fk_insurance_compliance_observation", "insurance_assessment_snapshots", "compliance_evaluations",
        ["compliance_evaluation_id", "observation_id"], ["evaluation_id", "observation_id"], ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_insurance_assessment_draft_revision", "insurance_assessment_snapshots", "insurance_incident_draft_revisions",
        ["incident_id", "draft_revision_number"], ["incident_id", "revision_number"], ondelete="RESTRICT",
    )
    op.execute("""
        CREATE FUNCTION insurance_check_revision_input() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF NEW.input_snapshot->>'draft_revision' IS DISTINCT FROM NEW.draft_revision_number::text
             OR NOT EXISTS (
               SELECT 1 FROM insurance_incident_draft_revisions r
               WHERE r.incident_id=NEW.incident_id AND r.revision_number=NEW.draft_revision_number
                 AND r.draft_snapshot = NEW.input_snapshot - 'draft_revision'
             ) THEN
            RAISE EXCEPTION 'Insurance input does not match the referenced draft revision' USING ERRCODE='23514';
          END IF;
          RETURN NEW;
        END $$
    """)
    op.execute("""
        CREATE TRIGGER insurance_revision_input BEFORE INSERT ON insurance_assessment_snapshots
        FOR EACH ROW EXECUTE FUNCTION insurance_check_revision_input()
    """)
    op.execute("""
        CREATE FUNCTION insurance_reject_history_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          RAISE EXCEPTION 'Insurance history is append-only' USING ERRCODE='55000';
        END $$
    """)
    for table in HISTORY_TABLES:
        op.execute(f"CREATE TRIGGER insurance_history_immutable BEFORE UPDATE OR DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION insurance_reject_history_mutation()")
        op.execute(f"CREATE TRIGGER insurance_history_no_truncate BEFORE TRUNCATE ON {table} FOR EACH STATEMENT EXECUTE FUNCTION insurance_reject_history_mutation()")


def downgrade():
    # Remove only 0006 enforcement/derived metadata; original JSON/history stays.
    for table in HISTORY_TABLES:
        op.execute(f"DROP TRIGGER insurance_history_immutable ON {table}")
        op.execute(f"DROP TRIGGER insurance_history_no_truncate ON {table}")
    op.execute("DROP TRIGGER insurance_revision_input ON insurance_assessment_snapshots")
    op.execute("DROP FUNCTION insurance_reject_history_mutation()")
    op.execute("DROP FUNCTION insurance_check_revision_input()")
    for name in ("fk_insurance_assessment_draft_revision", "fk_insurance_compliance_observation"):
        op.drop_constraint(name, "insurance_assessment_snapshots", type_="foreignkey")
    for name in ("ck_insurance_assessment_draft_revision", "ck_insurance_compliance_observation"):
        op.drop_constraint(name, "insurance_assessment_snapshots", type_="check")
    op.drop_column("insurance_assessment_snapshots", "draft_revision_number")
    op.drop_constraint("uq_compliance_eval_observation", "compliance_evaluations", type_="unique")
