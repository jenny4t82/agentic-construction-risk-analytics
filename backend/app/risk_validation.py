"""Shared integrity checks, separate from provisional notification policy.

Use persisted finding IDs when available, otherwise exact observation/type/
label/confidence and multiplicity. Never guess when duplicate values disagree.
"""
from collections import defaultdict
import math

from .scoring import validate_assessment_values


class RiskInputError(ValueError):
    """Invalid evidence association or completed assessment values."""


def validate_finding(finding, observation_id=None):
    from .risk_agent import LABEL_TO_HAZARD

    identifier = getattr(finding, "observation_id", None)
    if not isinstance(identifier, str) or not identifier.strip():
        raise RiskInputError("missing_observation_id")
    if observation_id is not None and identifier != observation_id:
        raise RiskInputError("observation_mismatch")
    label = getattr(finding, "source_label", None)
    if not isinstance(label, str) or LABEL_TO_HAZARD.get(label) != getattr(finding, "hazard_type", None):
        raise RiskInputError("unsupported_finding_relationship")
    identifier = getattr(finding, "detected_hazard_id", None)
    if identifier is not None and (isinstance(identifier, bool) or not isinstance(identifier, int) or identifier < 1):
        raise RiskInputError("invalid_finding_id")
    confidence = getattr(finding, "detection_confidence", None)
    if confidence is not None and (
        isinstance(confidence, bool) or not isinstance(confidence, (int, float))
        or not 0 <= confidence <= 1 or not math.isfinite(confidence)
    ):
        raise RiskInputError("invalid_detection_confidence")


def _key(item):
    return (item.observation_id, item.hazard_type, item.source_label,
            getattr(item, "detection_confidence", None), getattr(item, "detected_hazard_id", None))


def match_risk_inputs(findings, assessments, *, observation_id=None):
    """Return an assessment or None for each finding, in original order.

    Missing assessments are valid pending state. Orphan/ambiguous/contradictory
    assessments are invalid. No database work or input mutation occurs here.
    """
    if observation_id is not None and (not isinstance(observation_id, str) or not observation_id.strip()):
        raise RiskInputError("missing_observation_id")
    ids = set()
    finding_ids = set()
    for finding in findings:
        validate_finding(finding, observation_id)
        ids.add(finding.observation_id)
        identifier = getattr(finding, "detected_hazard_id", None)
        if identifier is not None:
            if identifier in finding_ids:
                raise RiskInputError("duplicate_persisted_finding_id")
            finding_ids.add(identifier)
    if len(ids) > 1:
        raise RiskInputError("mixed_observations")
    target = observation_id if observation_id is not None else next(iter(ids), None)
    pool = defaultdict(list)
    for assessment in assessments:
        validate_finding(assessment, target)
        try:
            validate_assessment_values(assessment)
        except ValueError as error:
            raise RiskInputError(f"invalid_assessment_values: {error}") from error
        pool[_key(assessment)].append(assessment)
    for candidates in pool.values():
        signatures = {(a.severity, a.likelihood, a.exposure, a.risk_score, a.risk_band)
                      for a in candidates}
        if len(signatures) > 1:
            raise RiskInputError("ambiguous_duplicate_assessments")
    matches = []
    for finding in findings:
        candidates = pool[_key(finding)]
        matches.append(candidates.pop() if candidates else None)
    if any(pool.values()):
        raise RiskInputError("orphan_or_unmatched_assessment")
    return matches
