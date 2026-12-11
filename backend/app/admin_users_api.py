"""Admin-only, read-only list of user accounts.

Only safe identity fields are returned: never password hashes or tokens. The response
models are explicit, so a new column on the accounts table can never leak by accident.
There are no write routes here.
"""

from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .auth import require_admin
from .database import get_db
from .db_models import UserAccount

router = APIRouter(tags=["Admin users"])

ROLES = ("user", "safety_officer", "admin")


class AdminUserRow(BaseModel):
    user_id: str
    email: str
    role: Literal["user", "safety_officer", "admin"]
    is_active: bool
    created_at: Optional[str]


class AdminUserRoleCounts(BaseModel):
    user: int
    safety_officer: int
    admin: int


class AdminUsersResponse(BaseModel):
    total: int
    active: int
    inactive: int
    by_role: AdminUserRoleCounts
    users: list[AdminUserRow]


def _iso(value: Optional[datetime]) -> Optional[str]:
    if value is None:
        return None
    return (value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)).isoformat()


@router.get("/admin/users", response_model=AdminUsersResponse)
def admin_list_users(
    q: Optional[str] = Query(default=None, max_length=255),
    _: UserAccount = Depends(require_admin),
    db: Optional[Session] = Depends(get_db),
) -> AdminUsersResponse:
    """Totals cover every account; `q` filters only the listed rows by email."""

    if db is None:
        raise HTTPException(status_code=503, detail="Database is not configured")
    try:
        by_role = dict.fromkeys(ROLES, 0)
        for role, count in db.execute(select(UserAccount.role, func.count()).group_by(UserAccount.role)):
            if role in by_role:
                by_role[role] = count
        active = db.scalar(select(func.count()).select_from(UserAccount).where(UserAccount.is_active.is_(True))) or 0
        total = db.scalar(select(func.count()).select_from(UserAccount)) or 0
        # Select columns explicitly so the password hash is never loaded.
        query = select(
            UserAccount.user_id, UserAccount.email, UserAccount.role, UserAccount.is_active, UserAccount.created_at,
        ).order_by(UserAccount.created_at, UserAccount.email)
        term = (q or "").strip().lower()
        if term:
            query = query.where(func.lower(UserAccount.email).contains(term, autoescape=True))
        rows = db.execute(query).all()
    except SQLAlchemyError as error:
        raise HTTPException(status_code=500, detail="User list unavailable") from error
    return AdminUsersResponse(
        total=total, active=active, inactive=total - active,
        by_role=AdminUserRoleCounts(**by_role),
        users=[
            AdminUserRow(user_id=r.user_id, email=r.email, role=r.role, is_active=bool(r.is_active), created_at=_iso(r.created_at))
            for r in rows
        ],
    )
