"""Safe error boundaries for read-only retrieval, never successful-empty fallbacks."""

from functools import wraps
import json
import re

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from sqlalchemy.exc import OperationalError, SQLAlchemyError


def retrieval_error(error: Exception, *, operation: str, logger) -> HTTPException:
    """Record cause categories without exception text, SQL, parameters or identities."""
    original = getattr(error, "orig", None)
    state = getattr(original, "sqlstate", None) or getattr(original, "pgcode", None)
    state = state if isinstance(state, str) and re.fullmatch(r"[A-Z0-9]{5}", state) else None
    missing_schema = state in {"42P01", "42703"}
    # Explicit in-memory SQLite fixtures use the same boundary. Do not log the text.
    if state is None and getattr(original, "sqlite_errorname", None) == "SQLITE_ERROR":
        missing_schema = str(original).startswith(("no such table:", "no such column:"))
    if missing_schema:
        status, code = 503, "schema_unavailable"
        message = "Required database setup is incomplete. Ask an administrator to complete approved setup before retrying."
    elif isinstance(error, OperationalError) or (state is not None and state.startswith("08")):
        status, code = 503, "persistence_unavailable"
        message = "Database retrieval is temporarily unavailable. Retry or ask an administrator to check connectivity."
    elif isinstance(error, SQLAlchemyError):
        status, code = 500, "retrieval_failed"
        message = "Saved information could not be retrieved. Retry or contact an administrator."
    else:
        status, code = 500, "response_unavailable"
        message = "Saved information could not be assembled safely. Contact an administrator."
    logger.error("%s failed: category=%s exception=%s sqlstate=%s",
                 operation, code, type(error).__name__, state or "unavailable")
    return HTTPException(status, detail={"code": code, "message": message})


def insurance_read_boundary(function):
    """Keep authorization/not-found errors; fail visibly on query/encoding failures."""
    @wraps(function)
    def wrapped(*args, **kwargs):
        try:
            result = jsonable_encoder(function(*args, **kwargs))
            json.dumps(result, allow_nan=False)
            return result
        except HTTPException:
            raise
        except Exception as error:
            # Import logging only; never import application startup or a database.
            import logging
            raise retrieval_error(error, operation=function.__name__,
                                  logger=logging.getLogger(function.__module__)) from None
    return wrapped
