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

    from src.storage import errors_db
    err_count = errors_db.count_errors()

    text = (
        "<b>Admin Control Panel</b>\n\n"
        f"• <b>Admin ID:</b> <code>{admin_id}</code>\n"
        f"• <b>Platform:</b> {env.get_platform_name()}\n"
        f"• <b>Service Uptime:</b> {uptime_str}\n"
        f"• <b>Storage Free:</b> {free_gb:.1f} GB ({f_count} temp files, {f_mb:.1f} MB)\n"
        f"• <b>Total Users:</b> {db_stats['total_users']}\n"
        f"• <b>Completed Deliveries:</b> {db_stats['total_completed_downloads']}\n"
        f"• <b>Server Errors:</b> {err_count} logged\n"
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


def build_admin_history_panel(page: int = 1, exclude_user_id: int | None = None) -> tuple[str, types.InlineKeyboardMarkup]:
    """Renders paginated list of downloaded Douyin items, excluding admin's own downloads."""
    items, total_count, total_pages = db.get_downloads_history(page=page, page_size=5, exclude_user_id=exclude_user_id)

    if not items or total_count == 0:
        text = (
            "<b>User Download History</b>\n\n"
            "<i>No download records from other users found in database.</i>\n\n"
            "<i>(Admin's own downloads are excluded from this view).</i>"
        )
        return text, keyboards.make_back_to_menu_keyboard()

    cur_page = max(1, min(page, total_pages))
    start_idx = (cur_page - 1) * 5 + 1
    end_idx = min(start_idx + len(items) - 1, total_count)

    lines = []
    for offset_idx, r in enumerate(items, start=start_idx):
        vid = r.get("video_id", "unknown")
        fmt = r.get("format") or "Media"
        size_mb = (r.get("filesize") or 0) / (1024 * 1024)
        q = r.get("quality") or "HD"
        title = (r.get("title") or vid)[:28]
        uid = r.get("user_id", "")
        created = (r.get("created_at") or "")[:19].replace("T", " ")
        lines.append(
            f"<b>{offset_idx}.</b> <code>{vid}</code> ({fmt})\n"
            f"   {title}...\n"
            f"   Size: {size_mb:.2f} MB | {q} | User: <code>{uid}</code>\n"
            f"   Date: {created}"
        )

    history_block = "\n\n".join(lines)
    text = (
        f"<b>User Download History</b> (Page {cur_page}/{total_pages} — Total: {total_count})\n"
        f"<i>Showing {start_idx} to {end_idx} of {total_count} records (Admin excluded)</i>\n\n"
        f"{history_block}\n\n"
        "<i>Click below to watch / view any of these posts:</i>"
    )

    markup = keyboards.make_history_pagination_keyboard(cur_page, total_pages, items, start_idx=start_idx)
    return text, markup


def deliver_media_to_admin(bot, vid: str, chat_id: int):
    """Delivers a cached recent video or photo album directly to the admin."""
    import html
    import json
    from src.system.ui import strip_emojis
    cached = db.get_cached_video(vid)
    if not cached:
        bot.send_message(chat_id, f"No record found in database for ID: <code>{vid}</code>.", parse_mode="HTML")
        return

    raw_title = cached.get("title") or f"Douyin_{vid}"
    clean_title = strip_emojis(raw_title).strip() or f"Douyin_{vid}"
    safe_title = html.escape(clean_title)
    filesize = cached.get("filesize", 0)
    size_mb = filesize / (1024 * 1024)
    stream_url = cached.get("url", "")
    is_album = cached.get("format") == "Photo Album" or (cached.get("telegram_file_id") and str(cached["telegram_file_id"]).startswith("{"))

    if is_album:
        album_markup = keyboards.make_album_keyboard(vid)
        caption = (
            f"<b>{safe_title}</b>\n\n"
            f"• <b>Quality:</b> {cached.get('quality', 'Album')}\n"
            f"• <b>Size:</b> {size_mb:.2f} MB"
        )
        cached_file_id = cached.get("telegram_file_id")
        if cached_file_id and str(cached_file_id).startswith("{"):
            try:
                cdata = json.loads(cached_file_id)
                audio_id = cdata.get("audio_id") or cdata.get("audio") or cached.get("telegram_audio_id")
                if "videos" in cdata:
                    v_fids = cdata.get("videos", [])
                    for idx, vfid in enumerate(v_fids):
                        v_cap = f"<b>{safe_title}</b> (Part {idx+1}/{len(v_fids)})" if idx == 0 else ""
                        bot.send_video(chat_id=chat_id, video=vfid, caption=v_cap, parse_mode="HTML")
                    active_markup = keyboards.make_multi_video_keyboard(vid)
                else:
                    active_markup = album_markup
                    photos = cdata.get("images") or cdata.get("photos", [])
                    if photos:
                        chunk_size = 10
                        chunks = [photos[i:i + chunk_size] for i in range(0, len(photos), chunk_size)]
                        for chunk_idx, chunk in enumerate(chunks):
                            if len(chunk) == 1:
                                c_cap = caption if chunk_idx == 0 else ""
                                bot.send_photo(chat_id=chat_id, photo=chunk[0], caption=c_cap, parse_mode="HTML")
                            else:
                                media_group = [types.InputMediaPhoto(media=fid) for fid in chunk]
                                if chunk_idx == 0:
                                    media_group[0].caption = caption
                                    media_group[0].parse_mode = "HTML"
                                bot.send_media_group(chat_id=chat_id, media=media_group)
                if audio_id:
                    bot.send_audio(chat_id=chat_id, audio=audio_id, title=safe_title, performer="Douyin", reply_markup=active_markup)
                else:
                    bot.send_message(chat_id=chat_id, text=caption, parse_mode="HTML", reply_markup=active_markup)
            except Exception as e:
                bot.send_message(chat_id, f"Failed to deliver album: {e}")
        return

    # Regular Video
    markup = keyboards.make_video_keyboard(vid, stream_url)
    caption = (
        f"<b>{safe_title}</b>\n\n"
        f"• <b>Quality:</b> {cached.get('quality', 'HD')}\n"
        f"• <b>Format:</b> {cached.get('format', 'MP4')} ({cached.get('codec', 'H264')})\n"
        f"• <b>Duration:</b> {cached.get('duration', 0.0)}s\n"
        f"• <b>Size:</b> {size_mb:.2f} MB"
    )
    if cached.get("telegram_file_id"):
        bot.send_video(chat_id=chat_id, video=cached["telegram_file_id"], caption=caption, parse_mode="HTML", reply_markup=markup)
    else:
        bot.send_message(chat_id=chat_id, text=caption, parse_mode="HTML", reply_markup=markup)


def export_history_file(bot, chat_id: int, exclude_user_id: int | None = None):
    """Generates and delivers a complete audit log file containing user download records (admin excluded)."""
    from datetime import datetime
    from src.system.ui import strip_emojis, log_success, log_error
    records = db.get_all_downloads_for_export(exclude_user_id=exclude_user_id)
    if not records:
        bot.send_message(chat_id, "No download records from other users available to export.")
        return

    timestamp_str = datetime.now().strftime("%Y%m%d_%H%M%S")
    target_dir = paths.get_downloads_dir()
    export_path = target_dir / f"douyin_history_{timestamp_str}.txt"

    try:
        with open(export_path, "w", encoding="utf-8") as f:
            f.write("=" * 64 + "\n")
            f.write("      DOUYIN USER DOWNLOAD HISTORY AUDIT (ADMIN EXCLUDED)       \n")
            f.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"Total User Download Transactions: {len(records)}\n")
            f.write("=" * 64 + "\n\n")

            for idx, r in enumerate(records, start=1):
                vid = r.get("video_id", "N/A")
                uid = r.get("user_id", "N/A")
                username = f"@{r['username']}" if r.get("username") else "N/A"
                fname = r.get("first_name") or ""
                fmt = r.get("format") or "Video"
                quality = r.get("quality") or "HD"
                size_mb = (r.get("filesize") or 0) / (1024 * 1024)
                dl_count = r.get("downloads_count", 1)
                date = (r.get("created_at") or "").replace("T", " ")
                title = strip_emojis(r.get("title") or "N/A").strip()

                f.write(f"[{idx}] Post ID: {vid} | Format: {fmt} | Quality: {quality}\n")
                f.write(f"    Title: {title}\n")
                f.write(f"    Size: {size_mb:.2f} MB | Duplicate Requests: {dl_count}\n")
                f.write(f"    Requester: {fname} (ID: {uid}, {username})\n")
                f.write(f"    Timestamp: {date}\n")
                f.write("-" * 64 + "\n")

        with open(export_path, "rb") as doc:
            bot.send_document(
                chat_id=chat_id,
                document=doc,
                caption=(
                    f"<b>User Download History Report</b> (Admin Excluded)\n\n"
                    f"• <b>Total Records:</b> {len(records)}\n"
                    f"• <b>Generated:</b> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
                ),
                parse_mode="HTML"
            )
        log_success(f"Delivered user history audit report ({len(records)} entries) to admin {chat_id}")
    except Exception as e:
        log_error(f"Failed exporting history: {e}")
        bot.send_message(chat_id, f"Failed to export history: {e}")
    finally:
        if export_path.exists():
            try:
                export_path.unlink(missing_ok=True)
            except Exception:
                pass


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


def build_admin_errors_panel(page: int = 1) -> tuple[str, types.InlineKeyboardMarkup]:
    """Renders paginated list of recorded server errors from errors.db."""
    from src.storage import errors_db
    items, total_count, total_pages = errors_db.get_errors(page=page, page_size=5)

    if not items or total_count == 0:
        text = (
            "<b>Server Error Logs</b>\n\n"
            "<i>No errors recorded in database. System is completely healthy!</i>"
        )
        return text, keyboards.make_back_to_menu_keyboard()

    cur_page = max(1, min(page, total_pages))
    start_idx = (cur_page - 1) * 5 + 1
    end_idx = min(start_idx + len(items) - 1, total_count)

    lines = []
    for offset_idx, err in enumerate(items, start=start_idx):
        err_id = err["id"]
        err_type = err.get("error_type", "Error")
        mod = err.get("module") or "sys"
        msg = (err.get("message") or "")[:50].replace("<", "&lt;").replace(">", "&gt;")
        uid = err.get("user_id") or "N/A"
        date_str = (err.get("created_at") or "")[:19].replace("T", " ")
        lines.append(
            f"<b>{offset_idx}. [{err_type}]</b> in <code>{mod}</code> (ID #{err_id})\n"
            f"   <i>{msg}...</i>\n"
            f"   User: <code>{uid}</code> | Date: {date_str}"
        )

    errors_block = "\n\n".join(lines)
    text = (
        f"<b>Server Error Logs</b> (Page {cur_page}/{total_pages} — Total: {total_count})\n"
        f"<i>Showing {start_idx} to {end_idx} of {total_count} error events</i>\n\n"
        f"{errors_block}\n\n"
        "<i>Click below to inspect tracebacks or purge logs:</i>"
    )

    markup = keyboards.make_errors_pagination_keyboard(cur_page, total_pages, items, start_idx=start_idx)
    return text, markup


def build_single_error_card(error_id: int, return_page: int = 1) -> tuple[str, types.InlineKeyboardMarkup]:
    """Renders detailed traceback and inspection view for a single error."""
    import html
    from src.storage import errors_db
    err = errors_db.get_error_by_id(error_id)
    if not err:
        return "<b>Error Record Not Found</b>", keyboards.make_single_error_keyboard(return_page=return_page)

    tb = (err.get("traceback") or "No stack traceback recorded.").strip()
    if len(tb) > 2500:
        tb = tb[-2500:]

    safe_tb = html.escape(tb)
    safe_msg = html.escape(err.get("message", "N/A"))

    text = (
        f"<b>Error Detail: #{err['id']} [{err.get('error_type', 'Error')}]</b>\n\n"
        f"• <b>Module:</b> <code>{err.get('module', 'N/A')}</code>\n"
        f"• <b>Timestamp:</b> {err.get('created_at', 'N/A')[:19].replace('T', ' ')}\n"
        f"• <b>User ID:</b> <code>{err.get('user_id') or 'N/A'}</code>\n"
        f"• <b>Post ID:</b> <code>{err.get('video_id') or 'N/A'}</code>\n"
        f"• <b>Message:</b> {safe_msg}\n\n"
        f"<b>Traceback:</b>\n<pre>{safe_tb}</pre>"
    )
    markup = keyboards.make_single_error_keyboard(return_page=return_page)
    return text, markup


def purge_all_errors() -> int:
    """Purges all recorded server errors from errors.db."""
    from src.storage import errors_db
    return errors_db.clear_all_errors()
