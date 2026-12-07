"""Fail-closed R003 guards; install before application/test imports."""
import os
from pathlib import Path
import secrets
import socket
import sys

STATS = {"sqlite_memory_connections": 0, "rejected_database_connections": 0,
         "blocked_network_connections": 0, "internal_socketpairs": 0}
_installed = False


def install_guards():
    global _installed
    if _installed:
        return STATS
    if any(name in sys.modules for name in ("app.main", "backend.app.main")):
        raise RuntimeError("R003 guards must precede application imports")
    for key in list(os.environ):
        if key.startswith("PG") or "DATABASE_URL" in key or key.startswith("SAFESITE_"):
            del os.environ[key]
    os.environ.update(DATABASE_URL="", TEST_DATABASE_URL="", PYTHON_DOTENV_DISABLED="1",
        PYTHONDONTWRITEBYTECODE="1", PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
        SAFESITE_JWT_SECRET=secrets.token_urlsafe(48), HAZARD_DETECTOR_MODE="mock", YOLO_AUTOINSTALL="False")
    os.environ.pop("HAZARD_DETECTOR_WEIGHTS", None)
    sys.dont_write_bytecode = True
    import dotenv

    def no_dotenv(*args, **kwargs):
        raise RuntimeError("R003 forbids application environment-file loading")

    dotenv.load_dotenv = no_dotenv
    dotenv.dotenv_values = no_dotenv
    from sqlalchemy import event
    from sqlalchemy.engine import Engine

    @event.listens_for(Engine, "do_connect")
    def memory_only(dialect, record, args, kwargs):
        if dialect.name != "sqlite" or not args or args[0] != ":memory:":
            STATS["rejected_database_connections"] += 1
            raise RuntimeError("R003 permits explicit SQLite :memory: only")
        STATS["sqlite_memory_connections"] += 1

    def no_network(*args, **kwargs):
        STATS["blocked_network_connections"] += 1
        raise RuntimeError("R003 forbids outbound network connections")

    original_connect = socket.socket.connect

    def guarded_connect(sock, address):
        caller = sys._getframe(1)
        if (caller.f_code.co_name == "_fallback_socketpair"
            and Path(caller.f_code.co_filename).resolve() == Path(socket.__file__).resolve()
            and isinstance(address, tuple) and address[0] in ("127.0.0.1", "::1")
            and caller.f_locals.get("lsock") is not None
            and caller.f_locals["lsock"].getsockname()[:2] == address[:2]):
            STATS["internal_socketpairs"] += 1
            return original_connect(sock, address)
        return no_network()

    socket.create_connection = no_network
    socket.socket.connect = guarded_connect
    socket.socket.connect_ex = no_network
    _installed = True
    return STATS
