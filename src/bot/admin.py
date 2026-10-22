"""
Telegram Bot Admin Dashboard & Management Module
Generates system monitoring panels, metrics, media history, and temporary storage management.
Access is strictly gated to the configured admin_id.
"""

import time
import shutil
from pathlib import Path
from telebot import types

from src.system import env
from src.system.queue import queue_manager
from src.storage import db, paths
from src.bot import keyboards
from src.core import cookies

# Track process start time for uptime calculation
START_TIME = time.time()


def get_downloads_dir_info() -> tuple[int, float]:
    """Returns (file_count, total_mb) of temporary files in downloads directory."""
    dl_dir = paths.get_downloads_dir()
    if not dl_dir.exists():
        return 0, 0.0
    files = [f for f in dl_dir.glob("*") if f.is_file()]
    total_bytes = sum(f.stat().st_size for f in files)
    return len(files), total_bytes / (1024 * 1024)


def purge_temp_storage() -> tuple[int, float]:
    """Purges all downloaded temporary video and audio files from the downloads directory."""
    dl_dir = paths.get_downloads_dir()
    if not dl_dir.exists():
        return 0, 0.0

    files = [f for f in dl_dir.glob("*") if f.is_file()]
    count = len(files)
    total_bytes = sum(f.stat().st_size for f in files)
    for f in files:
        try:
            f.unlink()
        except Exception:
            pass
    return count, total_bytes / (1024 * 1024)


def build_admin_main_dashboard(admin_id: int) -> tuple[str, types.InlineKeyboardMarkup]:
    """Renders the top-level admin overview control panel."""
    db_stats = db.get_system_stats()
    q_stats = queue_manager.get_stats()
    uptime_sec = int(time.time() - START_TIME)
    uptime_str = f"{uptime_sec // 3600}h {(uptime_sec % 3600) // 60}m {uptime_sec % 60}s"

    total, used, free = shutil.disk_usage(paths.get_base_data_dir())
    free_gb = free / (1024 ** 3)
    f_count, f_mb = get_downloads_dir_info()

    text = (
        "<b>Admin Control Panel</b>\n\n"
        f"• <b>Admin ID:</b> <code>{admin_id}</code>\n"
        f"• <b>Platform:</b> {env.get_platform_name()}\n"
        f"• <b>Service Uptime:</b> {uptime_str}\n"
        f"• <b>Storage Free:</b> {free_gb:.1f} GB ({f_count} temp files, {f_mb:.1f} MB)\n"
        f"• <b>Total Users:</b> {db_stats['total_users']}\n"
        f"• <b>Completed Deliveries:</b> {db_stats['total_completed_downloads']}\n"
        f"• <b>Worker Pool:</b> {q_stats['max_workers']} (Pending Queue: {q_stats['queue_depth']})\n\n"
        "<i>Select a section below to inspect system details:</i>"
    )
    return text, keyboards.make_admin_main_keyboard()


def build_admin_server_panel() -> tuple[str, types.InlineKeyboardMarkup]:
    """Renders server hardware, memory, and engine health metrics."""
    uptime_sec = int(time.time() - START_TIME)
    uptime_str = f"{uptime_sec // 3600}h {(uptime_sec % 3600) // 60}m {uptime_sec % 60}s"

    total, used, free = shutil.disk_usage(paths.get_base_data_dir())
    free_gb = free / (1024 ** 3)
    used_gb = used / (1024 ** 3)
    total_gb = total / (1024 ** 3)

    tot_ram, avail_ram = env.get_system_ram_mb()
    used_ram = tot_ram - avail_ram
    ram_str = f"{used_ram} MB used / {tot_ram} MB total ({avail_ram} MB available)"

    channel, exec_path = env.find_browser_executable()
    browser_str = channel if channel else (Path(exec_path).name if exec_path else "Disabled / None")
    cookie_count = len(cookies.get_available_cookies())
    f_count, f_mb = get_downloads_dir_info()

    text = (
        "<b>Server & System Health</b>\n\n"
        f"• <b>Environment:</b> {env.get_platform_name()}\n"
        f"• <b>Service Uptime:</b> {uptime_str}\n"
        f"• <b>System RAM:</b> {ram_str}\n"
        f"• <b>Disk Usage:</b> {used_gb:.1f} GB used / {total_gb:.1f} GB total ({free_gb:.1f} GB free)\n"
        f"• <b>Browser Engine:</b> {browser_str}\n"
        f"• <b>Douyin Cookies:</b> {cookie_count} loaded\n"
        f"• <b>Local Downloads:</b> {f_count} files ({f_mb:.2f} MB)\n"
        f"• <b>DB Engine:</b> SQLite WAL (Active)"
    )
    return text, keyboards.make_back_to_menu_keyboard(refresh_callback="adm:server")


def build_admin_db_panel() -> tuple[str, types.InlineKeyboardMarkup]:
    """Renders database records, cached file counts, and top users."""
    db_stats = db.get_system_stats()
    top_users = db.get_top_users(limit=5)

    users_lines = []
    for idx, u in enumerate(top_users, start=1):
        uname = f"@{u['username']}" if u.get("username") else (u.get("first_name") or f"User {u['user_id']}")
        users_lines.append(f"{idx}. {uname} (<code>{u['user_id']}</code>) — {u['total_downloads']} dl")
    users_block = "\n".join(users_lines) if users_lines else "No user activity recorded yet."

    text = (
        "<b>Database & Users Analytics</b>\n\n"
        f"• <b>Total Registered Users:</b> {db_stats['total_users']}\n"
        f"• <b>Unique Media Recorded:</b> {db_stats['unique_videos']}\n"
        f"• <b>Cached Telegram File IDs:</b> {db_stats['cached_telegram_files']}\n"
        f"• <b>Total Deliveries Completed:</b> {db_stats['total_completed_downloads']}\n\n"
        "<b>Top Active Users:</b>\n"
        f"{users_block}"
    )
    return text, keyboards.make_back_to_menu_keyboard(refresh_callback="adm:db")


def build_admin_queue_panel() -> tuple[str, types.InlineKeyboardMarkup]:
    """Renders real-time concurrency metrics and in-flight tasks."""
    q_stats = queue_manager.get_stats()
    text = (
        "<b>Worker Queue & Concurrency</b>\n\n"
        f"• <b>Worker Pool Size:</b> {q_stats['max_workers']} thread(s)\n"
        f"• <b>Pending Queue Depth:</b> {q_stats['queue_depth']} task(s)\n"
        f"• <b>In-Flight Videos:</b> {q_stats['in_flight_targets']}\n"
        f"• <b>Active Requesters:</b> {q_stats['in_flight_users']}\n\n"
        "<i>Workers dynamically process tasks sequentially with in-flight deduplication.</i>"
    )
    return text, keyboards.make_back_to_menu_keyboard(refresh_callback="adm:queue")


def build_admin_history_panel(page: int = 1) -> tuple[str, types.InlineKeyboardMarkup]:
    """Renders paginated list of downloaded Douyin items."""
    videos, total_pages = db.get_video_history(page=page, per_page=5)
    total_count = db.count_video_history()

    if not videos:
        text = "<b>Download History</b>\n\n<i>No videos or albums recorded in database yet.</i>"
        return text, keyboards.make_back_to_menu_keyboard()

    lines = [f"<b>Download History ({total_count} total items — Page {page}/{total_pages}):</b>\n"]
    for v in videos:
        vid = v["video_id"]
        v_title = v.get("title") or f"Post {vid}"
        size_mb = (v.get("filesize") or 0) / (1024 * 1024)
        has_cache = "Cached" if v.get("telegram_file_id") else "No File ID"
        lines.append(f"• <b>{v_title[:32]}</b>\n  ID: <code>{vid}</code> | {size_mb:.1f} MB | {has_cache}")

    markup = keyboards.make_history_pagination_keyboard(page, total_pages, videos)
    return "\n".join(lines), markup


def build_single_video_card(video_id: str, return_page: int = 1) -> tuple[str, types.InlineKeyboardMarkup]:
    """Renders detailed inspection card for a single recorded video."""
    video = db.get_cached_video(video_id)
    if not video:
        return "<b>Video Not Found</b>", keyboards.make_back_to_menu_keyboard()

    size_mb = (video.get("filesize") or 0) / (1024 * 1024)
    file_id_str = video.get("telegram_file_id") or "None"
    text = (
        f"<b>Media Details: {video.get('title') or video_id}</b>\n\n"
        f"• <b>Post ID:</b> <code>{video_id}</code>\n"
        f"• <b>Format:</b> {video.get('format', 'MP4')}\n"
        f"• <b>Quality:</b> {video.get('quality', 'HD')}\n"
        f"• <b>Codec:</b> {video.get('codec', 'H264/AAC')}\n"
        f"• <b>Bitrate:</b> {video.get('bitrate', 0)} kbps\n"
        f"• <b>Duration:</b> {video.get('duration', 0.0):.1f}s\n"
        f"• <b>File Size:</b> {size_mb:.2f} MB\n"
        f"• <b>Telegram File ID:</b> <code>{file_id_str[:28]}...</code>\n"
        f"• <b>Downloads Count:</b> {video.get('downloads_count', 1)}\n"
        f"• <b>Recorded:</b> {video.get('created_at', 'N/A')[:19]}"
    )
    markup = keyboards.make_single_video_action_keyboard(video_id, return_page=return_page)
    return text, markup


def build_admin_clean_panel() -> tuple[str, types.InlineKeyboardMarkup]:
    """Renders temporary storage cleanup dialog."""
    f_count, f_mb = get_downloads_dir_info()
    text = (
        "<b>Purge Temporary Storage</b>\n\n"
        f"• <b>Temporary Files:</b> {f_count} files\n"
        f"• <b>Occupied Disk Space:</b> {f_mb:.2f} MB\n\n"
        "<i>Click below to permanently delete temporary video and audio files from storage. "
        "Telegram cached file IDs in SQLite will remain intact for instant sharing.</i>"
    )
    return text, keyboards.make_clean_storage_keyboard()
