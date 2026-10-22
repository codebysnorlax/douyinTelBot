"""
SQLite Database Module for Douyin Downloader
Handles persistence, user tracking, download caching, and deduplication.
"""

import math
import sqlite3
import threading
from pathlib import Path
from datetime import datetime

DB_PATH = Path("douyin_bot.db")
_lock = threading.Lock()


def get_connection() -> sqlite3.Connection:
    """Creates a connection with WAL mode enabled for high concurrency."""
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    return conn


def init_db():
    """Initializes SQLite schema if not exists."""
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

            # Dynamic migration check for existing tables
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
    """
    Checks if a video has already been recorded/downloaded.
    Returns dictionary with cached metadata and telegram_file_id if present.
    """
    with _lock:
        with get_connection() as conn:
            cur = conn.execute("SELECT * FROM videos WHERE video_id = ?", (str(video_id),))
            row = cur.fetchone()
            if row:
                return dict(row)
    return None


def record_video(
    video_id: str,
    url: str,
    title: str,
    filesize: int,
    telegram_file_id: str | None = None,
    width: int = 0,
    height: int = 0,
    duration: float = 0.0,
    quality: str = "",
    codec: str = "",
    format: str = "MP4",
    bitrate: int = 0
):
    """Inserts or updates a video record and increments download count."""
    now = datetime.now().isoformat()
    with _lock:
        with get_connection() as conn:
            conn.execute("""
            INSERT INTO videos (
                video_id, url, title, filesize, telegram_file_id,
                width, height, duration, quality, codec, format, bitrate,
                created_at, updated_at, downloads_count
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
            ON CONFLICT(video_id) DO UPDATE SET
                title = COALESCE(excluded.title, videos.title),
                filesize = CASE WHEN excluded.filesize > 0 THEN excluded.filesize ELSE videos.filesize END,
                telegram_file_id = COALESCE(excluded.telegram_file_id, videos.telegram_file_id),
                width = CASE WHEN excluded.width > 0 THEN excluded.width ELSE videos.width END,
                height = CASE WHEN excluded.height > 0 THEN excluded.height ELSE videos.height END,
                duration = CASE WHEN excluded.duration > 0 THEN excluded.duration ELSE videos.duration END,
                quality = COALESCE(NULLIF(excluded.quality, ''), videos.quality),
                codec = COALESCE(NULLIF(excluded.codec, ''), videos.codec),
                format = COALESCE(NULLIF(excluded.format, ''), videos.format),
                bitrate = CASE WHEN excluded.bitrate > 0 THEN excluded.bitrate ELSE videos.bitrate END,
                updated_at = excluded.updated_at,
                downloads_count = videos.downloads_count + 1;
            """, (
                str(video_id), url, title, filesize, telegram_file_id,
                width, height, duration, quality, codec, format, bitrate,
                now, now
            ))


def update_video_metadata(
    video_id: str,
    width: int = 0,
    height: int = 0,
    duration: float = 0.0,
    quality: str = "",
    codec: str = "",
    format: str = "MP4",
    bitrate: int = 0
):
    """Updates technical metadata specifications for an existing video."""
    with _lock:
        with get_connection() as conn:
            conn.execute("""
            UPDATE videos SET
                width = CASE WHEN ? > 0 THEN ? ELSE width END,
                height = CASE WHEN ? > 0 THEN ? ELSE height END,
                duration = CASE WHEN ? > 0 THEN ? ELSE duration END,
                quality = COALESCE(NULLIF(?, ''), quality),
                codec = COALESCE(NULLIF(?, ''), codec),
                format = COALESCE(NULLIF(?, ''), format),
                bitrate = CASE WHEN ? > 0 THEN ? ELSE bitrate END
            WHERE video_id = ?
            """, (
                width, width, height, height, duration, duration,
                quality, codec, format, bitrate, bitrate, str(video_id)
            ))


def update_file_id(video_id: str, telegram_file_id: str):
    """Attaches a Telegram file_id to a cached video for instant re-sharing."""
    now = datetime.now().isoformat()
    with _lock:
        with get_connection() as conn:
            conn.execute("""
            UPDATE videos
            SET telegram_file_id = ?, updated_at = ?
            WHERE video_id = ?;
            """, (telegram_file_id, now, str(video_id)))


def update_audio_id(video_id: str, telegram_audio_id: str):
    """Attaches a Telegram file_id for the extracted audio track."""
    now = datetime.now().isoformat()
    with _lock:
        with get_connection() as conn:
            conn.execute("""
            UPDATE videos
            SET telegram_audio_id = ?, updated_at = ?
            WHERE video_id = ?;
            """, (telegram_audio_id, now, str(video_id)))


def log_download_task(user_id: int, video_id: str, status: str = "completed"):
    """Logs a completed or failed download task for auditing and metrics."""
    now = datetime.now().isoformat()
    with _lock:
        with get_connection() as conn:
            conn.execute("""
            INSERT INTO downloads (user_id, video_id, status, created_at)
            VALUES (?, ?, ?, ?);
            """, (user_id, str(video_id), status, now))

            if status == "completed":
                conn.execute("""
                UPDATE users
                SET total_downloads = total_downloads + 1, last_active = ?
                WHERE user_id = ?;
                """, (now, user_id))


def get_system_stats() -> dict:
    """Returns database metrics."""
    with _lock:
        with get_connection() as conn:
            total_users = conn.execute("SELECT COUNT(*) FROM users;").fetchone()[0]
            total_videos = conn.execute("SELECT COUNT(*) FROM videos;").fetchone()[0]
            cached_files = conn.execute("SELECT COUNT(*) FROM videos WHERE telegram_file_id IS NOT NULL;").fetchone()[0]
            total_downloads = conn.execute("SELECT COUNT(*) FROM downloads WHERE status = 'completed';").fetchone()[0]

            return {
                "total_users": total_users,
                "unique_videos": total_videos,
                "cached_telegram_files": cached_files,
                "total_completed_downloads": total_downloads,
            }


def get_recent_downloads(limit: int = 5, exclude_user_id: int | None = None) -> list[dict]:
    """Returns recent download records with post details, optionally excluding a user."""
    with _lock:
        with get_connection() as conn:
            where_sql = "WHERE d.user_id != ?" if exclude_user_id else ""
            params = (exclude_user_id, limit) if exclude_user_id else (limit,)
            cur = conn.execute(f"""
            SELECT d.id, d.user_id, d.video_id, d.status, d.created_at,
                   v.title, v.filesize, v.quality, v.format
            FROM downloads d
            LEFT JOIN videos v ON d.video_id = v.video_id
            {where_sql}
            ORDER BY d.id DESC LIMIT ?;
            """, params)
            return [dict(row) for row in cur.fetchall()]


def get_downloads_history(page: int = 1, page_size: int = 5, exclude_user_id: int | None = None) -> tuple[list[dict], int, int]:
    """
    Returns paginated download records, total count, and total pages.
    Excludes specified user_id (e.g. admin) if provided.
    Guarantees safe page clamping and high performance with indexes.
    """
    with _lock:
        with get_connection() as conn:
            where_sql = "WHERE d.user_id != ?" if exclude_user_id else ""
            count_where = "WHERE user_id != ?" if exclude_user_id else ""
            count_params = (exclude_user_id,) if exclude_user_id else ()

            cur = conn.execute(f"SELECT COUNT(*) FROM downloads {count_where};", count_params)
            total_count = cur.fetchone()[0]
            if total_count == 0:
                return [], 0, 1
            total_pages = max(1, math.ceil(total_count / page_size))
            cur_page = max(1, min(page, total_pages))
            offset = (cur_page - 1) * page_size

            query_params = (exclude_user_id, page_size, offset) if exclude_user_id else (page_size, offset)
            cur = conn.execute(f"""
            SELECT d.id, d.user_id, d.video_id, d.status, d.created_at,
                   v.title, v.filesize, v.quality, v.format
            FROM downloads d
            LEFT JOIN videos v ON d.video_id = v.video_id
            {where_sql}
            ORDER BY d.id DESC LIMIT ? OFFSET ?;
            """, query_params)
            items = [dict(row) for row in cur.fetchall()]
            return items, total_count, total_pages


def get_all_downloads_for_export(exclude_user_id: int | None = None) -> list[dict]:
    """Returns all download records ordered chronologically for full audit export, optionally excluding a user."""
    with _lock:
        with get_connection() as conn:
            where_sql = "WHERE d.user_id != ?" if exclude_user_id else ""
            params = (exclude_user_id,) if exclude_user_id else ()
            cur = conn.execute(f"""
            SELECT d.id, d.user_id, u.username, u.first_name, d.video_id, d.status, d.created_at,
                   v.title, v.filesize, v.quality, v.format, v.downloads_count
            FROM downloads d
            LEFT JOIN users u ON d.user_id = u.user_id
            LEFT JOIN videos v ON d.video_id = v.video_id
            {where_sql}
            ORDER BY d.id DESC;
            """, params)
            return [dict(row) for row in cur.fetchall()]


def get_top_users(limit: int = 10) -> list[dict]:
    """Returns top active users."""
    with _lock:
        with get_connection() as conn:
            cur = conn.execute("""
            SELECT user_id, username, first_name, total_downloads, last_active
            FROM users
            ORDER BY total_downloads DESC, last_active DESC LIMIT ?;
            """, (limit,))
            return [dict(row) for row in cur.fetchall()]


# Auto-initialize on module load
init_db()

