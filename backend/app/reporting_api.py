"""Additive authenticated Reporting endpoints; existing reports stay unchanged."""
import logging
from contextlib import contextmanager

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .auth import require_safety_manager
from .database import get_db
from .db_models import UserAccount
from .reporting_agent import ConsolidatedReport, DownloadRequest, ReportSelection
from .reporting_service import ReportSourceError, load_authorized_report
from .consolidated_report_pdf import render_consolidated_report_pdf, safe_report_filename
from .retrieval_errors import retrieval_error

router = APIRouter(prefix="/reports/consolidated", tags=["Reporting Agent"])
logger = logging.getLogger(__name__)
REPORT_HEADERS = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}


@contextmanager
def reporting_read_session(db):
    """Auth may have queried db already. Use a NEW connection for PostgreSQL.

    Isolation/read-only options are installed BEFORE any SQL on that connection.
    SQLite fixtures use their explicit transaction; not a PostgreSQL guarantee.
    No mutations/commit are issued by Reporting.
    """
    if db.get_bind().dialect.name == "postgresql":
        with db.get_bind().engine.connect().execution_options(
            isolation_level="REPEATABLE READ", postgresql_readonly=True,
        ) as connection:
            with Session(bind=connection, autoflush=False) as source_session:
                yield source_session, "postgresql_repeatable_read"
    else:
        with db.no_autoflush:
            yield db, "fixture_transaction"


def _read(selection, db, actor):
    if db is None:
        raise HTTPException(503, detail={"code": "persistence_unavailable"}, headers=REPORT_HEADERS)
    try:
        with reporting_read_session(db) as (source, consistency):
            current_actor = source.get(UserAccount, actor.user_id)
            if current_actor is None or not current_actor.is_active:
                raise HTTPException(401, detail={"code": "invalid_session"}, headers=REPORT_HEADERS)
            return load_authorized_report(source, current_actor, selection, consistency=consistency)
    except ReportSourceError as error:
        raise HTTPException(error.status, detail={"code": error.code}, headers=REPORT_HEADERS) from None
    except SQLAlchemyError as error:
        failure = retrieval_error(error, operation="consolidated_source_read", logger=logger)
        failure.headers = REPORT_HEADERS
        raise failure from None
    except HTTPException:
        raise
    except Exception as error:
        failure = retrieval_error(error, operation="consolidated_source_assembly", logger=logger)
        failure.headers = REPORT_HEADERS
        raise failure from None


@router.post("/preview", response_model=ConsolidatedReport)
def preview_report(selection: ReportSelection, response: Response,
                   actor: UserAccount = Depends(require_safety_manager), db=Depends(get_db)):
    response.headers.update(REPORT_HEADERS)
    return _read(selection, db, actor).report


@router.post("/download")
def download_report(request: DownloadRequest, actor: UserAccount = Depends(require_safety_manager), db=Depends(get_db)):
    loaded = _read(request.selection, db, actor)
    if loaded.report.source_fingerprint != request.expected_source_fingerprint:
        raise HTTPException(409, detail={"code": "source_changed", "message": "Saved source information changed; generate a new preview."}, headers=REPORT_HEADERS)
    try:
        content = render_consolidated_report_pdf(loaded.report, loaded.images)
    except Exception:
        logger.error("Consolidated PDF rendering failed")
        raise HTTPException(500, detail={"code": "pdf_generation_failed"}, headers=REPORT_HEADERS) from None
    return Response(content=content, media_type="application/pdf", headers={
        **REPORT_HEADERS, "Content-Disposition": f'attachment; filename="{safe_report_filename(loaded.report)}"',
    })
