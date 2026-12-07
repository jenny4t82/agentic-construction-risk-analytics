"""Bounded observation discovery; workflow metadata is not a Compliance outcome."""
from sqlalchemy import and_, case, exists, func, select
from sqlalchemy.orm import selectinload, load_only
from .db_models import Observation, DetectedHazardRecord, ComplianceEvaluation, ComplianceEvaluationResult, ComplianceReview


def compliance_observation_page(db, *, observation_id=None, work_area=None, start=None,
                                end=None, workflow="all", limit=25, offset=0):
    ranked = select(
        ComplianceEvaluation.evaluation_id.label("id"),
        func.row_number().over(partition_by=ComplianceEvaluation.observation_id,
            order_by=(ComplianceEvaluation.evaluated_at.desc(), ComplianceEvaluation.evaluation_id.desc())).label("position"),
    ).subquery()
    reviewed = exists(select(ComplianceReview.review_id).join(ComplianceEvaluationResult,
        ComplianceReview.evaluation_result_id == ComplianceEvaluationResult.evaluation_result_id
    ).where(ComplianceEvaluationResult.evaluation_id == ComplianceEvaluation.evaluation_id)).correlate(ComplianceEvaluation)
    state = case((ComplianceEvaluation.evaluation_id.is_(None), "not_checked"),
                 (reviewed, "reviewed"), else_="evaluated")
    stmt = select(Observation, ComplianceEvaluation, state.label("workflow")).outerjoin(
        ComplianceEvaluation, and_(ComplianceEvaluation.observation_id == Observation.observation_id,
            ComplianceEvaluation.evaluation_id.in_(select(ranked.c.id).where(ranked.c.position == 1))))
    if observation_id is not None:
        stmt = stmt.where(Observation.observation_id == observation_id)
    if work_area is not None:
        stmt = stmt.where(Observation.work_area == work_area)
    if start is not None:
        stmt = stmt.where(Observation.observed_at >= start)
    if end is not None:
        stmt = stmt.where(Observation.observed_at < end)
    if workflow != "all":
        stmt = stmt.where(state == workflow)
    # Count before page slicing; no all-observation hydration or review-history download.
    total = db.execute(select(func.count()).select_from(stmt.subquery()).execution_options(autoflush=False)).scalar_one()
    rows = db.execute(stmt.order_by(Observation.observed_at.desc(), Observation.observation_id.desc())
        .limit(limit).offset(offset).options(
            load_only(ComplianceEvaluation.evaluation_id, ComplianceEvaluation.observation_id,
                      ComplianceEvaluation.work_area, ComplianceEvaluation.policy_version,
                      ComplianceEvaluation.evaluation_status, ComplianceEvaluation.evaluated_at,
                      ComplianceEvaluation.created_by_user_id),
            selectinload(Observation.detected_hazards).selectinload(DetectedHazardRecord.assessments)
        ).execution_options(autoflush=False)).all()
    return {"items": [{"observation": observation, "workflow_status": workflow_status,
                       "latest_evaluation": None if evaluation is None else {
                           "evaluation_id": str(evaluation.evaluation_id),
                           "observation_id": evaluation.observation_id,
                           "work_area": evaluation.work_area, "policy_version": evaluation.policy_version,
                           "evaluation_status": evaluation.evaluation_status,
                           "evaluated_at": evaluation.evaluated_at,
                           "created_by_user_id": evaluation.created_by_user_id,
                       }} for observation, evaluation, workflow_status in rows],
            "total": total, "limit": limit, "offset": offset}
