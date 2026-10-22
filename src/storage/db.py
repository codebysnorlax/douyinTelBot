"""
SQLite Database Module for Douyin Downloader
Handles persistence, user tracking, download caching, and deduplication with WAL mode.
"""

import math
import sqlite3
import threading
from datetime import datetime
from typing import Any

from src.storage import paths

_lock = threading.Lock()


def get_connection() -> sqlite3.Connection:
    """Creates a connection with WAL mode enabled for high concurrency."""
    db_path = paths.get_db_path()
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    return conn


def init_db():
    """Initializes SQLite schema if not exists, applying non-destructive column migrations."""
    with _lock:
        with get_connection() as conn:
            conn.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                last_name TEXT,
                created_at TEXT,
                last_active TEXT,
                total_downloads INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS videos (
                video_id TEXT PRIMARY KEY,
                url TEXT,
                title TEXT,
                filesize INTEGER DEFAULT 0,
                telegram_file_id TEXT,
                telegram_audio_id TEXT,
                created_at TEXT,
                updated_at TEXT,
                downloads_count INTEGER DEFAULT 1
            );

            CREATE TABLE IF NOT EXISTS downloads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                video_id TEXT,
                status TEXT,
                created_at TEXT,
                FOREIGN KEY (user_id) REFERENCES users(user_id),
                FOREIGN KEY (video_id) REFERENCES videos(video_id)
            );

            CREATE INDEX IF NOT EXISTS idx_videos_id ON videos(video_id);
            CREATE INDEX IF NOT EXISTS idx_downloads_user ON downloads(user_id);
            """)

            # Dynamic migrations for schema additions
            migrations = [
                ("telegram_audio_id", "TEXT"),
                ("width", "INTEGER DEFAULT 0"),
                ("height", "INTEGER DEFAULT 0"),
                ("duration", "REAL DEFAULT 0"),
                ("quality", "TEXT"),
                ("codec", "TEXT"),
                ("format", "TEXT DEFAULT 'MP4'"),
                ("bitrate", "INTEGER DEFAULT 0"),
            ]
            for col, col_def in migrations:
                try:
                    conn.execute(f"ALTER TABLE videos ADD COLUMN {col} {col_def};")
                except sqlite3.OperationalError:
                    pass


def upsert_user(user_id: int, username: str | None = None, first_name: str | None = None, last_name: str | None = None):
    """Registers a new user or updates their last active timestamp."""
    now = datetime.now().isoformat()
    with _lock:
        with get_connection() as conn:
            conn.execute("""
            INSERT INTO users (user_id, username, first_name, last_name, created_at, last_active, total_downloads)
            VALUES (?, ?, ?, ?, ?, ?, 0)
            ON CONFLICT(user_id) DO UPDATE SET
                username = COALESCE(excluded.username, users.username),
                first_name = COALESCE(excluded.first_name, users.first_name),
                last_name = COALESCE(excluded.last_name, users.last_name),
                last_active = excluded.last_active;
            """, (user_id, username, first_name, last_name, now, now))


def get_cached_video(video_id: str) -> dict | None:
    """Retrieves cached video metadata and Telegram file_id by video ID."""
    with _lock:
        with get_connection() as conn:
            cursor = conn.execute("SELECT * FROM videos WHERE video_id = ?;", (video_id,))
            row = cursor.fetchone()
            return dict(row) if row else None


def record_video(
    video_id: str,
    url: str,
    title: str,
    filesize: int,
    telegram_file_id: str | None = None,
    telegram_audio_id: str | None = None,
    width: int = 0,
    height: int = 0,
    duration: float = 0.0,
    quality: str = "HD",
    codec: str = "H264/AAC",
    format: str = "MP4",
    bitrate: int = 0,
):
    """Inserts or updates video details in the database."""
    now = datetime.now().isoformat()
    with _lock:
        with get_connection() as conn:
            conn.execute("""
            INSERT INTO videos (
                video_id, url, title, filesize, telegram_file_id, telegram_audio_id,
                created_at, updated_at, downloads_count,
                width, height, duration, quality, codec, format, bitrate
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(video_id) DO UPDATE SET
                downloads_count = videos.downloads_count + 1,
                updated_at = excluded.updated_at,
                telegram_file_id = COALESCE(excluded.telegram_file_id, videos.telegram_file_id),
                telegram_audio_id = COALESCE(excluded.telegram_audio_id, videos.telegram_audio_id),
                width = CASE WHEN excluded.width > 0 THEN excluded.width ELSE videos.width END,
                height = CASE WHEN excluded.height > 0 THEN excluded.height ELSE videos.height END,
                duration = CASE WHEN excluded.duration > 0 THEN excluded.duration ELSE videos.duration END,
                quality = COALESCE(excluded.quality, videos.quality),
                codec = COALESCE(excluded.codec, videos.codec),
                format = COALESCE(excluded.format, videos.format),
                bitrate = CASE WHEN excluded.bitrate > 0 THEN excluded.bitrate ELSE videos.bitrate END;
            """, (
                video_id, url, title, filesize, telegram_file_id, telegram_audio_id,
                now, now, width, height, duration, quality, codec, format, bitrate
            ))


def update_telegram_file_id(video_id: str, file_id: str, audio_id: str | None = None):
    """Caches Telegram file_id (and optional audio_id) for instant future delivery."""
    now = datetime.now().isoformat()
    with _lock:
        with get_connection() as conn:
            if audio_id:
                conn.execute("""
                UPDATE videos
                SET telegram_file_id = ?, telegram_audio_id = ?, updated_at = ?
                WHERE video_id = ?;
                """, (file_id, audio_id, now, video_id))
            else:
                conn.execute("""
                UPDATE videos
                SET telegram_file_id = ?, updated_at = ?
                WHERE video_id = ?;
                """, (file_id, now, video_id))


def record_download(user_id: int, video_id: str, status: str = "completed"):
    """Logs download event and increments user total downloads."""
    now = datetime.now().isoformat()
    with _lock:
        with get_connection() as conn:
            conn.execute("""
            INSERT INTO downloads (user_id, video_id, status, created_at)
            VALUES (?, ?, ?, ?);
            """, (user_id, video_id, status, now))

            if status == "completed":
                conn.execute("""
                UPDATE users
                SET total_downloads = total_downloads + 1, last_active = ?
                WHERE user_id = ?;
                """, (now, user_id))


def get_user_stats(user_id: int) -> dict:
    """Returns statistics for a specific user."""
    with _lock:
        with get_connection() as conn:
            u_row = conn.execute("SELECT * FROM users WHERE user_id = ?;", (user_id,)).fetchone()
            d_count = conn.execute(
                "SELECT COUNT(*) as cnt FROM downloads WHERE user_id = ? AND status = 'completed';",
                (user_id,)
            ).fetchone()["cnt"]
            return {
                "user": dict(u_row) if u_row else None,
                "completed_downloads": d_count,
            }


def get_system_stats() -> dict:
    """Returns high-level system-wide usage metrics."""
    with _lock:
        with get_connection() as conn:
            total_users = conn.execute("SELECT COUNT(*) as c FROM users;").fetchone()["c"]
            unique_videos = conn.execute("SELECT COUNT(*) as c FROM videos;").fetchone()["c"]
            cached_tg = conn.execute(
                "SELECT COUNT(*) as c FROM videos WHERE telegram_file_id IS NOT NULL;"
            ).fetchone()["c"]
            total_downloads = conn.execute(
                "SELECT COUNT(*) as c FROM downloads WHERE status = 'completed';"
            ).fetchone()["c"]
            return {
                "total_users": total_users,
                "unique_videos": unique_videos,
                "cached_telegram_files": cached_tg,
                "total_completed_downloads": total_downloads,
            }


def get_recent_downloads(limit: int = 10) -> list[dict]:
    """Returns the most recent download actions."""
    with _lock:
        with get_connection() as conn:
            rows = conn.execute("""
            SELECT d.id, d.user_id, d.video_id, d.status, d.created_at, v.title
            FROM downloads d
            LEFT JOIN videos v ON d.video_id = v.video_id
            ORDER BY d.id DESC LIMIT ?;
            """, (limit,)).fetchall()
            return [dict(r) for r in rows]


def get_top_users(limit: int = 10) -> list[dict]:
    """Returns top users ranked by total download count."""
    with _lock:
        with get_connection() as conn:
            rows = conn.execute("""
            SELECT user_id, username, first_name, total_downloads, last_active
            FROM users
            ORDER BY total_downloads DESC LIMIT ?;
            """, (limit,)).fetchall()
            return [dict(r) for r in rows]


def get_video_history(page: int = 1, per_page: int = 5) -> tuple[list[dict], int]:
    """Returns paginated list of recorded media."""
    offset = (page - 1) * per_page
    with _lock:
        with get_connection() as conn:
            total = conn.execute("SELECT COUNT(*) as cnt FROM videos;").fetchone()["cnt"]
            total_pages = max(1, math.ceil(total / per_page))
            rows = conn.execute("""
            SELECT * FROM videos
            ORDER BY created_at DESC LIMIT ? OFFSET ?;
            """, (per_page, offset)).fetchall()
            return [dict(r) for r in rows], total_pages


def count_video_history() -> int:
    """Returns total number of recorded videos in database."""
    with _lock:
        with get_connection() as conn:
            return conn.execute("SELECT COUNT(*) as cnt FROM videos;").fetchone()["cnt"]


def purge_all_cached_file_ids() -> int:
    """Clears cached Telegram file IDs."""
    with _lock:
        with get_connection() as conn:
            cursor = conn.execute("""
            UPDATE videos
            SET telegram_file_id = NULL, telegram_audio_id = NULL
            WHERE telegram_file_id IS NOT NULL;
            """)
            return cursor.rowcount
