"""Read-only latest-evaluation analytics; no policy interpretation is duplicated here."""
from datetime import datetime
from collections import Counter
from itertools import chain, groupby
from typing import Any

from pydantic import BaseModel
from sqlalchemy import select, func, and_
from sqlalchemy.orm import Session

from .compliance import AUTOMATIC_PPE_RULE_IDS, AUTOMATIC_PPE_RULE_VERSION
from .compliance_reviews import compliance_review_payload, effective_compliance_outcome
from .compliance_catalogue import CATALOGUE_VERSION, STATUS_LABELS, catalogue_status, compliance_statistics
from .db_models import Observation, ComplianceEvaluation, ComplianceEvaluationResult, ComplianceReview

OUTCOMES = ('COMPLIANT', 'NON_COMPLIANT', 'UNCERTAIN')


class ObservationCounts(BaseModel):
    total: int
    evaluated: int
    not_checked: int
    supported_evaluated: int
    legacy_only: int
    unavailable: int


class EvaluationCounts(BaseModel):
    latest: int
    with_review_history: int
    with_unresolved_supported_results: int


class OutcomeCounts(BaseModel):
    COMPLIANT: int
    NON_COMPLIANT: int
    UNCERTAIN: int


class ResultCounts(BaseModel):
    total: int
    verified_applicable: int
    unknown_applicability: int
    not_applicable: int
    unavailable: int
    with_review_history: int
    unresolved: int


class SupportedResultCounts(ResultCounts):
    unsupported: int


class RuleCounts(ResultCounts, OutcomeCounts):
    pass


class AnalyticsScope(BaseModel):
    work_area: str | None
    start: datetime | None
    end: datetime | None
    timestamp_basis: str
    interval: str
    evaluation_selection: str
    outcome_unit: str


class ComplianceAnalyticsResponse(BaseModel):
    performance: dict[str, Any] | None = None
    catalogue_statuses: dict[str, int] | None = None
    schema_version: str = 'compliance-analytics-v1'
    scope: AnalyticsScope
    observations: ObservationCounts
    evaluations: EvaluationCounts
    supported_results: SupportedResultCounts
    applicable_outcomes: OutcomeCounts
    supported_outcomes: OutcomeCounts
    rules: dict[str, RuleCounts]
    compliance_rate: float | None
    compliance_rate_numerator: int
    compliance_rate_denominator: int


def compliance_analytics(db: Session, *, work_area: str | None = None,
                         start: datetime | None = None, end: datetime | None = None) -> dict[str, Any]:
    """One SQL statement gives a consistent statement-time read, with bounded driver batches.

    Scope dates refer to Observation.observed_at, not review/evaluation timestamps.
    Canonical outcomes require Python decoding of tagged reviews; SQL does selection,
    filtering and ordering. Memory is bounded by one observation's latest history.
    """
    ranked = select(
        ComplianceEvaluation.evaluation_id.label('id'),
        func.row_number().over(partition_by=ComplianceEvaluation.observation_id,
            order_by=(ComplianceEvaluation.evaluated_at.desc(), ComplianceEvaluation.evaluation_id.desc())).label('position'),
    ).subquery()
    latest = select(ranked.c.id).where(ranked.c.position == 1)
    stmt = select(Observation.observation_id, ComplianceEvaluation,
                  ComplianceEvaluationResult, ComplianceReview).select_from(Observation).outerjoin(
        ComplianceEvaluation, and_(ComplianceEvaluation.observation_id == Observation.observation_id,
                                   ComplianceEvaluation.evaluation_id.in_(latest)),
    ).outerjoin(ComplianceEvaluationResult, ComplianceEvaluationResult.evaluation_id == ComplianceEvaluation.evaluation_id
    ).outerjoin(ComplianceReview, ComplianceReview.evaluation_result_id == ComplianceEvaluationResult.evaluation_result_id)
    if work_area is not None:
        stmt = stmt.where(Observation.work_area == work_area)
    if start is not None:
        stmt = stmt.where(Observation.observed_at >= start)
    if end is not None:
        stmt = stmt.where(Observation.observed_at < end)
    stmt = stmt.order_by(Observation.observation_id, ComplianceEvaluationResult.evaluation_result_id,
                        ComplianceReview.created_at, ComplianceReview.review_id).execution_options(yield_per=500, autoflush=False)
    obs = dict(total=0, evaluated=0, not_checked=0, supported_evaluated=0, legacy_only=0, unavailable=0)
    evaluations = dict(latest=0, with_review_history=0, with_unresolved_supported_results=0)
    results = dict(total=0, verified_applicable=0, unknown_applicability=0, not_applicable=0,
                   unsupported=0, unavailable=0, with_review_history=0, unresolved=0)
    outcomes = dict.fromkeys(OUTCOMES, 0)
    catalogue_statuses = dict.fromkeys((*STATUS_LABELS, 'NOT_APPLICABLE'), 0)
    applicable = dict.fromkeys(OUTCOMES, 0)
    rules = {rule: dict.fromkeys((*OUTCOMES, 'total', 'verified_applicable', 'unknown_applicability',
                                'not_applicable', 'unresolved', 'with_review_history', 'unavailable'), 0)
             for rule in sorted(AUTOMATIC_PPE_RULE_IDS)}
    performance_checks = Counter()
    for _, rows in groupby(db.execute(stmt), key=lambda row: row[0]):
        obs['total'] += 1
        records = iter(rows)
        first = next(records)
        evaluation = first[1]
        if evaluation is None:
            obs['not_checked'] += 1
            continue
        obs['evaluated'] += 1
        evaluations['latest'] += 1
        # Only this observation's latest evaluation is retained, never all dataset histories.
        supported_count = unsupported_count = 0
        reviewed = unresolved = unavailable = False
        seen_policies = set()
        for _, check_rows in groupby(chain([first], records), key=lambda row: row[2].evaluation_result_id if row[2] else None):
            check_records = iter(check_rows)
            head = next(check_records)
            check = head[2]
            if check is None:
                unavailable = True
                continue
            history = [compliance_review_payload(row[3]) for row in chain([head], check_records) if row[3] is not None]
            reviewed |= bool(history)
            if (check.policy_version == evaluation.policy_version
                    and check.rule_id not in seen_policies
                    and isinstance(check.snapshot, dict)
                    and ((check.policy_version == CATALOGUE_VERSION and check.rule_id in {f'C{i:03}' for i in range(1, 13)})
                         or (check.policy_version == AUTOMATIC_PPE_RULE_VERSION and check.rule_id in AUTOMATIC_PPE_RULE_IDS))):
                seen_policies.add(check.rule_id)
                effective = (catalogue_status(check.snapshot, history) if check.policy_version == CATALOGUE_VERSION
                             else effective_compliance_outcome(check.snapshot, history))
                performance_checks[(check.snapshot.get('applicability'), effective)] += 1
            if check.policy_version == CATALOGUE_VERSION:
                status = ('NOT_APPLICABLE' if check.snapshot.get('applicability') == 'not_applicable'
                          else catalogue_status(check.snapshot, history))
                catalogue_statuses[status] += 1
            if check.rule_id not in AUTOMATIC_PPE_RULE_IDS or check.policy_version not in {AUTOMATIC_PPE_RULE_VERSION, CATALOGUE_VERSION}:
                results['unsupported'] += 1
                unsupported_count += 1
                continue
            supported_count += 1
            results['total'] += 1
            rule = rules[check.rule_id]
            rule['total'] += 1
            if history:
                results['with_review_history'] += 1
                rule['with_review_history'] += 1
            snapshot = check.snapshot
            if not isinstance(snapshot, dict) or snapshot.get('outcome') not in OUTCOMES:
                results['unavailable'] += 1
                rule['unavailable'] += 1
                unavailable = True
                continue
            applicability = snapshot.get('applicability')
            category = ('verified_applicable' if applicability == 'verified_applicable' else
                        'not_applicable' if applicability == 'not_applicable' else 'unknown_applicability')
            results[category] += 1
            rule[category] += 1
            if category == 'not_applicable':
                continue
            outcome = (catalogue_status(snapshot, history) if check.policy_version == CATALOGUE_VERSION
                       else effective_compliance_outcome(snapshot, history))
            if outcome == 'NOT_CHECKED':
                outcome = 'UNCERTAIN'
            if outcome not in OUTCOMES:
                results['unavailable'] += 1
                rule['unavailable'] += 1
                unavailable = True
                continue
            outcomes[outcome] += 1
            rule[outcome] += 1
            if category == 'verified_applicable':
                applicable[outcome] += 1
            # A confirmed violation resolves a review request; a rejected finding does not prove a pass.
            needs_review = outcome == 'UNCERTAIN' or (check.review_required and not history)
            if needs_review:
                unresolved = True
                results['unresolved'] += 1
                rule['unresolved'] += 1
        if supported_count:
            obs['supported_evaluated'] += 1
        elif unsupported_count:
            obs['legacy_only'] += 1
        if unavailable:
            obs['unavailable'] += 1
        evaluations['with_review_history'] += int(reviewed)
        evaluations['with_unresolved_supported_results'] += int(unresolved)
    performance = compliance_statistics(pair for pair, count in performance_checks.items() for _ in range(count))
    denominator = performance['resolved_applicable']
    return dict(schema_version='compliance-analytics-v1',
        catalogue_statuses=catalogue_statuses,
        performance=performance,
        scope=dict(work_area=work_area, start=start, end=end, timestamp_basis='observation.observed_at',
                   interval='start inclusive, end exclusive', evaluation_selection='latest evaluated_at, evaluation_id descending',
                   outcome_unit='supported rule-result rows in latest evaluation per observation'),
        observations=obs, evaluations=evaluations, supported_results=results,
        applicable_outcomes=applicable, supported_outcomes=outcomes, rules=rules,
        compliance_rate=performance['compliance_rate'],
        compliance_rate_numerator=performance['outcomes']['COMPLIANT'], compliance_rate_denominator=denominator)
