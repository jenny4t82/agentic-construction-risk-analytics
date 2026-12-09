"""Owner-scoped, read-only aggregates of frozen Insurance assessments."""
from datetime import datetime
from decimal import Decimal, InvalidOperation, localcontext
from typing import Any, Literal

from pydantic import BaseModel
from sqlalchemy import select, func, and_
from sqlalchemy.orm import Session

from .db_models import (InsuranceIncidentDraft as Draft, InsuranceAssessmentSnapshot as Assessment,
                        InsuranceHumanReview as Review, Observation, UserAccount)
from .insurance_agent import REPORT_SCHEMA_VERSION, SEVERITY_RULE_VERSION, EXPOSURE_RULE_VERSION

SEVERITIES = ('none_reported', 'minor', 'moderate', 'serious', 'fatal', 'unknown')
EVIDENCE_STATUSES = ('verified', 'reported_unverified', 'conflicting', 'unknown')
COMPONENTS = {'medical', 'property_damage', 'business_interruption', 'other'}


class IncidentCoverage(BaseModel):
    total: int = 0
    with_assessment: int = 0
    without_assessment: int = 0
    with_any_review_history: int = 0
    with_latest_review_history: int = 0
    with_incomplete_or_unavailable_latest: int = 0


class AssessmentCoverage(BaseModel):
    historical_versions: int = 0
    latest: int = 0
    unsupported_report: int = 0
    unavailable_report: int = 0
    saved_review_required: int = 0
    saved_review_not_required: int = 0
    saved_review_requirement_unavailable: int = 0


class SeverityCounts(BaseModel):
    none_reported: int = 0
    minor: int = 0
    moderate: int = 0
    serious: int = 0
    fatal: int = 0
    unknown: int = 0
    unavailable: int = 0


class SeverityEvidenceCounts(BaseModel):
    verified: int = 0
    reported_unverified: int = 0
    conflicting: int = 0
    unknown: int = 0
    unavailable: int = 0


class ReviewCounts(BaseModel):
    reviewed: int = 0
    more_information_required: int = 0
    unreviewed: int = 0
    unavailable: int = 0
    latest_assessment_review_records: int = 0


class FinancialCounts(BaseModel):
    complete: int = 0
    partial: int = 0
    missing: int = 0
    unavailable: int = 0


class CurrencyExposure(BaseModel):
    currency: str
    basis: Literal['recorded', 'hypothetical'] | None
    assessed_incidents: int
    complete: int
    partial: int
    missing: int
    subtotal_contributors: int
    known_component_subtotal: str | None
    complete_exposure_contributors: int
    complete_exposure_total: str | None


class InsuranceAnalyticsScope(BaseModel):
    work_area: str | None
    start: datetime | None
    end: datetime | None
    timestamp_basis: Literal['insurance_incident_drafts.created_at']
    interval: str
    ownership: Literal['all_permitted_incidents', 'owned_incidents']
    latest_assessment: str
    latest_review: str
    financial_unit: str
    review_status: Literal['all', 'reviewed', 'more_information_required', 'unreviewed', 'unassessed', 'unavailable']


class InsuranceAnalyticsResponse(BaseModel):
    schema_version: Literal['insurance-analytics-v1'] = 'insurance-analytics-v1'
    scope: InsuranceAnalyticsScope
    incidents: IncidentCoverage
    assessments: AssessmentCoverage
    severity: SeverityCounts
    severity_evidence_status: SeverityEvidenceCounts
    reviews: ReviewCounts
    financial: FinancialCounts
    currencies: list[CurrencyExposure]


def _add_exact(left: Decimal | None, right: Decimal) -> Decimal:
    if left is None:
        return right
    # Default Decimal context precision (28) must not round saved money.
    exponent = min(left.as_tuple().exponent, right.as_tuple().exponent)
    digits = max(left.adjusted(), right.adjusted()) - exponent + 3
    with localcontext() as context:
        context.prec = max(28, digits)
        return left + right


def _amount(value: Any) -> Decimal | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ValueError('Saved amount must be an exact decimal string')
    try:
        result = Decimal(value)
    except InvalidOperation as error:
        raise ValueError('Invalid saved decimal') from error
    if not result.is_finite() or result < 0:
        raise ValueError('Invalid saved amount')
    return result


def _financial_block(value: Any) -> tuple[str, str | None, str, Decimal | None, Decimal | None] | None:
    """Validate saved financial semantics, without generating a replacement assessment."""
    if not isinstance(value, dict) or value.get('rule_version') != EXPOSURE_RULE_VERSION:
        return None
    currency, basis, status = value.get('currency'), value.get('basis'), value.get('status')
    if not isinstance(currency, str) or len(currency) != 3 or not currency.isascii() or not currency.isalpha() or currency != currency.upper():
        return None
    if basis not in ('recorded', 'hypothetical', None) or status not in ('complete', 'partial', 'missing'):
        return None
    components = value.get('components')
    missing = value.get('missing_components')
    if not isinstance(components, list) or not isinstance(missing, list):
        return None
    if any(not isinstance(part, dict) or not isinstance(part.get('name'), str) or part.get('name') not in COMPONENTS or 'amount' not in part for part in components):
        return None
    if len(components) != 4 or len({part['name'] for part in components}) != 4:
        return None
    try:
        amounts = {part['name']: _amount(part['amount']) for part in components}
        if 'known_subtotal' not in value or 'total_exposure' not in value:
            return None
        subtotal, total = _amount(value['known_subtotal']), _amount(value['total_exposure'])
        absent = {key for key, amount in amounts.items() if amount is None}
        if any(not isinstance(name, str) for name in missing) or len(missing) != len(absent) or set(missing) != absent:
            return None
        supplied = [amount for amount in amounts.values() if amount is not None]
        expected_subtotal = None
        for amount in supplied:
            expected_subtotal = _add_exact(expected_subtotal, amount)
        expected_status = 'missing' if not supplied else 'partial' if absent else 'complete'
        if status != expected_status or subtotal != expected_subtotal or total != (subtotal if not absent else None):
            return None
        source = value.get('source_reference')
        if supplied and (basis is None or not isinstance(source, str) or not source.strip()):
            return None
        return currency, basis, status, subtotal, total
    except (ValueError, InvalidOperation):
        return None


def insurance_analytics(db: Session, actor: UserAccount, *, work_area: str | None = None,
                        start: datetime | None = None, end: datetime | None = None,
                        review_status: Literal['all', 'reviewed', 'more_information_required', 'unreviewed', 'unassessed', 'unavailable'] = 'all') -> dict[str, Any]:
    if actor.role not in ('admin', 'safety_officer'):
        raise PermissionError('Insurance analytics requires an authorized manager')
    scope_query = select(Draft.incident_id).outerjoin(Observation, Observation.observation_id == Draft.observation_id)
    if actor.role != 'admin':
        scope_query = scope_query.where(Draft.created_by_user_id == actor.user_id)
    if work_area is not None:
        scope_query = scope_query.where(Observation.work_area == work_area)
    if start is not None:
        scope_query = scope_query.where(Draft.created_at >= start)
    if end is not None:
        scope_query = scope_query.where(Draft.created_at < end)
    scoped = scope_query.cte('authorized_incidents')
    ranked = select(Assessment.assessment_id.label('id'), Assessment.incident_id.label('incident_id'),
        func.count().over(partition_by=Assessment.incident_id).label('versions'),
        func.row_number().over(partition_by=Assessment.incident_id, order_by=(
            Assessment.assessment_version.desc(), Assessment.created_at.desc(), Assessment.assessment_id.desc())).label('position'),
    ).where(Assessment.incident_id.in_(select(scoped.c.incident_id))).cte('ranked_assessments')
    latest_ids = select(ranked.c.id).where(ranked.c.position == 1)
    review_rank = select(Review.review_id.label('id'), Review.assessment_id.label('assessment_id'),
        func.count().over(partition_by=Review.assessment_id).label('review_count'),
        func.row_number().over(partition_by=Review.assessment_id, order_by=(Review.created_at.desc(), Review.review_id.desc())).label('position'),
    ).where(Review.assessment_id.in_(latest_ids)).cte('ranked_reviews')
    any_reviews = select(Review.review_id).join(Assessment, Assessment.assessment_id == Review.assessment_id
    ).where(Assessment.incident_id == scoped.c.incident_id).correlate(scoped).exists()
    statement = select(Assessment, ranked.c.versions, Review, review_rank.c.review_count, any_reviews.label('any_reviews')
    ).select_from(scoped).outerjoin(ranked, and_(ranked.c.incident_id == scoped.c.incident_id, ranked.c.position == 1)
    ).outerjoin(Assessment, Assessment.assessment_id == ranked.c.id
    ).outerjoin(review_rank, and_(review_rank.c.assessment_id == Assessment.assessment_id, review_rank.c.position == 1)
    ).outerjoin(Review, Review.review_id == review_rank.c.id).order_by(scoped.c.incident_id
    ).execution_options(yield_per=500, autoflush=False)
    incidents = IncidentCoverage().model_dump()
    assessments = AssessmentCoverage().model_dump()
    severity = SeverityCounts().model_dump()
    evidence = SeverityEvidenceCounts().model_dump()
    reviews = ReviewCounts().model_dump()
    financial = FinancialCounts().model_dump()
    currencies: dict[tuple[str, str | None], dict[str, Any]] = {}
    for assessment, versions, review, review_count, has_reviews in db.execute(statement):
        review_state = 'unassessed' if assessment is None else (
            review.decision if review and review.decision in ('reviewed', 'more_information_required', 'unreviewed')
            else 'unavailable' if review else 'unreviewed'
        )
        if review_status != 'all' and review_state != review_status:
            continue
        incidents['total'] += 1
        incidents['with_any_review_history'] += int(bool(has_reviews))
        if assessment is None:
            incidents['without_assessment'] += 1
            continue
        incidents['with_assessment'] += 1
        assessments['latest'] += 1
        assessments['historical_versions'] += versions
        incidents['with_latest_review_history'] += int(review is not None)
        reviews['latest_assessment_review_records'] += review_count or 0
        reviews[review_state if review_state in ('reviewed', 'more_information_required', 'unreviewed') else 'unavailable'] += 1
        snapshot = assessment.report_snapshot
        report = snapshot.get('insurance_report') if isinstance(snapshot, dict) else None
        supported = (assessment.report_schema_version == REPORT_SCHEMA_VERSION
                     and isinstance(report, dict) and report.get('schema_version') == REPORT_SCHEMA_VERSION)
        if not supported:
            assessments['unsupported_report' if isinstance(report, dict) else 'unavailable_report'] += 1
            report = {}
        review_required = report.get('review_required')
        if type(review_required) is bool:
            assessments['saved_review_required' if review_required else 'saved_review_not_required'] += 1
        else:
            assessments['saved_review_requirement_unavailable'] += 1
        saved_severity = report.get('severity')
        if (assessment.severity_rule_version != SEVERITY_RULE_VERSION or not isinstance(saved_severity, dict)
                or saved_severity.get('rule_version') != SEVERITY_RULE_VERSION):
            saved_severity = {}
        level = saved_severity.get('severity')
        severity[level if level in SEVERITIES else 'unavailable'] += 1
        status = saved_severity.get('status')
        evidence[status if status in EVIDENCE_STATUSES else 'unavailable'] += 1
        finance = _financial_block(report.get('exposure')) if assessment.exposure_rule_version == EXPOSURE_RULE_VERSION else None
        if finance is None:
            financial['unavailable'] += 1
        else:
            currency, basis, completeness, subtotal, total = finance
            financial[completeness] += 1
            group = currencies.setdefault((currency, basis), dict(currency=currency, basis=basis,
                assessed_incidents=0, complete=0, partial=0, missing=0, subtotal_contributors=0,
                known_component_subtotal=None, complete_exposure_contributors=0, complete_exposure_total=None))
            group['assessed_incidents'] += 1
            group[completeness] += 1
            if subtotal is not None:
                group['subtotal_contributors'] += 1
                group['known_component_subtotal'] = _add_exact(group['known_component_subtotal'], subtotal)
            if total is not None:
                group['complete_exposure_contributors'] += 1
                group['complete_exposure_total'] = _add_exact(group['complete_exposure_total'], total)
        incomplete = (not supported or level not in SEVERITIES or level == 'unknown'
                      or status != 'verified' or finance is None or finance[2] != 'complete'
                      or type(review_required) is not bool)
        incidents['with_incomplete_or_unavailable_latest'] += int(incomplete)
    currency_rows = []
    for key in sorted(currencies, key=lambda key: (key[0], key[1] or '')):
        group = currencies[key]
        for name in ('known_component_subtotal', 'complete_exposure_total'):
            if group[name] is not None:
                group[name] = format(group[name], 'f')
        currency_rows.append(group)
    return dict(schema_version='insurance-analytics-v1',
        scope=dict(work_area=work_area, start=start, end=end, timestamp_basis='insurance_incident_drafts.created_at',
                   interval='start inclusive, end exclusive', ownership='all_permitted_incidents' if actor.role == 'admin' else 'owned_incidents',
                   latest_assessment='assessment_version DESC, created_at DESC, assessment_id DESC',
                   latest_review='created_at DESC, review_id DESC on latest assessment only',
                   financial_unit='latest saved assessment per incident; currency AND basis separated',
                   review_status=review_status),
        incidents=incidents, assessments=assessments, severity=severity, severity_evidence_status=evidence,
        reviews=reviews, financial=financial, currencies=currency_rows)
