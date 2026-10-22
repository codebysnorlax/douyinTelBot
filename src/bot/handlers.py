"""
Telegram Bot Handlers Module
Routes incoming messages, Douyin links, admin inline actions, and media delivery.
"""

import os
import json
import time
import html
import logging
from telebot import TeleBot, types

from src.core import parser, cookies
from src.system import env
from src.system.queue import queue_manager, DownloadTask
from src.system.ui import (
    log_info, log_success, log_warning, log_error, log_queue, log_cache,
    log_fetch, log_download, log_upload, log_cleanup, strip_emojis
)
from src.storage import db, paths
from src.bot import admin, keyboards

logger = logging.getLogger("douyin.bot.handlers")


def register_handlers(bot: TeleBot, config: dict):
    """Registers all Telegram message and callback handlers with the bot instance."""
    admin_id = int(config.get("admin_id", 0))
    keep_local_copy = config.get("keep_local_copy", False)

    def is_admin(user_id: int) -> bool:
        return user_id == admin_id

    # 1. Start and Help Commands
    @bot.message_handler(commands=["start", "help"])
    def handle_start(message: types.Message):
        user = message.from_user
        db.upsert_user(user.id, user.username, user.first_name, user.last_name)
        log_info(f"User {user.id} (@{user.username or 'anon'}) started the bot.")

        welcome_text = (
            "<b>Douyin Downloader Bot</b>\n\n"
            "Send any Douyin link or copied share text to download HD videos and photo albums watermark-free.\n\n"
            "<b>Supported Features:</b>\n"
            "• Direct HD MP4 Video Streams\n"
            "• Multi-Image Photo Albums with companion BGM audio\n"
            "• Instant cached re-sharing (<0.5s response)\n"
            "• Concurrent request merging\n\n"
            "<i>Paste any link to begin!</i>"
        )
        bot.reply_to(message, welcome_text, parse_mode="HTML")

    # 2. Status Command
    @bot.message_handler(commands=["status"])
    def handle_status(message: types.Message):
        db.upsert_user(message.from_user.id, message.from_user.username, message.from_user.first_name, message.from_user.last_name)
        if is_admin(message.from_user.id):
            text, markup = admin.build_admin_server_panel()
            bot.reply_to(message, text, reply_markup=markup, parse_mode="HTML")
        else:
            tot_ram, avail_ram = env.get_system_ram_mb()
            q_stats = queue_manager.get_stats()
            status_text = (
                "<b>System Status</b>\n\n"
                f"• <b>Status:</b> Online & Operational\n"
                f"• <b>Active Workers:</b> {q_stats['max_workers']}\n"
                f"• <b>Queue Depth:</b> {q_stats['queue_depth']}\n"
                f"• <b>System Memory:</b> {avail_ram} MB available"
            )
            bot.reply_to(message, status_text, parse_mode="HTML")

    # 3. Set Cookie Command (Admin only)
    @bot.message_handler(commands=["setcookie"])
    def handle_setcookie(message: types.Message):
        if not is_admin(message.from_user.id):
            return

        parts = message.text.split(maxsplit=1)
        if len(parts) < 2:
            bot.reply_to(
                message,
                "<b>Usage:</b> <code>/setcookie name=val; name2=val2...</code>",
                parse_mode="HTML"
            )
            return

        raw_cookie = parts[1].strip()
        saved_path = cookies.save_cookies_txt(raw_cookie)
        cookie_count = len(cookies.get_available_cookies())
        log_success(f"Admin updated cookies ({cookie_count} loaded) -> {saved_path}")
        bot.reply_to(
            message,
            f"<b>Cookies Saved!</b>\n\n• Successfully loaded <b>{cookie_count}</b> cookies.\n• Saved to: <code>{saved_path}</code>",
            parse_mode="HTML"
        )

    # 4. Admin Menu Commands
    @bot.message_handler(commands=["menu"])
    def handle_admin_menu(message: types.Message):
        if not is_admin(message.from_user.id):
            return
        text, markup = admin.build_admin_main_dashboard(admin_id)
        bot.reply_to(message, text, reply_markup=markup, parse_mode="HTML")

    @bot.message_handler(commands=["clean"])
    def handle_admin_clean(message: types.Message):
        if not is_admin(message.from_user.id):
            return
        text, markup = admin.build_admin_clean_panel()
        bot.reply_to(message, text, reply_markup=markup, parse_mode="HTML")

    @bot.message_handler(commands=["history"])
    def handle_admin_history(message: types.Message):
        if not is_admin(message.from_user.id):
            return
        text, markup = admin.build_admin_history_panel(page=1)
        bot.reply_to(message, text, reply_markup=markup, parse_mode="HTML")

    # 5. Callback Query Router for Admin Panels
    @bot.callback_query_handler(func=lambda call: call.data.startswith("adm:"))
    def handle_admin_callbacks(call: types.CallbackQuery):
        if not is_admin(call.from_user.id):
            bot.answer_callback_query(call.id, "Access restricted to authorized administrator.", show_alert=True)
            return

        data = call.data
        if data == "adm:menu":
            text, markup = admin.build_admin_main_dashboard(admin_id)
            bot.edit_message_text(text, chat_id=call.message.chat.id, message_id=call.message.message_id, reply_markup=markup, parse_mode="HTML")
            bot.answer_callback_query(call.id)
        elif data == "adm:server":
            text, markup = admin.build_admin_server_panel()
            bot.edit_message_text(text, chat_id=call.message.chat.id, message_id=call.message.message_id, reply_markup=markup, parse_mode="HTML")
            bot.answer_callback_query(call.id)
        elif data == "adm:db":
            text, markup = admin.build_admin_db_panel()
            bot.edit_message_text(text, chat_id=call.message.chat.id, message_id=call.message.message_id, reply_markup=markup, parse_mode="HTML")
            bot.answer_callback_query(call.id)
        elif data == "adm:queue":
            text, markup = admin.build_admin_queue_panel()
            bot.edit_message_text(text, chat_id=call.message.chat.id, message_id=call.message.message_id, reply_markup=markup, parse_mode="HTML")
            bot.answer_callback_query(call.id)
        elif data.startswith("adm:hist:"):
            page = int(data.split(":")[2])
            text, markup = admin.build_admin_history_panel(page=page)
            bot.edit_message_text(text, chat_id=call.message.chat.id, message_id=call.message.message_id, reply_markup=markup, parse_mode="HTML")
            bot.answer_callback_query(call.id)
        elif data.startswith("adm:vshow:"):
            _, _, vid, page = data.split(":")
            text, markup = admin.build_single_video_card(vid, return_page=int(page))
            bot.edit_message_text(text, chat_id=call.message.chat.id, message_id=call.message.message_id, reply_markup=markup, parse_mode="HTML")
            bot.answer_callback_query(call.id)
        elif data.startswith("adm:resend:"):
            vid = data.split(":")[2]
            cached = db.get_cached_video(vid)
            if cached and cached.get("telegram_file_id"):
                file_id = cached["telegram_file_id"]
                try:
                    if cached.get("format") == "Photo Album" and file_id.startswith("{"):
                        album_data = json.loads(file_id)
                        media_group = [types.InputMediaPhoto(fid) for fid in album_data.get("images", [])]
                        if media_group:
                            bot.send_media_group(call.message.chat.id, media=media_group)
                    else:
                        bot.send_video(call.message.chat.id, video=file_id, caption=cached.get("title", ""))
                    bot.answer_callback_query(call.id, "Media resent to chat!")
                except Exception as e:
                    bot.answer_callback_query(call.id, f"Resend failed: {e}", show_alert=True)
            else:
                bot.answer_callback_query(call.id, "No Telegram file_id cached for this item.", show_alert=True)
        elif data == "adm:clean":
            text, markup = admin.build_admin_clean_panel()
            bot.edit_message_text(text, chat_id=call.message.chat.id, message_id=call.message.message_id, reply_markup=markup, parse_mode="HTML")
            bot.answer_callback_query(call.id)
        elif data == "adm:do_clean":
            count, mb = admin.purge_temp_storage()
            log_cleanup(f"Admin purged {count} temp files ({mb:.2f} MB)")
            bot.answer_callback_query(call.id, f"Purged {count} files ({mb:.1f} MB)", show_alert=True)
            text, markup = admin.build_admin_main_dashboard(admin_id)
            bot.edit_message_text(text, chat_id=call.message.chat.id, message_id=call.message.message_id, reply_markup=markup, parse_mode="HTML")
        elif data == "adm:noop":
            bot.answer_callback_query(call.id)

    # 6. Douyin URL & General Message Processor
    @bot.message_handler(func=lambda msg: True)
    def handle_message(message: types.Message):
        user = message.from_user
        db.upsert_user(user.id, user.username, user.first_name, user.last_name)

        url = parser.extract_url(message.text)
        if not url:
            if message.chat.type == "private":
                bot.reply_to(
                    message,
                    "Please send a valid Douyin link (e.g. <code>https://v.douyin.com/...</code>).",
                    parse_mode="HTML"
                )
            return

        chat_id = message.chat.id
        status_msg = bot.reply_to(message, "Queued task. Connecting to Douyin...", parse_mode="HTML")

        def progress_callback(update_text: str):
            try:
                bot.edit_message_text(
                    f"{update_text}",
                    chat_id=chat_id,
                    message_id=status_msg.message_id,
                    parse_mode="HTML"
                )
            except Exception:
                pass

        def task_callback(result: dict | None, error_str: str | None):
            if error_str or not result:
                clean_err = html.escape(error_str or "Failed to download media.")
                bot.edit_message_text(
                    f"<b>Download Failed</b>\n\n{clean_err}",
                    chat_id=chat_id,
                    message_id=status_msg.message_id,
                    parse_mode="HTML"
                )
                db.record_download(user.id, "unknown", status="failed")
                return

            try:
                bot.edit_message_text(
                    "Sending media to Telegram...",
                    chat_id=chat_id,
                    message_id=status_msg.message_id,
                    parse_mode="HTML"
                )
            except Exception:
                pass

            t_send_start = time.time()
            vid = result["id"]
            clean_title = strip_emojis(result.get("title") or f"Douyin_{vid}")

            # CASE A: Cached Instant Delivery
            if result.get("cached") and result.get("telegram_file_id"):
                file_id = result["telegram_file_id"]
                log_cache(f"Delivering cached media [ID: {vid}] to user {user.id}")
                try:
                    if result.get("type") == "album" and file_id.startswith("{"):
                        album_data = json.loads(file_id)
                        media_group = [types.InputMediaPhoto(fid) for fid in album_data.get("images", [])]
                        if media_group:
                            media_group[0].caption = f"<b>{clean_title}</b>"
                            media_group[0].parse_mode = "HTML"
                            bot.send_media_group(chat_id=chat_id, media=media_group)
                        if album_data.get("audio_id"):
                            bot.send_audio(chat_id=chat_id, audio=album_data["audio_id"], caption="Companion Audio")
                    else:
                        caption = (
                            f"<b>{clean_title}</b>\n\n"
                            f"• <b>Quality:</b> {result.get('quality', 'HD')}\n"
                            f"• <b>Format:</b> {result.get('format', 'MP4')}\n"
                            "• <i>Delivered instantly from cache</i>"
                        )
                        bot.send_video(chat_id=chat_id, video=file_id, caption=caption, parse_mode="HTML")

                    bot.delete_message(chat_id=chat_id, message_id=status_msg.message_id)
                    db.record_download(user.id, vid, status="completed")
                    log_success(f"Cached delivery completed in {time.time() - t_send_start:.2f}s")
                    return
                except Exception as e:
                    log_warning(f"Cached delivery failed, retrying fresh upload: {e}")

            # CASE B: Fresh Photo Album
            if result.get("type") == "album":
                images = result.get("images", [])
                log_upload(f"Uploading {len(images)} photos to chat {chat_id}")
                try:
                    media_group = []
                    open_files = []
                    for idx, img_path in enumerate(images):
                        f = open(img_path, "rb")
                        open_files.append(f)
                        input_media = types.InputMediaPhoto(f)
                        if idx == 0:
                            input_media.caption = f"<b>{clean_title}</b>\n\n• {len(images)} Photos"
                            input_media.parse_mode = "HTML"
                        media_group.append(input_media)

                    sent_msgs = bot.send_media_group(chat_id=chat_id, media=media_group)
                    for f in open_files:
                        f.close()

                    # Cache photo IDs
                    photo_file_ids = []
                    for m in sent_msgs:
                        if m.photo:
                            photo_file_ids.append(m.photo[-1].file_id)

                    audio_id = None
                    if result.get("audio_path") and os.path.exists(result["audio_path"]):
                        with open(result["audio_path"], "rb") as af:
                            sent_audio = bot.send_audio(
                                chat_id=chat_id,
                                audio=af,
                                title=result.get("music_title", "Douyin Audio"),
                                performer=result.get("music_author", "Douyin")
                            )
                            if sent_audio.audio:
                                audio_id = sent_audio.audio.file_id

                    # Cache JSON of IDs
                    if photo_file_ids:
                        cache_payload = json.dumps({"images": photo_file_ids, "audio_id": audio_id})
                        db.update_telegram_file_id(vid, cache_payload, audio_id=audio_id)

                    bot.delete_message(chat_id=chat_id, message_id=status_msg.message_id)
                    db.record_download(user.id, vid, status="completed")
                    log_success(f"Photo album uploaded in {time.time() - t_send_start:.2f}s")

                    # Clean local copies if configured
                    if not keep_local_copy:
                        for img_p in images:
                            try:
                                os.remove(img_p)
                            except Exception:
                                pass
                        if result.get("audio_path"):
                            try:
                                os.remove(result["audio_path"])
                            except Exception:
                                pass
                    return

                except Exception as e:
                    log_error(f"Failed to send photo album: {e}")
                    bot.reply_to(message, f"Failed to upload photo album: {e}")
                    return

            # CASE C: Fresh Video
            filepath = result.get("filepath")
            if not filepath or not os.path.exists(filepath):
                bot.edit_message_text("Video download failed: file not found on disk.", chat_id=chat_id, message_id=status_msg.message_id)
                return

            log_upload(f"Uploading video file ({result['filesize']/(1024*1024):.2f} MB) to chat {chat_id}")
            caption = (
                f"<b>{clean_title}</b>\n\n"
                f"• <b>Quality:</b> {result.get('quality', 'HD')}\n"
                f"• <b>Format:</b> {result.get('format', 'MP4')} ({result.get('codec', 'H264')})\n"
                f"• <b>Duration:</b> {result.get('duration', 0.0)}s\n"
                f"• <b>Size:</b> {result['filesize']/(1024*1024):.2f} MB"
            )

            try:
                with open(filepath, "rb") as vf:
                    sent = bot.send_video(
                        chat_id=chat_id,
                        video=vf,
                        caption=caption,
                        parse_mode="HTML",
                        width=result.get("width", 0),
                        height=result.get("height", 0),
                        duration=int(result.get("duration", 0)),
                        supports_streaming=True,
                        timeout=120
                    )

                if sent.video:
                    db.update_telegram_file_id(vid, sent.video.file_id)
                    log_cache(f"Saved telegram_file_id: {sent.video.file_id[:25]}... for video: {vid}")

                bot.delete_message(chat_id=chat_id, message_id=status_msg.message_id)
                db.record_download(user.id, vid, status="completed")
                log_success(f"Video uploaded in {time.time() - t_send_start:.2f}s")

                if not keep_local_copy:
                    try:
                        os.remove(filepath)
                        log_cleanup(f"Purged local temp file: {Path(filepath).name}")
                    except Exception:
                        pass

            except Exception as e:
                log_error(f"Failed to send video: {e}")
                bot.reply_to(message, f"Failed to upload video: {e}")

        # Submit task to concurrency worker queue
        task = DownloadTask(
            user_id=user.id,
            raw_text=message.text,
            callback=task_callback,
            progress_callback=progress_callback
        )
        queue_pos = queue_manager.submit_task(task)
        if queue_pos > 1:
            try:
                bot.edit_message_text(
                    f"Position in queue: <b>{queue_pos}</b>. Processing soon...",
                    chat_id=chat_id,
                    message_id=status_msg.message_id,
                    parse_mode="HTML"
                )
            except Exception:
                pass
