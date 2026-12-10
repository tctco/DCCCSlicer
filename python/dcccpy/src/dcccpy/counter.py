"""Local, privacy-conscious usage counters for dcccpy.

The counter stores event names and timestamps only. It never stores input paths,
output paths, command-line arguments, image data, or analysis results.
"""
from __future__ import annotations

from contextvars import ContextVar
from datetime import datetime, timezone
from functools import wraps
import os
from pathlib import Path
import sqlite3
import sys
from typing import Any, Callable, TypeVar, cast


F = TypeVar("F", bound=Callable[..., Any])
_API_CALL_ACTIVE: ContextVar[bool] = ContextVar("dcccpy_api_call_active", default=False)


def _enabled() -> bool:
    value = os.environ.get("DCCCPY_COUNTER_ENABLED", "1").strip().lower()
    return value not in {"0", "false", "no", "off"}


def _database_path() -> Path:
    explicit = os.environ.get("DCCCPY_COUNTER_DB")
    if explicit:
        return Path(explicit).expanduser()

    cache_dir = os.environ.get("DCCCPY_CACHE_DIR")
    if cache_dir:
        return Path(cache_dir).expanduser() / "usage.sqlite3"

    if sys.platform.startswith("win"):
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            return Path(local_app_data) / "dcccpy" / "usage.sqlite3"

    xdg_cache = os.environ.get("XDG_CACHE_HOME")
    if xdg_cache:
        return Path(xdg_cache).expanduser() / "dcccpy" / "usage.sqlite3"

    return Path.home() / ".cache" / "dcccpy" / "usage.sqlite3"


def _connect() -> sqlite3.Connection:
    path = _database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(path), timeout=5.0)
    connection.execute("PRAGMA busy_timeout = 5000")
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS usage_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            event_type TEXT NOT NULL CHECK (event_type IN ('api_call', 'execution')),
            api_name TEXT NOT NULL,
            returncode INTEGER
        )
        """
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_usage_events_type_name "
        "ON usage_events(event_type, api_name)"
    )
    return connection


def _record(event_type: str, api_name: str, returncode: int | None = None) -> None:
    """Write one event. Counter failures must never break DCCC processing."""
    if not _enabled():
        return

    connection: sqlite3.Connection | None = None
    try:
        connection = _connect()
        connection.execute(
            """
            INSERT INTO usage_events (timestamp, event_type, api_name, returncode)
            VALUES (?, ?, ?, ?)
            """,
            (
                datetime.now(timezone.utc).isoformat(timespec="seconds"),
                event_type,
                api_name or "unknown",
                returncode,
            ),
        )
        connection.commit()
    except Exception:
        # Usage tracking is best-effort and must not affect the main package.
        pass
    finally:
        if connection is not None:
            try:
                connection.close()
            except Exception:
                pass




def track_api_call(api_name: str) -> Callable[[F], F]:
    """Count an outermost public API call once, including calls that raise."""

    def decorator(function: F) -> F:
        @wraps(function)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            is_outermost = not _API_CALL_ACTIVE.get()
            token = _API_CALL_ACTIVE.set(True)

            try:
                result = function(*args, **kwargs)
            except Exception:
                if is_outermost:
                    _record("api_call", api_name, 1)
                raise
            else:
                if is_outermost:
                    _record("api_call", api_name, 0)
                return result
            finally:
                _API_CALL_ACTIVE.reset(token)

        return cast(F, wrapper)

    return decorator



def record_execution(command_name: str, returncode: int) -> None:
    """Record a DCCCcore process that was started and returned."""
    _record("execution", command_name, int(returncode))


def get_usage_stats() -> list[dict[str, Any]]:
    """Return aggregated local usage counts, grouped by event type and API."""
    if not _enabled():
        return []

    connection: sqlite3.Connection | None = None
    try:
        connection = _connect()
        rows = connection.execute(
            """
            SELECT event_type, api_name, COUNT(*) AS count,
                SUM(CASE WHEN returncode IS NOT NULL AND returncode != 0
                        THEN 1 ELSE 0 END) AS failed
            FROM usage_events
            GROUP BY event_type, api_name
            ORDER BY event_type, api_name
            """
        ).fetchall()
        return [
            {
                "event_type": row[0],
                "api_name": row[1],
                "count": int(row[2]),
                "failed": int(row[3] or 0),
            }
            for row in rows
        ]
    except Exception:
        return []
    finally:
        if connection is not None:
            connection.close()


def get_usage_events(limit: int = 100) -> list[dict[str, Any]]:
    """Return the newest local usage events (without command arguments or paths)."""
    if not _enabled():
        return []
    try:
        safe_limit = max(1, min(int(limit), 10000))
    except (TypeError, ValueError):
        safe_limit = 100

    connection: sqlite3.Connection | None = None
    try:
        connection = _connect()
        rows = connection.execute(
            """
            SELECT id, timestamp, event_type, api_name, returncode
            FROM usage_events
            ORDER BY id DESC
            LIMIT ?
            """,
            (safe_limit,),
        ).fetchall()
        return [
            {
                "id": int(row[0]),
                "timestamp": row[1],
                "event_type": row[2],
                "api_name": row[3],
                "returncode": row[4],
            }
            for row in rows
        ]
    except Exception:
        return []
    finally:
        if connection is not None:
            connection.close()


def reset_usage_stats() -> None:
    """Delete local usage events. Intended for explicit user-requested resets."""
    if not _enabled():
        return
    connection: sqlite3.Connection | None = None
    try:
        connection = _connect()
        connection.execute("DELETE FROM usage_events")
        connection.commit()
    except Exception:
        pass
    finally:
        if connection is not None:
            connection.close()
