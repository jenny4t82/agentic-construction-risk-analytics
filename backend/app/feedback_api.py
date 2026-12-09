"""User feedback: any logged-in user may add an entry; only an Administrator may read the summary.

Append-only: there are no update or delete routes. The user id always comes from the
login token, never from the request body.
"""

from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .auth import get_current_user, require_admin
from .database import get_db
from .db_models import FEEDBACK_CATEGORIES, FEEDBACK_TARGETS, UserAccount, UserFeedback

router = APIRouter(tags=["Feedback"])

DAY_WINDOW = 30


class FeedbackCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: Literal["satisfied", "area_to_improve", "not_satisfied", "problem_not_addressed"]
    target: Literal[
        "overview", "safety_agent", "observations", "cases_and_alerts", "work_areas", "recurrence",
        "compliance", "insurance", "reporting", "profile", "settings", "admin",
    ]
    comment: Optional[str] = Field(default=None, max_length=500)

    @field_validator("comment")
    @classmethod
    def blank_comment_is_none(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        return value or None


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _payload(row: UserFeedback) -> dict[str, Any]:
    return {
        "feedback_id": row.feedback_id, "user_id": row.user_id, "category": row.category,
        "target": row.target, "comment": row.comment,
        "created_at": _as_utc(row.created_at).isoformat() if row.created_at else None,
    }


@router.post("/feedback", status_code=201)
def submit_feedback(
    request: FeedbackCreateRequest,
    actor: UserAccount = Depends(get_current_user),
    db: Optional[Session] = Depends(get_db),
) -> dict[str, Any]:
    if db is None:
        raise HTTPException(status_code=503, detail="Database is not configured")
    row = UserFeedback(user_id=actor.user_id, category=request.category, target=request.target, comment=request.comment)
    try:
        db.add(row)
        db.flush()
        db.refresh(row)
    except SQLAlchemyError as error:
        raise HTTPException(status_code=500, detail="Feedback could not be saved") from error
    return _payload(row)


@router.get("/admin/feedback")
def admin_feedback_summary(
    recent: int = Query(default=20, ge=1, le=100),
    _: UserAccount = Depends(require_admin),
    db: Optional[Session] = Depends(get_db),
) -> dict[str, Any]:
    if db is None:
        raise HTTPException(status_code=503, detail="Database is not configured")
    try:
        total = db.scalar(select(func.count()).select_from(UserFeedback)) or 0
        by_category = dict.fromkeys(FEEDBACK_CATEGORIES, 0)
        for category, count in db.execute(select(UserFeedback.category, func.count()).group_by(UserFeedback.category)):
            by_category[category] = count
        by_target = dict.fromkeys(FEEDBACK_TARGETS, 0)
        for target, count in db.execute(select(UserFeedback.target, func.count()).group_by(UserFeedback.target)):
            by_target[target] = count
        # Days are UTC calendar days in a bounded window; only days with entries are returned.
        since = datetime.now(timezone.utc) - timedelta(days=DAY_WINDOW)
        days = Counter(
            _as_utc(created).date().isoformat()
            for created in db.scalars(select(UserFeedback.created_at).where(UserFeedback.created_at >= since))
        )
        rows = db.scalars(select(UserFeedback).order_by(UserFeedback.created_at.desc(), UserFeedback.feedback_id.desc()).limit(recent)).all()
    except SQLAlchemyError as error:
        raise HTTPException(status_code=500, detail="Feedback summary unavailable") from error
    return {
        "total": total,
        "by_category": by_category,
        "by_target": by_target,
        "by_day": [{"day": day, "count": days[day]} for day in sorted(days)],
        "day_window_days": DAY_WINDOW,
        "recent": [_payload(row) for row in rows],
    }
