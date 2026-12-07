"""Future integration acceptance definitions, not executable PostgreSQL tests."""
from dataclasses import dataclass
import hashlib
import json

from .safety import Manifest, SafetyError, require


@dataclass(frozen=True)
class Scenario:
    identifier: str
    area: str
    actors: tuple[str, ...]
    expected: str
    verification: str


SCENARIOS = (
    Scenario("R005-01", "authentication", ("admin", "officer_a", "officer_b", "user", "anonymous"),
        "Real signup/login; Admin-only role assignment; valid JWT accepted; invalid/expired JWT 401; ordinary manager action 403; synthetic deactivation 401 on next request. Password change alone does not revoke JWT.",
        "HTTP + fresh user-row read + Chrome; no get_current_user overrides; bootstrap Admin only after explicit synthetic seeding approval"),
    Scenario("R005-02", "persistence", ("officer_a",), "Image-created observation/finding/risk survives independent committed database and API sessions.", "Independent SQL oracle + fresh sessions + saved image hashes"),
    Scenario("R005-03", "relationships", ("officer_a",), "Cross-observation evaluation and wrong draft revision links rejected; actual FK/unique/check constraints agree.", "PostgreSQL catalogs and isolated new fixture transactions; no historical writes"),
    Scenario("R005-04", "versions", ("officer_a",), "Explicit old assessment remains exact; latest resolves deterministic maximum version.", "Two saved versions, distinct inputs, reopen old/latest report preview"),
    Scenario("R005-05", "immutability", ("officer_a",), "Later draft/Compliance/Insurance reviews do not alter original assessment snapshots; Insurance reviews remain separate read-time history.", "Before/after JSON digests and PostgreSQL trigger catalogs; mutation probes only separately approved new fixtures"),
    Scenario("R005-06", "compliance", ("admin", "officer_a", "user"), "Original UNCERTAIN plus attributable positive inspection and verified applicability becomes effective COMPLIANT; confirmed violation NON_COMPLIANT; rejection/inconclusive UNCERTAIN; legacy untranslated.", "Existing evaluation/review APIs and exact rows; reviewer/time/evidence; missing/unknown applicability; partial reviews"),
    Scenario("R005-07", "ownership", ("admin", "officer_a", "officer_b", "user"), "Officer B denied A's incidents/drafts/revisions/assessments/reviews/consolidated reports; discovery and analytics omit A; Admin permitted. Shared Safety/Compliance access retains current contracts.", "Authenticated request matrix; assert no payload leakage; no guessed-ID discovery UI"),
    Scenario("R005-08", "financials", ("officer_a",), "Exact strings retain precision; null differs from zero; currency/basis separated; missing total unavailable, no payout/coverage inference.", "Independent Decimal oracle, stored snapshot JSON, API, rendered preview and parsed PDF"),
    Scenario("R005-09", "fingerprints", ("officer_a",), "Current relevant review change gives 409 source_changed; unrelated records and later Compliance review leave exact frozen incident context stable; explicit regeneration required.", "Preview fingerprint -> approved source change -> download; latest vs exact selectors"),
    Scenario("R005-10", "pdf", ("admin", "officer_a", "officer_b", "user", "anonymous"), "Authorized PDF uses matching selection/fingerprint, safe headers/name; unauthorized or revoked sessions denied on download.", "Real JWT HTTP + Chrome Blob download + pypdf; no token URLs/credential endpoints"),
    Scenario("R005-11", "pagination", ("officer_a",), "More than 100 observations discoverable; totals independent of page; exact-ID deep link retrieves later record; latest versions do not inflate counts.", "121 run-prefixed observations, independent SQL counts vs dashboard APIs and Chrome"),
    Scenario("R005-12", "dates", ("officer_a",), "Start-inclusive/end-exclusive aware windows; observation dates for Compliance/query, incident.created_at for Insurance; offset-equivalent boundaries identical.", "UTC boundary fixtures, naive/reversed filters rejected, documented per-endpoint timestamp basis"),
    Scenario("R005-13", "concurrency", ("officer_a",), "Same-key retry deduplicates create/update/assessment/review; different payload conflict; stale revision 409; concurrent sources produce consistent captured snapshots.", "Separate sessions/workers, barrier-controlled commits and lost-response retries; preserve all created records"),
    Scenario("R005-14", "performance", ("officer_a",), "Record query counts and timing without invented budgets; reporting source reads consistent; identify N+1 and full-materialization costs.", "SQLAlchemy counters + PostgreSQL EXPLAIN SELECT only; cardinalities and repeated timings, no speculative pass threshold"),
    Scenario("R005-15", "isolation", ("officer_a",), "Only exact manifest DB/API endpoints; loopback services, private run storage, no port8000 fallback; reused/unknown targets fail before startup.", "Independent resource identity and socket reservations; OS/browser egress controls; redacted logs"),
    Scenario("R005-16", "read_only_reporting", ("officer_a",), "Preview/download issue no source INSERT/UPDATE/DELETE; PostgreSQL read transaction is read-only REPEATABLE READ on a separate connection.", "Before/after row hashes/counts and SQL statement capture including auth session; inspect effective transaction flags"),
    Scenario("R005-17", "evidence", ("officer_a",), "Missing/corrupt/unretained evidence explicit; no other observation fallback; current retained bytes not described as frozen.", "Run-specific files only, authenticated retrieval, traversal/metadata mismatches, selection races"),
    Scenario("R005-18", "synthetic_e2e", ("admin", "officer_a"), "Real login -> deterministic mocked image detection -> saved risk -> Compliance/review -> owned incident/revisions -> Insurance snapshot/review -> exact Reporting preview/download -> refresh/history preservation.", "Real PostgreSQL + JWT + Chrome + PDF in a newly approved environment; no trained-YOLO accuracy claim"),
)


def scenario_plan(m: Manifest):
    return {"mode": "dry_run", "run_id": m.run_id, "executed": False,
        "steps": [s.__dict__ for s in SCENARIOS], "fixture_prefix": "r005-" + m.run_id + "-",
        "required_adapters_not_implemented": ["independent Docker inspector", "bootstrap/TCP catalog inspector",
            "live approval and held-port launcher", "restricted SQL oracle", "real JWT HTTP client", "Chrome egress adapter"]}


class FixtureLedger:
    """Track run-prefixed logical fixture keys/hashes, not server-generated IDs.

    Root registrations represent observations. Live adapters must keep actual
    returned UUIDs separately and verify them against independent source rows.
    """
    def __init__(self, run_id: str):
        self.prefix = "r005-" + run_id + "-"
        self.records = {}
        self.snapshots = {}

    def record(self, key: str, identifier: str, *, observation: str | None = None):
        require(identifier.startswith(self.prefix), "Fixture ID must belong to this run")
        require(key not in self.records, "Fixture registration cannot overwrite history")
        if observation is not None:
            require(any(row["id"] == observation and row["observation"] is None
                        for row in self.records.values()), "Missing observation association")
        self.records[key] = {"id": identifier, "observation": observation}

    def same_observation(self, left: str, right: str):
        require(left in self.records and right in self.records, "Missing fixture association")
        a, b = self.records[left], self.records[right]
        require(a["observation"] is not None and a["observation"] == b["observation"], "Cross-observation fixture relationship")

    def freeze(self, key: str, snapshot):
        require(key not in self.snapshots, "Snapshot history cannot be overwritten")
        self.snapshots[key] = self.digest(snapshot)

    def unchanged(self, key: str, snapshot):
        require(key in self.snapshots and self.snapshots[key] == self.digest(snapshot), "Original snapshot changed")

    @staticmethod
    def digest(snapshot):
        return hashlib.sha256(json.dumps(snapshot, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

    def __repr__(self):
        return "FixtureLedger(<identifiers and digests only; no credentials>)"
