"""Allow feedback about every page, not only the agent dashboards.

Revision ID: 0008_feedback_all_pages
Revises: 0007_user_feedback

Replaces only the user_feedback target CHECK constraint. Existing rows already use
values from the new list, so no data changes. Downgrade restores the narrower list
and refuses to run (changing nothing) while any row uses one of the new pages.
"""

from alembic import op
import sqlalchemy as sa

revision = "0008_feedback_all_pages"
down_revision = "0007_user_feedback"
branch_labels = None
depends_on = None

CONSTRAINT = "ck_user_feedback_target"
OLD_TARGETS = ("compliance", "insurance", "reporting", "safety_agent", "observations")
NEW_TARGETS = (
    "overview", "safety_agent", "observations", "cases_and_alerts", "work_areas", "recurrence",
    "compliance", "insurance", "reporting", "profile", "settings", "admin",
)


def _condition(targets):
    return "target IN (" + ", ".join(f"'{target}'" for target in targets) + ")"


def upgrade():
    op.drop_constraint(CONSTRAINT, "user_feedback", type_="check")
    op.create_check_constraint(CONSTRAINT, "user_feedback", _condition(NEW_TARGETS))


def downgrade():
    in_use = op.get_bind().execute(sa.text(
        "SELECT count(*) FROM user_feedback WHERE NOT (" + _condition(OLD_TARGETS) + ")"
    )).scalar_one()
    if in_use:
        raise RuntimeError(
            f"{in_use} feedback entries use pages added in 0008; downgrade stopped and nothing was changed. "
            "Restore the database backup taken before the upgrade instead."
        )
    op.drop_constraint(CONSTRAINT, "user_feedback", type_="check")
    op.create_check_constraint(CONSTRAINT, "user_feedback", _condition(OLD_TARGETS))
