"""Read-only safety preflight before any disposable compliance DB recovery."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import MetaData, inspect, text

# Direct execution sets sys.path[0] to scripts/, so add the repository root
# before importing the backend package. This keeps the documented CLI usable.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.database import create_database_engine
from backend.app.db_models import Base
from backend.tests.postgres_test_safety import (
    EXPECTED_TEST_DATABASE,
    validate_database_identity,
    validate_test_database_url,
)


EXPECTED_REVISION = "0004_compliance_management"
INSURANCE_TABLES = {
    "insurance_incident_drafts",
    "insurance_incident_draft_revisions",
    "insurance_assessment_snapshots",
    "insurance_human_reviews",
}
EXPECTED_0004_TABLES = set(Base.metadata.tables) - INSURANCE_TABLES
EXPECTED_PUBLIC_TABLES = EXPECTED_0004_TABLES | {"alembic_version"}


def evaluate_snapshot(snapshot: dict[str, Any]) -> list[str]:
    """Return safe-to-display reasons a read-only snapshot is not recoverable."""
    reasons: list[str] = []
    if snapshot["database"] != EXPECTED_TEST_DATABASE:
        reasons.append("Connected database is not safesite_compliance_test.")
    if snapshot["current_user"] != EXPECTED_TEST_DATABASE:
        reasons.append("Connected role is not the dedicated safesite_compliance_test role.")
    if snapshot["current_schema"] != "public":
        reasons.append("Connection is not using the public schema.")

    flags = snapshot["role_flags"]
    if any(flags):
        reasons.append("Test role has superuser, database-creation, or role-creation privileges.")
    if not snapshot["owns_database"]:
        reasons.append("Dedicated test role does not own the test database.")
    if not snapshot["can_create_schema_objects"]:
        reasons.append("Dedicated test role lacks the required public-schema create permission.")
    if snapshot["inherits_admin_role"]:
        reasons.append("Test role inherits an administrative role.")

    if snapshot["schemas"] != ("public",):
        reasons.append(f"Unexpected non-system schemas: {snapshot['schemas']}.")
    if snapshot["public_schema_owner"] not in {
        snapshot["current_user"],
        "pg_database_owner",
    }:
        reasons.append("Public schema owner is neither the test role nor pg_database_owner.")
    if snapshot["revisions"] != (EXPECTED_REVISION,):
        reasons.append(f"Expected only Alembic revision {EXPECTED_REVISION}.")

    actual_tables = set(snapshot["tables"])
    missing = sorted(EXPECTED_PUBLIC_TABLES - actual_tables)
    unexpected = sorted(actual_tables - EXPECTED_PUBLIC_TABLES)
    if missing:
        reasons.append(f"Expected 0004 tables are missing: {missing}.")
    if unexpected:
        reasons.append(f"Unexpected public tables are present: {unexpected}.")
    expected_count_tables = actual_tables - {"alembic_version"}
    if set(snapshot["row_counts"]) != expected_count_tables:
        reasons.append("Row-count inventory does not cover every public table exactly once.")

    nonempty = sorted(
        (name, count)
        for name, count in snapshot["row_counts"].items()
        if count != 0
    )
    if nonempty:
        reasons.append(f"Tables contain rows and require review: {nonempty}.")

    if snapshot["non_test_role_owned_objects"]:
        reasons.append(
            "Public relations are not all owned by the dedicated test role: "
            f"{snapshot['non_test_role_owned_objects']}."
        )
    if snapshot["insurance_objects"]:
        reasons.append(f"Possible migration-0005 objects remain: {snapshot['insurance_objects']}.")
    if snapshot["unexpected_relation_objects"]:
        reasons.append(
            f"Unexpected public relation objects are present: {snapshot['unexpected_relation_objects']}."
        )
    if snapshot["schema_diffs"]:
        reasons.append(
            "Database schema differs from the checked-out 0004 model metadata: "
            f"{snapshot['schema_diffs']}."
        )
    return reasons


def inspect_database(test_url: str) -> dict[str, Any]:
    """Inspect the explicit test target in a read-only transaction."""
    url = validate_test_database_url(test_url)
    if url.username != EXPECTED_TEST_DATABASE:
        raise RuntimeError("TEST_DATABASE_URL must use the dedicated safesite_compliance_test role")

    # The URL is passed directly to SQLAlchemy and is never logged or printed.
    engine = create_database_engine(url.render_as_string(hide_password=False))
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("SET TRANSACTION READ ONLY")
            database, current_user, current_schema = connection.execute(text(
                "SELECT current_database(), current_user, current_schema()"
            )).one()
            role = connection.execute(text("""
                SELECT r.rolsuper, r.rolcreatedb, r.rolcreaterole,
                       d.datdba = r.oid,
                       has_database_privilege(current_user, current_database(), 'CREATE')
                           AND has_schema_privilege(current_user, 'public', 'CREATE'),
                       EXISTS (
                           SELECT 1 FROM pg_roles inherited
                           WHERE (inherited.rolsuper OR inherited.rolcreatedb OR inherited.rolcreaterole)
                             AND pg_has_role(current_user, inherited.oid, 'MEMBER')
                       )
                FROM pg_roles r
                JOIN pg_database d ON d.datname = current_database()
                WHERE r.rolname = current_user
            """)).one_or_none()
            if role is None:
                raise RuntimeError("Unable to verify PostgreSQL test-role permissions")

            validate_database_identity(
                database,
                current_user,
                expected_user=url.username,
                role_flags=tuple(bool(value) for value in role[:3]),
                owns_database=bool(role[3]),
                can_create_schema_objects=bool(role[4]),
                inherits_admin_role=bool(role[5]),
            )

            inspector = inspect(connection)
            tables = tuple(sorted(inspector.get_table_names(schema="public")))
            revisions = ()
            if "alembic_version" in tables:
                revisions = tuple(connection.execute(text(
                    "SELECT version_num FROM public.alembic_version ORDER BY version_num"
                )).scalars())

            preparer = connection.dialect.identifier_preparer
            row_counts = {}
            for table_name in tables:
                if table_name == "alembic_version":
                    continue
                quoted_name = preparer.quote(table_name)
                row_counts[table_name] = connection.exec_driver_sql(
                    f"SELECT count(*) FROM public.{quoted_name}"
                ).scalar_one()

            # Record names and owners for every non-system schema.
            schema_owners = tuple(connection.execute(text("""
                SELECT nspname, pg_get_userbyid(nspowner)
                FROM pg_namespace
                WHERE nspname !~ '^pg_' AND nspname <> 'information_schema'
                ORDER BY nspname
            """)).all())
            schemas = tuple(name for name, _owner in schema_owners)
            public_schema_owner = next(
                (owner for name, owner in schema_owners if name == "public"), None
            )
            public_relations = connection.execute(text("""
                SELECT c.relname, c.relkind, pg_get_userbyid(c.relowner)
                FROM pg_class c
                JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE n.nspname = 'public'
                  AND c.relkind IN ('r', 'p', 'v', 'm', 'S', 'f', 'i')
                ORDER BY c.relname
            """)).all()

            expected_metadata = MetaData()
            for table in Base.metadata.sorted_tables:
                if table.name not in INSURANCE_TABLES:
                    table.to_metadata(expected_metadata)
            migration_context = MigrationContext.configure(
                connection,
                opts={
                    "include_object": lambda obj, name, type_, reflected, compare_to:
                        name != "alembic_version"
                },
            )
            schema_diffs = tuple(
                repr(item) for item in compare_metadata(migration_context, expected_metadata)
            )

        return {
            "database": database,
            "current_user": current_user,
            "current_schema": current_schema,
            "role_flags": tuple(bool(value) for value in role[:3]),
            "owns_database": bool(role[3]),
            "can_create_schema_objects": bool(role[4]),
            "inherits_admin_role": bool(role[5]),
            "schemas": schemas,
            "schema_owners": schema_owners,
            "public_schema_owner": public_schema_owner,
            "tables": tables,
            "revisions": revisions,
            "row_counts": row_counts,
            "relations": tuple(public_relations),
            "non_test_role_owned_objects": tuple(
                (name, owner)
                for name, _kind, owner in public_relations
                if owner != current_user
            ),
            "insurance_objects": tuple(
                name for name, _kind, _owner in public_relations
                if name.startswith("insurance_")
            ),
            "unexpected_relation_objects": tuple(
                (name, kind, owner)
                for name, kind, owner in public_relations
                if kind not in {"r", "p", "S", "i"}
            ),
            "schema_diffs": schema_diffs,
        }
    finally:
        engine.dispose()


def print_report(snapshot: dict[str, Any]) -> bool:
    """Print the read-only findings and return whether recovery may be reviewed."""
    print(f"Database: {snapshot['database']}")
    print(f"Connected role: {snapshot['current_user']}")
    print(f"Current schema: {snapshot['current_schema']}")
    print(f"Role flags (superuser, create-db, create-role): {snapshot['role_flags']}")
    print(
        "Owns database / can create in public / inherits admin role: "
        f"{snapshot['owns_database']} / {snapshot['can_create_schema_objects']} / "
        f"{snapshot['inherits_admin_role']}"
    )
    print(f"Non-system schemas: {snapshot['schemas']}")
    print(f"Schema owners: {snapshot['schema_owners']}")
    print(f"Alembic revisions: {snapshot['revisions']}")
    print(f"Public tables: {snapshot['tables']}")
    print("Row counts (alembic_version excluded):")
    for table_name, count in sorted(snapshot["row_counts"].items()):
        print(f"  {table_name}: {count}")
    print(f"Public relation inventory (name, kind, owner): {snapshot['relations']}")
    print(f"Possible 0005 leftovers: {snapshot['insurance_objects']}")
    print(f"Unexpected relation objects: {snapshot['unexpected_relation_objects']}")
    print(f"Schema differences from expected 0004: {snapshot['schema_diffs']}")

    reasons = evaluate_snapshot(snapshot)
    if reasons:
        print("READ-ONLY PREFLIGHT: STOP")
        for reason in reasons:
            print(f"  - {reason}")
        print("Do not run a downgrade or rerun the integration suite.")
        return False

    print("READ-ONLY PREFLIGHT: PASS — state matches an empty 0004 test schema.")
    print("No recovery or database write was performed; a separate approval is still required.")
    return True


def main() -> int:
    test_url = os.environ.get("TEST_DATABASE_URL")
    if not test_url:
        print("READ-ONLY PREFLIGHT: STOP — TEST_DATABASE_URL is not explicitly set.")
        print("DATABASE_URL and the project .env are never used as a fallback.")
        return 2

    try:
        snapshot = inspect_database(test_url)
    except (RuntimeError, ValueError) as error:
        print(f"READ-ONLY PREFLIGHT: STOP — {error}")
        print("No recovery was attempted.")
        return 2
    except Exception as error:
        # Driver exceptions can contain connection details; suppress them.
        print(
            "READ-ONLY PREFLIGHT: STOP — database inspection failed "
            f"({type(error).__name__}); connection details were suppressed."
        )
        print("No recovery was attempted.")
        return 2

    return 0 if print_report(snapshot) else 2


if __name__ == "__main__":
    raise SystemExit(main())
