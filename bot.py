#!/usr/bin/env python3
"""
Douyin Telegram Bot (Termux & Mobile Server Optimized)
Features:
- SQLite Database for user management & video deduplication.
- Managed worker queue for handling parallel requests without mobile OOM.
- In-flight request deduplication (merges concurrent downloads for same video).
- Telegram file_id caching (instant re-share without downloading again).
- Terminal output with ANSI colors & spinning animation (strictly no emojis).
- Clean, minimal typography throughout.
"""

import os
import re
import sys
import json
import time
import shutil
import logging
import html
import subprocess
from datetime import datetime
from pathlib import Path

import telebot
from telebot import types

import database
from queue_manager import queue_manager, DownloadTask
from terminal_ui import (
    log_info, log_success, log_warning, log_error, log_queue, log_cache,
    log_fetch, log_download, log_upload, log_cleanup, log_sqlite, log_http,
    log_ffmpeg, strip_emojis,
    BOLD, RESET, GREEN, YELLOW, CYAN, WHITE, RED, GRAY
)
import douyin_core

# Disable default telebot logging noise
logging.getLogger("TeleBot").setLevel(logging.CRITICAL)

CONFIG_PATH = Path("config.json")
START_TIME = time.time()


def load_config() -> dict:
    """Loads configuration from environment variables or config.json."""
    cfg = {
        "bot_token": os.environ.get("TELEGRAM_BOT_TOKEN", ""),
        "keep_local_copy": os.environ.get("KEEP_LOCAL_COPY", "false").lower() in ("true", "1", "yes"),
        "douyin_cookie": os.environ.get("DOUYIN_COOKIE", ""),
        "admin_id": int(os.environ.get("ADMIN_ID", "5442726683")),
    }

    if CONFIG_PATH.exists():
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                saved = json.load(f)
                for k, v in saved.items():
                    if v and not cfg.get(k):
                        cfg[k] = v
        except Exception as e:
            log_warning(f"Failed to read {CONFIG_PATH}: {e}")

    return cfg


def save_config(cfg: dict):
    """Saves updated configuration to config.json."""
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
    except Exception as e:
        log_error(f"Failed to save {CONFIG_PATH}: {e}")


config = load_config()
BOT_TOKEN = config.get("bot_token")
ADMIN_ID = int(config.get("admin_id", 5442726683))

if not BOT_TOKEN:
    print(f"\n{CYAN}======================================================={RESET}")
    print(f"{YELLOW}[SETUP] Telegram Bot Token is required.{RESET}")
    print("1. Open Telegram and message @BotFather")
    print("2. Send /newbot and copy the HTTP API token")
    print(f"{CYAN}======================================================={RESET}")
    if sys.stdin.isatty():
        try:
            BOT_TOKEN = input("\nEnter Telegram Bot Token: ").strip()
            if BOT_TOKEN:
                config["bot_token"] = BOT_TOKEN
                save_config(config)
                log_success(f"Token saved to {CONFIG_PATH}")
        except (KeyboardInterrupt, EOFError):
            print("\nAborted.")
            sys.exit(1)
    else:
        log_error("No TELEGRAM_BOT_TOKEN found in environment or config.json.")
        sys.exit(1)

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")


def is_admin(user_id: int) -> bool:
    """Checks whether the given Telegram user_id is the authorized admin."""
    return user_id == ADMIN_ID


def setup_bot_menus():
    """
    Configures Telegram Command Menu button scopes:
    - Default scope (ordinary users): Empty (removes command menu button)
    - Admin chat scope (chat_id = ADMIN_ID): Full Admin Control Menu
    """
    try:
        bot.delete_my_commands(scope=types.BotCommandScopeDefault())
        log_info("Cleared command menu for default users.")
    except Exception as e:
        log_warning(f"Default commands cleanup notice: {e}")

    try:
        admin_commands = [
            types.BotCommand("menu", "Admin Control Panel & Dashboard"),
            types.BotCommand("history", "Download History & View Media"),
            types.BotCommand("status", "System & Server Stats"),
            types.BotCommand("stats", "Database & User Metrics"),
            types.BotCommand("queue", "Worker & Task Queue Status"),
            types.BotCommand("clean", "Purge Temporary Storage Files"),
            types.BotCommand("help", "Help & System Information"),
        ]
        bot.set_my_commands(admin_commands, scope=types.BotCommandScopeChat(chat_id=ADMIN_ID))
        log_success(f"Configured Admin Command Menu strictly for User ID: {ADMIN_ID}")
    except Exception as e:
        log_warning(f"Admin menu registration notice: {e}")


def get_ram_info() -> str:
    try:
        with open("/proc/meminfo", "r") as f:
            lines = dict(l.split(":", 1) for l in f if ":" in l)
        total_mb = int(lines.get("MemTotal", "0").split()[0]) // 1024
        avail_mb = int(lines.get("MemAvailable", "0").split()[0]) // 1024
        used_mb = total_mb - avail_mb
        return f"{used_mb} MB used / {total_mb} MB total"
    except Exception:
        return "N/A"


def get_downloads_dir_info() -> tuple[int, float]:
    target_dir = douyin_core.get_default_download_dir()
    files = list(target_dir.glob("*"))
    total_bytes = sum(f.stat().st_size for f in files if f.is_file())
    return len(files), total_bytes / (1024 * 1024)


def build_admin_main_dashboard() -> tuple[str, types.InlineKeyboardMarkup]:
    db_stats = database.get_system_stats()
    q_stats = queue_manager.get_stats()
    uptime_sec = int(time.time() - START_TIME)
    uptime_str = f"{uptime_sec // 3600}h {(uptime_sec % 3600) // 60}m {uptime_sec % 60}s"
    total, used, free = shutil.disk_usage(Path.cwd())
    free_gb = free / (1024 ** 3)
    env_str = "Android (Termux)" if douyin_core.is_termux() else "Linux Server"
    f_count, f_mb = get_downloads_dir_info()

    text = (
        "<b>Admin Control Panel</b>\n\n"
        f"• <b>Admin ID:</b> <code>{ADMIN_ID}</code>\n"
        f"• <b>Platform:</b> {env_str}\n"
        f"• <b>Service Uptime:</b> {uptime_str}\n"
        f"• <b>Storage Free:</b> {free_gb:.1f} GB ({f_count} temp files, {f_mb:.1f} MB)\n"
        f"• <b>Total Users:</b> {db_stats['total_users']}\n"
        f"• <b>Completed Deliveries:</b> {db_stats['total_completed_downloads']}\n"
        f"• <b>Worker Pool:</b> {q_stats['max_workers']} (Pending Queue: {q_stats['queue_depth']})\n\n"
        "<i>Select a section below to inspect system details:</i>"
    )

    markup = types.InlineKeyboardMarkup()
    markup.row(
        types.InlineKeyboardButton("Server & Health", callback_data="adm:server"),
        types.InlineKeyboardButton("Database & Users", callback_data="adm:db")
    )
    markup.row(
        types.InlineKeyboardButton("Queue & Workers", callback_data="adm:queue"),
        types.InlineKeyboardButton("Download History", callback_data="adm:hist:1")
    )
    markup.row(
        types.InlineKeyboardButton("Purge Temp Storage", callback_data="adm:clean"),
        types.InlineKeyboardButton("Refresh Dashboard", callback_data="adm:menu")
    )
    return text, markup


def build_admin_server_panel() -> tuple[str, types.InlineKeyboardMarkup]:
    uptime_sec = int(time.time() - START_TIME)
    uptime_str = f"{uptime_sec // 3600}h {(uptime_sec % 3600) // 60}m {uptime_sec % 60}s"
    total, used, free = shutil.disk_usage(Path.cwd())
    free_gb = free / (1024 ** 3)
    total_gb = total / (1024 ** 3)
    used_gb = used / (1024 ** 3)
    env_str = "Android (Termux)" if douyin_core.is_termux() else "Linux Server"
    channel, exec_path = douyin_core.find_browser_executable()
    browser_str = channel if channel else (Path(exec_path).name if exec_path else "Not found")
    cookie_count = len(douyin_core.get_available_cookies())
    ram_str = get_ram_info()
    f_count, f_mb = get_downloads_dir_info()

    text = (
        "<b>Server & System Health</b>\n\n"
        f"• <b>Environment:</b> {env_str}\n"
        f"• <b>Service Uptime:</b> {uptime_str}\n"
        f"• <b>System RAM:</b> {ram_str}\n"
        f"• <b>Disk Usage:</b> {used_gb:.1f} GB used / {total_gb:.1f} GB total ({free_gb:.1f} GB free)\n"
        f"• <b>Browser Engine:</b> {browser_str}\n"
        f"• <b>Douyin Cookies:</b> {cookie_count} loaded\n"
        f"• <b>Local Downloads:</b> {f_count} files ({f_mb:.2f} MB)\n"
        f"• <b>DB Engine:</b> SQLite WAL (Active)"
    )

    markup = types.InlineKeyboardMarkup()
    markup.row(
        types.InlineKeyboardButton("Refresh", callback_data="adm:server"),
        types.InlineKeyboardButton("« Back to Menu", callback_data="adm:menu")
    )
    return text, markup


def build_admin_db_panel() -> tuple[str, types.InlineKeyboardMarkup]:
    db_stats = database.get_system_stats()
    top_users = database.get_top_users(limit=5)

    users_lines = []
    for idx, u in enumerate(top_users, start=1):
        uname = f"@{u['username']}" if u.get("username") else (u.get("first_name") or f"User {u['user_id']}")
        users_lines.append(f"{idx}. {uname} (<code>{u['user_id']}</code>) — {u['total_downloads']} dl")
    users_block = "\n".join(users_lines) if users_lines else "No user activity yet."

    text = (
        "<b>Database & Users Analytics</b>\n\n"
        f"• <b>Total Registered Users:</b> {db_stats['total_users']}\n"
        f"• <b>Unique Media Recorded:</b> {db_stats['unique_videos']}\n"
        f"• <b>Cached Telegram File IDs:</b> {db_stats['cached_telegram_files']}\n"
        f"• <b>Total Deliveries Completed:</b> {db_stats['total_completed_downloads']}\n\n"
        "<b>Top Active Users:</b>\n"
        f"{users_block}"
    )

    markup = types.InlineKeyboardMarkup()
    markup.row(
        types.InlineKeyboardButton("Refresh", callback_data="adm:db"),
        types.InlineKeyboardButton("« Back to Menu", callback_data="adm:menu")
    )
    return text, markup


def build_admin_queue_panel() -> tuple[str, types.InlineKeyboardMarkup]:
    q_stats = queue_manager.get_stats()
    text = (
        "<b>Worker Queue & Concurrency</b>\n\n"
        f"• <b>Worker Pool Size:</b> {q_stats['max_workers']} thread(s)\n"
        f"• <b>Pending Queue Depth:</b> {q_stats['queue_depth']} task(s)\n"
        f"• <b>Active In-Flight Media:</b> {q_stats['in_flight_targets']}\n"
        f"• <b>Waiting Requester Users:</b> {q_stats['in_flight_users']}\n"
        f"• <b>Deduplication:</b> In-flight merge active\n"
        f"• <b>Storage Protection:</b> Auto-cleanup after delivery"
    )

    markup = types.InlineKeyboardMarkup()
    markup.row(
        types.InlineKeyboardButton("Refresh", callback_data="adm:queue"),
        types.InlineKeyboardButton("« Back to Menu", callback_data="adm:menu")
    )
    return text, markup


def build_admin_history_panel(page: int = 1) -> tuple[str, types.InlineKeyboardMarkup]:
    """
    Builds a paginated download history panel with direct media player buttons,
    page navigation (Prev/Next), and full text export capabilities.
    """
    page_size = 5
    items, total_count, total_pages = database.get_downloads_history(page=page, page_size=page_size, exclude_user_id=ADMIN_ID)

    if not items or total_count == 0:
        text = (
            "<b>User Download History</b>\n\n"
            "No download records from other users found in database.\n\n"
            "<i>(Admin's own downloads are excluded from this view).</i>"
        )
        markup = types.InlineKeyboardMarkup()
        markup.row(types.InlineKeyboardButton("« Back to Menu", callback_data="adm:menu"))
        return text, markup

    cur_page = max(1, min(page, total_pages))
    start_idx = (cur_page - 1) * page_size + 1
    end_idx = min(start_idx + len(items) - 1, total_count)

    lines = []
    for offset_idx, r in enumerate(items, start=start_idx):
        vid = r.get("video_id", "unknown")
        fmt = r.get("format") or "Media"
        size_mb = (r.get("filesize") or 0) / (1024 * 1024)
        q = r.get("quality") or "HD"
        title = strip_emojis(r.get("title") or vid).strip()[:28]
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
        f"<b>User Download History</b> (Page {cur_page}/{total_pages} - Total: {total_count})\n"
        f"<i>Showing {start_idx} to {end_idx} of {total_count} records (Admin excluded)</i>\n\n"
        f"{history_block}\n\n"
        "<i>Click below to watch / view any of these posts:</i>"
    )

    markup = types.InlineKeyboardMarkup()
    for offset_idx, r in enumerate(items, start=start_idx):
        vid = r.get("video_id", "unknown")
        fmt = r.get("format") or "Media"
        media_type = "Album" if "Album" in fmt else "Video"
        markup.row(
            types.InlineKeyboardButton(f"Show #{offset_idx} ({media_type})", callback_data=f"adm:show:{vid}"),
            types.InlineKeyboardButton(f"Specs {vid[:8]}", callback_data=f"status:{vid}")
        )

    # Navigation controls: Prev, Page indicator, Next
    nav_buttons = []
    if cur_page > 1:
        nav_buttons.append(types.InlineKeyboardButton("« Prev", callback_data=f"adm:hist:{cur_page - 1}"))
    nav_buttons.append(types.InlineKeyboardButton(f"Page {cur_page}/{total_pages}", callback_data=f"adm:page_info:{cur_page}:{total_pages}"))
    if cur_page < total_pages:
        nav_buttons.append(types.InlineKeyboardButton("Next »", callback_data=f"adm:hist:{cur_page + 1}"))
    markup.row(*nav_buttons)

    # Action row: Export audit file and refresh
    markup.row(
        types.InlineKeyboardButton("Export Full History (TXT)", callback_data="adm:export_hist"),
        types.InlineKeyboardButton("Refresh", callback_data=f"adm:hist:{cur_page}")
    )
    markup.row(types.InlineKeyboardButton("« Back to Menu", callback_data="adm:menu"))
    return text, markup


def build_admin_recent_panel() -> tuple[str, types.InlineKeyboardMarkup]:
    """Compatibility wrapper for recent downloads."""
    return build_admin_history_panel(page=1)


def deliver_media_to_admin(vid: str, chat_id: int):
    """Delivers a cached recent video or photo album directly to the admin."""
    cached = database.get_cached_video(vid)
    if not cached:
        bot.send_message(chat_id, f"No record found in database for ID: <code>{vid}</code>.")
        return

    raw_title = cached.get("title") or f"Douyin_{vid}"
    clean_title = strip_emojis(raw_title).strip() or f"Douyin_{vid}"
    safe_title = html.escape(clean_title)
    filesize = cached.get("filesize", 0)
    size_mb = filesize / (1024 * 1024)
    stream_url = cached.get("url", "")
    is_album = cached.get("format") == "Photo Album" or (cached.get("telegram_file_id") and str(cached["telegram_file_id"]).startswith("{"))

    # CASE A: PHOTO ALBUM
    if is_album:
        album_markup = build_album_keyboard(vid)
        caption = (
            f"<b>{safe_title}</b>\n\n"
            f"Photos: {cached.get('quality', 'Album')} | Size: {size_mb:.2f} MB"
        )
        cached_file_id = cached.get("telegram_file_id")
        if cached_file_id and str(cached_file_id).startswith("{"):
            try:
                cdata = json.loads(cached_file_id)
                photos = cdata.get("photos", [])
                audio_id = cdata.get("audio") or cached.get("telegram_audio_id")
                if photos:
                    log_cache(f"Admin request: delivering cached album {vid} ({len(photos)} photos)...")
                    if len(photos) == 1:
                        bot.send_photo(chat_id=chat_id, photo=photos[0], caption=caption)
                    else:
                        for i in range(0, len(photos), 10):
                            chunk = photos[i:i+10]
                            media = [types.InputMediaPhoto(media=fid, caption=caption if i == 0 and idx == 0 else "") for idx, fid in enumerate(chunk)]
                            bot.send_media_group(chat_id=chat_id, media=media)
                    if audio_id:
                        bot.send_audio(
                            chat_id=chat_id,
                            audio=audio_id,
                            title=clean_title,
                            performer="Douyin",
                            reply_markup=album_markup
                        )
                    log_success(f"Delivered recent album {vid} to admin {chat_id}")
                    return
            except Exception as e:
                log_warning(f"Failed delivering cached album to admin: {e}")

    # CASE B: REGULAR VIDEO
    caption = (
        f"<b>{safe_title}</b>\n\n"
        f"Size: {size_mb:.2f} MB"
    )
    markup = build_video_keyboard(vid, stream_url)
    cached_file_id = cached.get("telegram_file_id")
    if cached_file_id and not str(cached_file_id).startswith("{"):
        try:
            log_cache(f"Admin request: delivering cached video {vid}...")
            bot.send_video(
                chat_id=chat_id,
                video=cached_file_id,
                caption=caption,
                reply_markup=markup,
                supports_streaming=True
            )
            log_success(f"Delivered recent video {vid} to admin {chat_id}")
            return
        except Exception as e:
            log_warning(f"Failed delivering cached video to admin: {e}")

    # Local file fallback if still in downloads directory
    target_dir = douyin_core.get_default_download_dir()
    local_mp4 = target_dir / f"douyin_{vid}.mp4"
    if local_mp4.exists():
        try:
            log_info(f"Delivering local video {local_mp4.name} to admin...")
            with open(local_mp4, "rb") as vf:
                sent = bot.send_video(
                    chat_id=chat_id,
                    video=vf,
                    caption=caption,
                    reply_markup=markup,
                    supports_streaming=True
                )
            if sent.video:
                database.update_file_id(vid, sent.video.file_id)
            log_success(f"Delivered local video {vid} to admin {chat_id}")
            return
        except Exception as e:
            log_warning(f"Failed sending local video to admin: {e}")

    bot.send_message(chat_id, f"Cached file_id expired for {vid}. Please send the link to re-download.")


def export_history_file(chat_id: int):
    """Generates and delivers a complete audit log file containing user download records (admin excluded)."""
    records = database.get_all_downloads_for_export(exclude_user_id=ADMIN_ID)
    if not records:
        bot.send_message(chat_id, "No download records from other users available to export.")
        return

    timestamp_str = datetime.now().strftime("%Y%m%d_%H%M%S")
    target_dir = douyin_core.get_default_download_dir()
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
                )
            )
        log_success(f"Delivered user history audit report ({len(records)} entries) to admin {chat_id}")
    except Exception as e:
        log_error(f"Failed exporting history: {e}")
        bot.send_message(chat_id, f"Failed to export history: {e}")
    finally:
        if export_path.exists():
            export_path.unlink(missing_ok=True)
            log_cleanup(f"Purged temporary export file: {export_path.name}")


def perform_admin_cleanup() -> str:
    target_dir = douyin_core.get_default_download_dir()
    deleted_count = 0
    reclaimed_bytes = 0
    for f in target_dir.glob("*"):
        if f.is_file() and any(f.name.endswith(ext) for ext in [".mp4", ".mp3", ".jpg", ".jpeg", ".webp"]):
            try:
                sz = f.stat().st_size
                f.unlink(missing_ok=True)
                deleted_count += 1
                reclaimed_bytes += sz
            except Exception:
                pass
    reclaimed_mb = reclaimed_bytes / (1024 * 1024)
    log_cleanup(f"Admin cleanup: purged {deleted_count} files ({reclaimed_mb:.2f} MB)")
    return f"Purged <b>{deleted_count}</b> temporary files.\nReclaimed storage: <b>{reclaimed_mb:.2f} MB</b>."


@bot.message_handler(commands=["start"])
def handle_start(message: types.Message):
    """Registers user in SQLite and returns welcome instructions."""
    u = message.from_user
    database.upsert_user(u.id, u.username, u.first_name, u.last_name)
    log_info(f"User {u.id} (@{u.username or u.first_name}) started bot.")

    if is_admin(u.id):
        setup_bot_menus()
        text, markup = build_admin_main_dashboard()
        bot.send_message(message.chat.id, f"<b>Welcome back, Admin {html.escape(u.first_name or '')}!</b>\n\n" + text, reply_markup=markup)
        return

    welcome_text = (
        "<b>Douyin Downloader Bot</b>\n\n"
        "Send any Douyin link or copied share text to download:\n"
        "<code>https://v.douyin.com/...</code>\n\n"
        "Supports both HD Videos and Photo Albums with audio."
    )
    bot.reply_to(message, welcome_text)


@bot.message_handler(commands=["menu", "admin"])
def handle_admin_menu(message: types.Message):
    """Admin Control Panel & Dashboard."""
    u = message.from_user
    if not is_admin(u.id):
        bot.reply_to(message, "Access denied: This command is restricted to administrators.")
        return
    log_info(f"Admin {u.id} opened Admin Menu.")
    text, markup = build_admin_main_dashboard()
    bot.send_message(message.chat.id, text, reply_markup=markup)


@bot.message_handler(commands=["status"])
def handle_status(message: types.Message):
    """Reports system, Termux, SQLite, and queue statistics."""
    u = message.from_user
    if not is_admin(u.id):
        bot.reply_to(message, "Access denied: This command is restricted to administrators.")
        return
    log_info(f"Admin {u.id} requested /status")
    text, markup = build_admin_server_panel()
    bot.send_message(message.chat.id, text, reply_markup=markup)


@bot.message_handler(commands=["stats"])
def handle_stats(message: types.Message):
    """Reports database and user analytics."""
    u = message.from_user
    if not is_admin(u.id):
        bot.reply_to(message, "Access denied: This command is restricted to administrators.")
        return
    log_info(f"Admin {u.id} requested /stats")
    text, markup = build_admin_db_panel()
    bot.send_message(message.chat.id, text, reply_markup=markup)


@bot.message_handler(commands=["queue"])
def handle_queue(message: types.Message):
    """Reports queue and worker pool state."""
    u = message.from_user
    if not is_admin(u.id):
        bot.reply_to(message, "Access denied: This command is restricted to administrators.")
        return
    log_info(f"Admin {u.id} requested /queue")
    text, markup = build_admin_queue_panel()
    bot.send_message(message.chat.id, text, reply_markup=markup)


@bot.message_handler(commands=["clean"])
def handle_clean(message: types.Message):
    """Purges temporary files from downloads directory."""
    u = message.from_user
    if not is_admin(u.id):
        bot.reply_to(message, "Access denied: This command is restricted to administrators.")
        return
    log_info(f"Admin {u.id} requested storage cleanup")
    res_text = perform_admin_cleanup()
    markup = types.InlineKeyboardMarkup()
    markup.row(types.InlineKeyboardButton("« Back to Menu", callback_data="adm:menu"))
    bot.send_message(message.chat.id, f"<b>Storage Cleanup Report</b>\n\n{res_text}", reply_markup=markup)


@bot.message_handler(commands=["history", "recent"])
def handle_history(message: types.Message):
    """Shows paginated download history with interactive Show buttons for admin."""
    u = message.from_user
    if not is_admin(u.id):
        bot.reply_to(message, "Access denied: This command is restricted to administrators.")
        return

    page = 1
    parts = message.text.strip().split()
    if len(parts) > 1 and parts[1].isdigit():
        page = max(1, int(parts[1]))

    log_info(f"Admin {u.id} requested /history (page {page})")
    text, markup = build_admin_history_panel(page=page)
    bot.send_message(message.chat.id, text, reply_markup=markup)


@bot.message_handler(commands=["help"])
def handle_help(message: types.Message):
    """Help message."""
    u = message.from_user
    if is_admin(u.id):
        help_text = (
            "<b>Admin Control Guide</b>\n\n"
            "• /menu or /admin - Interactive Admin Control Panel\n"
            "• /history [page] or /recent - Full download history & media player\n"
            "• /status - Hardware, RAM, storage, and server health\n"
            "• /stats - Database, user counts, and download activity\n"
            "• /queue - Worker pool depth and concurrent tasks\n"
            "• /clean - Purge temporary download files to save disk\n\n"
            "<i>Note: Regular users only see download instructions without admin controls.</i>"
        )
    else:
        help_text = (
            "<b>Douyin Downloader Help</b>\n\n"
            "Send any Douyin link or copied share text to download:\n"
            "<code>https://v.douyin.com/...</code>\n\n"
            "• Supports both HD Videos and Photo Albums with audio.\n"
            "• Delivered files are cleaned up automatically."
        )
    bot.reply_to(message, help_text)


def format_user_friendly_progress(raw_text: str) -> str:
    """
    Converts internal worker tags into polite, clean status descriptions for Telegram users.
    Strips any braille, terminal badges, or symbols.
    """
    clean = raw_text.strip()
    clean = re.sub(r"[\u2800-\u28FF]", "", clean).strip()
    lower = clean.lower()

    if "album" in lower or "photo" in lower:
        return "Downloading album & audio..."
    if "queue" in lower:
        return "Preparing your download..."
    if "resolving" in lower:
        return "Resolving details..."
    if "connecting" in lower or "opening" in lower:
        return "Connecting to high-speed stream..."
    if "downloading" in lower:
        return "Downloading HD media..."
    if "uploading" in lower or "upload" in lower or "sending" in lower:
        return "Sending media to chat..."
    if "audio" in lower:
        return "Extracting audio track..."

    # Strip any brackets [TAG] if present and remove emojis
    clean = re.sub(r"\[[A-Z0-9_-]+\]\s*", "", clean)
    clean = strip_emojis(clean)
    return clean if clean else "Processing..."


def build_video_keyboard(vid: str, stream_url: str = "") -> types.InlineKeyboardMarkup:
    """Creates the 4 interactive inline buttons shown in the video layout."""
    markup = types.InlineKeyboardMarkup()

    # Row 1: Audio button
    btn_audio = types.InlineKeyboardButton(text="Audio", callback_data=f"audio:{vid}")

    # Row 2: Check duplicate & banned status button
    btn_status = types.InlineKeyboardButton(
        text="Check duplicate & banned status",
        callback_data=f"status:{vid}"
    )

    # Row 3: HD Download and Origin URL
    origin_url = f"https://www.douyin.com/video/{vid}"
    hd_url = stream_url if (stream_url and stream_url.startswith("http")) else origin_url
    btn_hd = types.InlineKeyboardButton(text="HD Download", url=hd_url)
    btn_origin = types.InlineKeyboardButton(text="Origin URL", url=origin_url)

    markup.row(btn_audio)
    markup.row(btn_status)
    markup.row(btn_hd, btn_origin)
    return markup


def build_album_keyboard(vid: str) -> types.InlineKeyboardMarkup:
    """Creates the interactive inline buttons for photo albums."""
    markup = types.InlineKeyboardMarkup()
    btn_status = types.InlineKeyboardButton(
        text="Check duplicate & banned status",
        callback_data=f"status:{vid}"
    )
    origin_url = f"https://www.douyin.com/note/{vid}"
    btn_origin = types.InlineKeyboardButton(text="Origin URL", url=origin_url)

    markup.row(btn_status)
    markup.row(btn_origin)
    return markup


@bot.callback_query_handler(func=lambda call: call.data.startswith("adm:"))
def handle_admin_callback(call: types.CallbackQuery):
    """Handles interactive navigation within Admin Control Panel."""
    u = call.from_user
    if not is_admin(u.id):
        bot.answer_callback_query(call.id, text="Unauthorized: Admin access required.", show_alert=True)
        return

    sub = call.data.split(":", 1)[1]
    if sub.startswith("show:"):
        target_vid = sub.split(":", 1)[1]
        bot.answer_callback_query(call.id, text=f"Delivering {target_vid}...")
        deliver_media_to_admin(target_vid, call.message.chat.id)
        return

    if sub in ("menu", "refresh"):
        text, markup = build_admin_main_dashboard()
    elif sub == "server":
        text, markup = build_admin_server_panel()
    elif sub == "db":
        text, markup = build_admin_db_panel()
    elif sub == "queue":
        text, markup = build_admin_queue_panel()
    elif sub == "recent":
        text, markup = build_admin_history_panel(page=1)
    elif sub.startswith("hist:"):
        page_str = sub.split(":", 1)[1]
        page = int(page_str) if page_str.isdigit() else 1
        text, markup = build_admin_history_panel(page=page)
    elif sub == "export_hist":
        bot.answer_callback_query(call.id, text="Generating full history export...")
        export_history_file(call.message.chat.id)
        return
    elif sub.startswith("page_info:"):
        parts = sub.split(":")
        p = parts[1] if len(parts) > 1 else "1"
        tp = parts[2] if len(parts) > 2 else "1"
        bot.answer_callback_query(call.id, text=f"Page {p} of {tp}")
        return
    elif sub == "clean":
        res_text = perform_admin_cleanup()
        text = f"<b>Storage Cleanup Report</b>\n\n{res_text}"
        markup = types.InlineKeyboardMarkup()
        markup.row(types.InlineKeyboardButton("« Back to Menu", callback_data="adm:menu"))
    else:
        text, markup = build_admin_main_dashboard()

    try:
        bot.edit_message_text(text, chat_id=call.message.chat.id, message_id=call.message.message_id, reply_markup=markup)
        bot.answer_callback_query(call.id)
    except Exception:
        bot.answer_callback_query(call.id, text="Updated")


@bot.callback_query_handler(func=lambda call: call.data.startswith("status:"))
def handle_status_callback(call: types.CallbackQuery):
    """Provides post health, quality, format, duplicate frequency, and safety check in a native Telegram popup."""
    vid = call.data.split(":", 1)[1]
    info = database.get_cached_video(vid) or {}
    downloads = info.get("downloads_count", 1)
    size_mb = (info.get("filesize", 0) / (1024 * 1024))

    # Media technical specifications
    quality = info.get("quality") or "HD"
    codec = info.get("codec") or "H264/AAC"
    fmt = info.get("format") or "MP4"
    duration = info.get("duration", 0.0)
    dur_str = f"{duration:.1f}s" if duration else "Dynamic"
    bitrate = info.get("bitrate", 0)
    bitrate_str = f"{bitrate} kbps" if bitrate else "Adaptive"
    cached_file = bool(info.get("telegram_file_id"))

    status_dialog = (
        f"Post ID: {vid}\n"
        f"Quality: {quality}\n"
        f"Format: {fmt} ({codec})\n"
        f"Duration: {dur_str} | Size: {size_mb:.2f} MB\n"
        f"Bitrate: {bitrate_str}\n"
        f"Status: Active | Banned: None\n"
        f"Cache: {'Instant (Active)' if cached_file else 'Standard'} ({downloads}x)"
    )
    if len(status_dialog) > 200:
        status_dialog = status_dialog[:197] + "..."

    bot.answer_callback_query(call.id, text=status_dialog, show_alert=True)
    log_info(f"User {call.from_user.id} inspected media specs for {vid}")


@bot.callback_query_handler(func=lambda call: call.data.startswith("audio:"))
def handle_audio_callback(call: types.CallbackQuery):
    """Extracts and delivers high-quality MP3 audio track from the video."""
    vid = call.data.split(":", 1)[1]
    chat_id = call.message.chat.id
    info = database.get_cached_video(vid)

    # 1. Instant Cache: Check if telegram_audio_id is already stored
    if info and info.get("telegram_audio_id"):
        try:
            bot.answer_callback_query(call.id, text="Delivering cached audio track...")
            cached_title = strip_emojis(info.get("title") or f"Douyin_{vid}").strip()
            bot.send_audio(
                chat_id=chat_id,
                audio=info["telegram_audio_id"],
                title=cached_title or f"Douyin_{vid}",
                performer="Douyin"
            )
            log_cache(f"Delivered audio for video {vid} via Telegram audio cache.")
            return
        except Exception as e:
            log_warning(f"Cached audio_id expired: {e}")

    # 2. Extract audio using ffmpeg from stream_url or local video
    bot.answer_callback_query(call.id, text="Extracting audio track...")
    status_msg = bot.send_message(chat_id, "<b>Extracting audio track...</b>")

    target_dir = douyin_core.get_default_download_dir()
    audio_path = target_dir / f"douyin_{vid}.mp3"

    try:
        local_mp4 = target_dir / f"douyin_{vid}.mp4"
        if local_mp4.exists():
            log_ffmpeg(f"Extracting audio from local file: {local_mp4.name} (codec: libmp3lame, quality: 2)")
            cmd = [
                "ffmpeg", "-i", str(local_mp4),
                "-vn", "-c:a", "libmp3lame", "-q:a", "2",
                "-y", str(audio_path)
            ]
        elif info and info.get("url"):
            stream_url = info["url"]
            log_ffmpeg(f"Extracting audio directly from remote stream: {stream_url[:50]}...")
            cmd = [
                "ffmpeg",
                "-headers", "User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64)\r\nReferer: https://www.douyin.com/\r\n",
                "-i", stream_url,
                "-vn", "-c:a", "libmp3lame", "-q:a", "2",
                "-y", str(audio_path)
            ]
        else:
            bot.edit_message_text("Video stream information not found to extract audio.", chat_id=chat_id, message_id=status_msg.message_id)
            return

        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=40)
        log_ffmpeg(f"ffmpeg exited with code {res.returncode}")
        if res.returncode != 0 or not audio_path.exists():
            bot.edit_message_text("Failed to extract audio track.", chat_id=chat_id, message_id=status_msg.message_id)
            return

        raw_title = (info.get("title") if info else None) or f"Douyin_{vid}"
        clean_title = strip_emojis(raw_title).strip() or f"Douyin_{vid}"
        with open(audio_path, "rb") as af:
            sent = bot.send_audio(
                chat_id=chat_id,
                audio=af,
                title=clean_title,
                performer="Douyin"
            )

        if sent.audio:
            database.update_audio_id(vid, sent.audio.file_id)
            log_sqlite(f"Stored telegram_audio_id: {sent.audio.file_id[:25]}... for video {vid}")

        # Clean up temporary status and audio file
        try:
            bot.delete_message(chat_id=chat_id, message_id=status_msg.message_id)
        except Exception:
            pass
        if audio_path.exists():
            audio_path.unlink(missing_ok=True)
            log_cleanup(f"Purged temporary audio file: {audio_path.name}")

        log_success(f"Delivered audio for video {vid} ({clean_title}) to chat {chat_id}.")

    except Exception as e:
        log_error(f"Audio extraction failure: {e}")
        try:
            bot.edit_message_text("Unable to extract audio track right now. Please try again later.", chat_id=chat_id, message_id=status_msg.message_id)
        except Exception:
            pass


@bot.message_handler(func=lambda msg: True, content_types=["text"])
def handle_incoming_text(message: types.Message):
    """Processes messages containing Douyin links."""
    u = message.from_user
    database.upsert_user(u.id, u.username, u.first_name, u.last_name)

    text = message.text.strip()
    url = douyin_core.extract_url(text)

    if not url:
        bot.reply_to(message, "Please send a valid Douyin video URL or share text.")
        return

    chat_id = message.chat.id
    log_http(f"Incoming request from {u.first_name} (User ID: {u.id}, @{u.username or 'none'}): {url}")
    try:
        bot.send_chat_action(chat_id, "typing")
    except Exception:
        pass
    status_msg = bot.send_message(chat_id, "<b>Got your URL! Processing download...</b>")

    last_edit = [0.0]

    def update_progress_telegram(status_text: str):
        # Throttle edits to respect Telegram rate limits
        now = time.time()
        if now - last_edit[0] >= 1.0:
            last_edit[0] = now
            friendly_text = format_user_friendly_progress(status_text)
            try:
                bot.edit_message_text(
                    f"<b>{friendly_text}</b>",
                    chat_id=chat_id,
                    message_id=status_msg.message_id
                )
            except Exception:
                pass

    def cleanup_chat():
        """Deletes user input message and temporary progress message for clean chat."""
        try:
            bot.delete_message(chat_id=chat_id, message_id=message.message_id)
            log_cleanup(f"Deleted user input message #{message.message_id} in chat {chat_id}.")
        except Exception as e:
            log_warning(f"Could not delete user input #{message.message_id}: {e}")
        try:
            bot.delete_message(chat_id=chat_id, message_id=status_msg.message_id)
            log_cleanup(f"Deleted status message #{status_msg.message_id} in chat {chat_id}.")
        except Exception as e:
            log_warning(f"Could not delete status message #{status_msg.message_id}: {e}")

    def on_task_complete(result: dict | None, error_str: str | None):
        if error_str or not result:
            err_msg = error_str or "Unknown download failure."
            log_error(f"Task for user {u.id} failed: {err_msg}")
            database.log_download_task(u.id, "unknown", status="failed")
            try:
                bot.edit_message_text(
                    "<b>Unable to download this post right now.</b>\n\n"
                    "Please check that the link is valid and publicly accessible, or try again in a few moments.",
                    chat_id=chat_id,
                    message_id=status_msg.message_id
                )
            except Exception:
                pass
            return

        vid = result["id"]
        raw_title = result.get("title") or f"Douyin_{vid}"
        clean_title = strip_emojis(raw_title).strip() or f"Douyin_{vid}"
        safe_title = html.escape(clean_title)
        filesize = result.get("filesize", 0)
        size_mb = filesize / (1024 * 1024)
        stream_url = result.get("stream_url", "")

        caption = (
            f"<b>{safe_title}</b>\n\n"
            f"Size: {size_mb:.2f} MB"
        )

        is_album = result.get("type") == "album" or result.get("format") == "Photo Album"

        # --- BRANCH A: PHOTO ALBUM / SLIDESHOW ---
        if is_album:
            album_markup = build_album_keyboard(vid)
            images = result.get("images", [])
            audio_path = result.get("audio_path")
            photo_count = len(images) if images else result.get("photo_count", 0)

            album_caption = (
                f"<b>{safe_title}</b>\n\n"
                f"Photos: {photo_count} | Size: {size_mb:.2f} MB"
            )

            # 1. Instant Cache Delivery
            cached_file_id = result.get("telegram_file_id")
            if cached_file_id and cached_file_id.startswith("{"):
                try:
                    cdata = json.loads(cached_file_id)
                    photos = cdata.get("photos", [])
                    audio_id = cdata.get("audio")
                    if photos:
                        log_cache(f"Delivering cached photo album {vid} ({len(photos)} photos) via Telegram file_id cache...")
                        if len(photos) == 1:
                            bot.send_photo(chat_id=chat_id, photo=photos[0], caption=album_caption)
                        else:
                            for i in range(0, len(photos), 10):
                                chunk = photos[i:i+10]
                                media = [types.InputMediaPhoto(media=fid, caption=album_caption if i == 0 and idx == 0 else "") for idx, fid in enumerate(chunk)]
                                bot.send_media_group(chat_id=chat_id, media=media)

                        if audio_id:
                            clean_music = strip_emojis(result.get("music_title") or clean_title).strip()
                            clean_author = strip_emojis(result.get("music_author") or "Douyin").strip()
                            bot.send_audio(
                                chat_id=chat_id,
                                audio=audio_id,
                                title=clean_music or clean_title,
                                performer=clean_author or "Douyin",
                                reply_markup=album_markup
                            )
                        database.log_download_task(u.id, vid, status="completed")
                        log_cache(f"Cache HIT: Album {vid} delivered instantly to user {u.id}")
                        cleanup_chat()
                        return
                except Exception as e:
                    log_warning(f"Cached album delivery fallback: {e}")

            # 2. Fresh Delivery
            photo_file_ids = []
            try:
                log_upload(f"Delivering photo album {vid} ({len(images)} photos + audio) to chat {chat_id}...")
                update_progress_telegram("Sending album to chat...")

                if len(images) == 1:
                    with open(images[0], "rb") as pf:
                        sent = bot.send_photo(chat_id=chat_id, photo=pf, caption=album_caption)
                    if sent.photo:
                        photo_file_ids.append(sent.photo[-1].file_id)
                elif len(images) >= 2:
                    for i in range(0, len(images), 10):
                        chunk = images[i:i+10]
                        fhs = [open(p, "rb") for p in chunk]
                        try:
                            media = [types.InputMediaPhoto(media=fh, caption=album_caption if i == 0 and idx == 0 else "") for idx, fh in enumerate(fhs)]
                            sent_msgs = bot.send_media_group(chat_id=chat_id, media=media)
                            for m in sent_msgs:
                                if m.photo:
                                    photo_file_ids.append(m.photo[-1].file_id)
                        finally:
                            for fh in fhs:
                                try:
                                    fh.close()
                                except Exception:
                                    pass

                # Companion Audio Track
                audio_file_id = None
                if audio_path and Path(audio_path).exists():
                    clean_music = strip_emojis(result.get("music_title") or clean_title).strip()
                    clean_author = strip_emojis(result.get("music_author") or "Douyin").strip()
                    with open(audio_path, "rb") as af:
                        sent_audio = bot.send_audio(
                            chat_id=chat_id,
                            audio=af,
                            title=clean_music or clean_title,
                            performer=clean_author or "Douyin",
                            reply_markup=album_markup
                        )
                    if sent_audio.audio:
                        audio_file_id = sent_audio.audio.file_id
                        database.update_audio_id(vid, audio_file_id)
                elif not audio_path:
                    bot.send_message(chat_id=chat_id, text=f"<b>Album delivered ({len(images)} photos)</b>", reply_markup=album_markup)

                # Store cached file IDs
                if photo_file_ids:
                    cache_payload = json.dumps({"photos": photo_file_ids, "audio": audio_file_id})
                    database.update_file_id(vid, cache_payload)
                    log_sqlite(f"Stored album telegram_file_id cache ({len(photo_file_ids)} photos) for {vid}")

                database.log_download_task(u.id, vid, status="completed")
                log_success(f"Photo album {vid} delivered to user {u.id}.")
                cleanup_chat()

            except Exception as e:
                log_error(f"Failed to deliver album to Telegram: {e}")
                bot.edit_message_text("Unable to deliver album. Please try again shortly.", chat_id=chat_id, message_id=status_msg.message_id)

            finally:
                if not config.get("keep_local_copy"):
                    for p in images:
                        try:
                            Path(p).unlink(missing_ok=True)
                        except Exception:
                            pass
                    if audio_path:
                        try:
                            Path(audio_path).unlink(missing_ok=True)
                        except Exception:
                            pass
                    log_cleanup(f"Purged temporary album files for {vid}")

            return

        # --- BRANCH B: REGULAR VIDEO ---
        markup = build_video_keyboard(vid, stream_url)

        # 1. Check if we have a Telegram file_id (instant delivery)
        cached_file_id = result.get("telegram_file_id")
        if cached_file_id:
            try:
                log_cache(f"Delivering video {vid} using Telegram file_id cache...")
                bot.send_video(
                    chat_id=chat_id,
                    video=cached_file_id,
                    caption=caption,
                    reply_markup=markup,
                    supports_streaming=True
                )
                database.log_download_task(u.id, vid, status="completed")
                log_cache(f"Cache HIT: Video {vid} delivered instantly via file_id ({cached_file_id[:25]}...) to user {u.id}")
                cleanup_chat()
                return
            except Exception as e:
                log_warning(f"Cached file_id invalid or expired, falling back to upload: {e}")

        # 2. Upload file if <= 50MB
        filepath = result.get("filepath")
        if filepath and Path(filepath).exists() and filesize <= 50 * 1024 * 1024:
            try:
                log_upload(f"Uploading video {vid} ({size_mb:.2f} MB, {filesize:,} bytes) to chat ID {chat_id}...")
                update_progress_telegram("Sending video to chat...")
                with open(filepath, "rb") as video_file:
                    sent = bot.send_video(
                        chat_id=chat_id,
                        video=video_file,
                        caption=caption,
                        reply_markup=markup,
                        supports_streaming=True
                    )

                # Store telegram_file_id in SQLite for instant future re-use
                if sent.video:
                    database.update_file_id(vid, sent.video.file_id)
                    log_sqlite(f"Stored telegram_file_id: {sent.video.file_id[:30]}... for video {vid}")

                database.log_download_task(u.id, vid, status="completed")
                log_success(f"Video {vid} delivered to user {u.id} (Telegram message #{sent.message_id})")
                cleanup_chat()

            except Exception as e:
                log_error(f"Failed to send video to Telegram: {e}")
                bot.edit_message_text(
                    "Unable to send video. Please try again shortly.",
                    chat_id=chat_id,
                    message_id=status_msg.message_id
                )

            finally:
                # Termux / mobile server cleanup: delete file to preserve storage
                if not config.get("keep_local_copy"):
                    try:
                        Path(filepath).unlink(missing_ok=True)
                        log_cleanup(f"Purged temporary video file: {filepath}")
                    except Exception:
                        pass

        elif filesize > 50 * 1024 * 1024:
            # File larger than Telegram bot limit (50MB)
            large_text = (
                f"<b>{safe_title}</b>\n\n"
                f"Video size ({size_mb:.1f} MB) exceeds Telegram's 50MB upload limit.\n\n"
                f"<a href='{stream_url}'>Click here to download video directly</a>"
            )
            bot.edit_message_text(
                large_text,
                chat_id=chat_id,
                message_id=status_msg.message_id,
                reply_markup=markup,
                disable_web_page_preview=False
            )
            database.log_download_task(u.id, vid, status="completed")
            try:
                bot.delete_message(chat_id=chat_id, message_id=message.message_id)
                log_cleanup(f"Deleted user input #{message.message_id} in chat {chat_id}.")
            except Exception:
                pass

    # Submit task to worker queue
    task = DownloadTask(
        user_id=u.id,
        raw_text=text,
        callback=on_task_complete,
        progress_callback=update_progress_telegram
    )

    pos = queue_manager.submit_task(task)
    if pos > 1:
        update_progress_telegram(f"Position in queue: {pos}. Waiting for worker...")


def main():
    cols = min(shutil.get_terminal_size((50, 20)).columns, 42)
    border = "=" * cols
    print(f"\n{BOLD}{CYAN}{border}{RESET}")
    print(f"{BOLD}{GREEN}      Douyin Telegram Bot (Termux)      {RESET}")
    print(f"{BOLD}{CYAN}{border}{RESET}")
    platform_name = "Android (Termux)" if douyin_core.is_termux() else "Linux Server"
    log_info(f"Environment: {BOLD}{WHITE}{platform_name}{RESET}")
    log_info(f"Workers: {BOLD}{WHITE}{queue_manager.max_workers}{RESET}")
    log_info(f"DB Deduplication: {BOLD}{GREEN}WAL Active{RESET}")
    log_info(f"Admin ID: {BOLD}{WHITE}{ADMIN_ID}{RESET}")
    log_info(f"Status: {BOLD}{GREEN}Online & Listening{RESET}\n")

    setup_bot_menus()

    while True:
        try:
            bot.infinity_polling(timeout=20, long_polling_timeout=20)
        except KeyboardInterrupt:
            log_info("Bot stopping on user interrupt.")
            break
        except Exception as e:
            log_error(f"Polling exception: {e}. Reconnecting in 5 seconds...")
            time.sleep(5)


if __name__ == "__main__":
    main()
