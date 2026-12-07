"""Explicit launcher entry point. Import is inert; never provisions signing secrets."""

import os
from pathlib import Path

from .database import get_database_url, project_dotenv_text
from .database_config import DatabaseConfigurationError, require_signing_setting


def launch(profile: str = "local") -> None:
    if profile not in {"local", "demo"}:
        raise DatabaseConfigurationError("Database profile is not permitted.")
    get_database_url(profile=profile)  # Validate before any server/driver import.
    signing = require_signing_setting(os.environ, project_dotenv_text())
    os.environ["SAFESITE_DATABASE_PROFILE"] = profile
    os.environ["SAFESITE_JWT_SECRET"] = signing
    os.environ["YOLO_AUTOINSTALL"] = "False"
    os.environ["HAZARD_DETECTOR_WEIGHTS"] = str(Path(__file__).resolve().parents[2] / "weights" / "best.pt")
    os.environ.pop("HAZARD_DETECTOR_MODE", None)
    import uvicorn
    uvicorn.run("backend.app.main:app", host="127.0.0.1", port=8000)


def main() -> int:
    import sys
    failed = False
    try:
        launch(sys.argv[1] if len(sys.argv) == 2 else "local")
    except Exception:
        failed = True
    if failed:
        print("Local startup failed; check configuration through the authorized setup process.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
