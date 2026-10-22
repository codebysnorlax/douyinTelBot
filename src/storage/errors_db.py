"""
Server Errors Database Module
Manages a separate SQLite database for server error logs, crash traces,
download failure events, and system anomalies accessible via /admin and /errors.
"""

import math
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

from src.storage import paths

_lock = threading.Lock()


def get_errors_connection() -> sqlite3.Connection:
    """Creates a configured connection to the separate errors SQLite database."""
    db_file = paths.get_errors_db_path()
    db_file.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_file), timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA busy_timeout=5000;")
    return conn


def init_errors_db():
    """Initializes the error logging schema and indexes."""
    with _lock:
        with get_errors_connection() as conn:
            conn.execute("""
            CREATE TABLE IF NOT EXISTS server_errors (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                error_type TEXT NOT NULL,
                message TEXT NOT NULL,
                traceback TEXT,
                module TEXT,
                user_id INTEGER,
                video_id TEXT,
                created_at TEXT NOT NULL
            );
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_err_created ON server_errors(created_at);")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_err_type ON server_errors(error_type);")


def record_error(
    error_type: str,
    message: str,
    traceback_str: str = "",
    module: str = "",
    user_id: int | None = None,
    video_id: str | None = None
) -> int:
    """Logs a server exception or failure event into the separate errors database."""
    now = datetime.now().isoformat()
    init_errors_db()
    with _lock:
        with get_errors_connection() as conn:
            cursor = conn.execute("""
            INSERT INTO server_errors (
                error_type, message, traceback, module, user_id, video_id, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?);
            """, (
                str(error_type),
                str(message),
                str(traceback_str or ""),
                str(module or ""),
                user_id,
                video_id,
                now
            ))
            return cursor.lastrowid or 0


def get_errors(page: int = 1, page_size: int = 5) -> tuple[list[dict], int, int]:
    """Returns paginated list of recorded server errors, total count, and total pages."""
    init_errors_db()
    with _lock:
        with get_errors_connection() as conn:
            total_count = conn.execute("SELECT COUNT(*) FROM server_errors;").fetchone()[0]
            if total_count == 0:
                return [], 0, 1

            total_pages = max(1, math.ceil(total_count / page_size))
            cur_page = max(1, min(page, total_pages))
            offset = (cur_page - 1) * page_size

            rows = conn.execute("""
            SELECT id, error_type, message, module, user_id, video_id, created_at
            FROM server_errors
            ORDER BY id DESC LIMIT ? OFFSET ?;
            """, (page_size, offset)).fetchall()

            return [dict(r) for r in rows], total_count, total_pages


def get_error_by_id(error_id: int) -> dict | None:
    """Returns full details of an error including full stack traceback."""
    init_errors_db()
    with _lock:
        with get_errors_connection() as conn:
            row = conn.execute("SELECT * FROM server_errors WHERE id = ?;", (error_id,)).fetchone()
            return dict(row) if row else None


def count_errors() -> int:
    """Returns total number of recorded server errors."""
    init_errors_db()
    with _lock:
        with get_errors_connection() as conn:
            return conn.execute("SELECT COUNT(*) FROM server_errors;").fetchone()[0]


def clear_all_errors() -> int:
    """Purges all recorded server errors from the database."""
    init_errors_db()
    with _lock:
        conn = get_errors_connection()
        try:
            with conn:
                cursor = conn.execute("DELETE FROM server_errors;")
                count = cursor.rowcount
            conn.isolation_level = None
            conn.execute("VACUUM;")
            return count
        finally:
            conn.close()
