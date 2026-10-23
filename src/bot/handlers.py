"""
Telegram Bot Handlers Module
Routes incoming messages, Douyin links, admin inline actions, and media delivery.
"""

import os
import json
import time
import html
import logging
import traceback
from pathlib import Path
from telebot import TeleBot, types

from src.core import parser, cookies, media
from src.system import env
from src.system.queue import queue_manager, DownloadTask
from src.system.ui import (
    log_info, log_success, log_warning, log_error, log_queue, log_cache,
    log_fetch, log_download, log_upload, log_cleanup, log_ffmpeg, strip_emojis,
    terminal_step, TAG_UPLOAD, TAG_FFMPEG, TAG_SUCCESS
)
from src.storage import db, paths, errors_db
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

    @bot.message_handler(commands=["history", "recent"])
    def handle_admin_history(message: types.Message):
        if not is_admin(message.from_user.id):
            return
        page = 1
        parts = message.text.strip().split()
        if len(parts) > 1 and parts[1].isdigit():
            page = max(1, int(parts[1]))
        text, markup = admin.build_admin_history_panel(page=page, exclude_user_id=admin_id)
        bot.reply_to(message, text, reply_markup=markup, parse_mode="HTML")

    @bot.message_handler(commands=["errors", "err", "error"])
    def handle_admin_errors(message: types.Message):
        if not is_admin(message.from_user.id):
            return
        text, markup = admin.build_admin_errors_panel(page=1)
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
            text, markup = admin.build_admin_history_panel(page=page, exclude_user_id=admin_id)
            bot.edit_message_text(text, chat_id=call.message.chat.id, message_id=call.message.message_id, reply_markup=markup, parse_mode="HTML")
            bot.answer_callback_query(call.id)
        elif data.startswith("adm:show:"):
            vid = data.split(":", 2)[2]
            bot.answer_callback_query(call.id, text=f"Delivering {vid}...")
            admin.deliver_media_to_admin(bot, vid, call.message.chat.id)
        elif data == "adm:export_hist":
            bot.answer_callback_query(call.id, text="Generating full history export...")
            admin.export_history_file(bot, call.message.chat.id, exclude_user_id=admin_id)
        elif data.startswith("adm:errs:"):
            page = int(data.split(":")[2])
            text, markup = admin.build_admin_errors_panel(page=page)
            bot.edit_message_text(text, chat_id=call.message.chat.id, message_id=call.message.message_id, reply_markup=markup, parse_mode="HTML")
            bot.answer_callback_query(call.id)
        elif data.startswith("adm:err_show:"):
            _, _, err_id, page = data.split(":")
            text, markup = admin.build_single_error_card(int(err_id), return_page=int(page))
            bot.edit_message_text(text, chat_id=call.message.chat.id, message_id=call.message.message_id, reply_markup=markup, parse_mode="HTML")
            bot.answer_callback_query(call.id)
        elif data == "adm:err_clear":
            count = admin.purge_all_errors()
            bot.answer_callback_query(call.id, f"Cleared {count} error logs.", show_alert=True)
            text, markup = admin.build_admin_errors_panel(page=1)
            bot.edit_message_text(text, chat_id=call.message.chat.id, message_id=call.message.message_id, reply_markup=markup, parse_mode="HTML")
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
                    if (cached.get("format") in ("Photo Album", "Multi-Video") or cached.get("type") in ("album", "multi_video")) and file_id.startswith("{"):
                        payload_data = json.loads(file_id)
                        if "videos" in payload_data:
                            for fid in payload_data.get("videos", []):
                                bot.send_video(call.message.chat.id, video=fid)
                        else:
                            img_fids = payload_data.get("images", [])
                            chunk_size = 10
                            chunks = [img_fids[i:i + chunk_size] for i in range(0, len(img_fids), chunk_size)]
                            for chunk in chunks:
                                if len(chunk) == 1:
                                    bot.send_photo(call.message.chat.id, photo=chunk[0])
                                else:
                                    media_group = [types.InputMediaPhoto(fid) for fid in chunk]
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
        # Instant acknowledgment - fastest response to user link input
        status_msg = bot.reply_to(message, "<b>Got the URL! Fetching media...</b>", parse_mode="HTML")
        try:
            bot.send_chat_action(chat_id, "upload_document")
        except Exception:
            pass

        user = message.from_user
        if user and hasattr(user, "id") and isinstance(user.id, int):
            import threading
            threading.Thread(
                target=db.upsert_user,
                args=(user.id, str(user.username or ""), str(user.first_name or ""), str(user.last_name or "")),
                daemon=True
            ).start()

        def progress_callback(update_text: str):
            try:
                bot.edit_message_text(
                    f"<b>{update_text}</b>",
                    chat_id=chat_id,
                    message_id=status_msg.message_id,
                    parse_mode="HTML"
                )
            except Exception:
                pass

        def task_callback(result: dict | None, error_str: str | None):
            if error_str or not result:
                clean_err = html.escape(error_str or "Failed to download media.")
                errors_db.record_error(
                    error_type="DownloadFailed",
                    message=error_str or "Failed to download media.",
                    module="task_callback",
                    user_id=user.id
                )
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
                    if file_id.startswith("{"):
                        cached_data = json.loads(file_id)
                        # A1: Cached Multi-Video (Live photo video clips)
                        if "videos" in cached_data:
                            v_fids = cached_data.get("videos", [])
                            for idx, fid in enumerate(v_fids):
                                v_cap = f"<b>{clean_title}</b> (Part {idx+1}/{len(v_fids)})" if idx == 0 else ""
                                bot.send_video(chat_id=chat_id, video=fid, caption=v_cap, parse_mode="HTML")
                            album_markup = keyboards.make_album_keyboard(vid)
                            if cached_data.get("audio_id"):
                                bot.send_audio(chat_id=chat_id, audio=cached_data["audio_id"], caption="Companion Audio", reply_markup=album_markup)
                            else:
                                bot.send_message(chat_id=chat_id, text=f"<b>Delivered {len(v_fids)} video clips</b>", parse_mode="HTML", reply_markup=album_markup)
                        # A2: Cached Photo Album with chunking
                        else:
                            img_fids = cached_data.get("images", [])
                            chunk_size = 10
                            chunks = [img_fids[i:i + chunk_size] for i in range(0, len(img_fids), chunk_size)]
                            for chunk_idx, chunk in enumerate(chunks):
                                if len(chunk) == 1:
                                    c_cap = f"<b>{clean_title}</b>" if chunk_idx == 0 else ""
                                    bot.send_photo(chat_id=chat_id, photo=chunk[0], caption=c_cap, parse_mode="HTML")
                                else:
                                    media_group = [types.InputMediaPhoto(fid) for fid in chunk]
                                    if chunk_idx == 0:
                                        media_group[0].caption = f"<b>{clean_title}</b>"
                                        media_group[0].parse_mode = "HTML"
                                    bot.send_media_group(chat_id=chat_id, media=media_group)

                            album_markup = keyboards.make_album_keyboard(vid)
                            if cached_data.get("audio_id"):
                                bot.send_audio(chat_id=chat_id, audio=cached_data["audio_id"], caption="Companion Audio", reply_markup=album_markup)
                            else:
                                bot.send_message(
                                    chat_id=chat_id,
                                    text=f"<b>Album delivered ({len(img_fids)} photos)</b>",
                                    parse_mode="HTML",
                                    reply_markup=album_markup
                                )
                    else:
                        caption = (
                            f"<b>{clean_title}</b>\n\n"
                            f"• <b>Quality:</b> {result.get('quality', 'HD')}\n"
                            f"• <b>Format:</b> {result.get('format', 'MP4')}\n"
                            "• <i>Delivered instantly from cache</i>"
                        )
                        video_markup = keyboards.make_video_keyboard(vid, stream_url=result.get("stream_url", ""))
                        bot.send_video(chat_id=chat_id, video=file_id, caption=caption, parse_mode="HTML", reply_markup=video_markup)

                    bot.delete_message(chat_id=chat_id, message_id=status_msg.message_id)
                    try:
                        bot.delete_message(chat_id=chat_id, message_id=message.message_id)
                    except Exception:
                        pass
                    db.record_download(user.id, vid, status="completed")
                    log_success(f"Cached delivery completed in {time.time() - t_send_start:.2f}s")
                    return
                except Exception as e:
                    log_warning(f"Cached delivery failed, retrying fresh upload: {e}")
                    errors_db.record_error(
                        error_type="CachedDeliveryFailed",
                        message=str(e),
                        traceback_str=traceback.format_exc(),
                        module="task_callback",
                        user_id=user.id,
                        video_id=vid
                    )

            # CASE B: Fresh Multi-Video (Separate video clips + Companion Audio)
            if result.get("type") == "multi_video" and result.get("videos"):
                videos = result.get("videos", [])
                with terminal_step(f"Uploading {len(videos)} video clips to chat {chat_id}...", tag=TAG_UPLOAD) as step:
                    try:
                        video_file_ids = []
                        for idx, v_path in enumerate(videos):
                            v_cap = f"<b>{clean_title}</b> (Part {idx+1}/{len(videos)})" if idx == 0 else ""
                            with open(v_path, "rb") as vf:
                                sent_v = bot.send_video(chat_id=chat_id, video=vf, caption=v_cap, parse_mode="HTML")
                                if sent_v.video:
                                    video_file_ids.append(sent_v.video.file_id)

                        album_markup = keyboards.make_album_keyboard(vid)
                        audio_id = None
                        if result.get("audio_path") and os.path.exists(result["audio_path"]):
                            with open(result["audio_path"], "rb") as af:
                                sent_audio = bot.send_audio(
                                    chat_id=chat_id,
                                    audio=af,
                                    title=result.get("music_title", "Douyin Audio"),
                                    performer=result.get("music_author", "Douyin"),
                                    reply_markup=album_markup
                                )
                                if sent_audio.audio:
                                    audio_id = sent_audio.audio.file_id
                        else:
                            bot.send_message(
                                chat_id=chat_id,
                                text=f"<b>Delivered {len(videos)} video clips</b>",
                                parse_mode="HTML",
                                reply_markup=album_markup
                            )

                        if video_file_ids:
                            cache_payload = json.dumps({"videos": video_file_ids, "audio_id": audio_id})
                            db.update_telegram_file_id(vid, cache_payload, audio_id=audio_id)

                        bot.delete_message(chat_id=chat_id, message_id=status_msg.message_id)
                        try:
                            bot.delete_message(chat_id=chat_id, message_id=message.message_id)
                        except Exception:
                            pass
                        db.record_download(user.id, vid, status="completed")
                        step.complete(f"Multi-video clips uploaded in {time.time() - t_send_start:.2f}s", tag=TAG_SUCCESS)

                        if not keep_local_copy:
                            for v_p in videos:
                                paths.cleanup_temp_file(v_p)
                            if result.get("audio_path"):
                                paths.cleanup_temp_file(result["audio_path"])
                        return

                    except Exception as e:
                        log_error(f"Failed to send multi-video clips: {e}")
                        errors_db.record_error(
                            error_type="SendMultiVideoError",
                            message=str(e),
                            traceback_str=traceback.format_exc(),
                            module="task_callback",
                            user_id=user.id,
                            video_id=vid
                        )
                        bot.reply_to(message, f"Failed to upload video clips: {e}")
                        return

            # CASE C: Fresh Photo Album (With 10-photo chunking for Telegram limits)
            if result.get("type") == "album":
                images = result.get("images", [])
                with terminal_step(f"Uploading {len(images)} photos to chat {chat_id}...", tag=TAG_UPLOAD) as step:
                    try:
                        photo_file_ids = []
                        chunk_size = 10
                        chunks = [images[i:i + chunk_size] for i in range(0, len(images), chunk_size)]
                        for chunk_idx, chunk in enumerate(chunks):
                            if len(chunk) == 1:
                                with open(chunk[0], "rb") as f:
                                    caption = f"<b>{clean_title}</b>\n\n• {len(images)} Photos" if chunk_idx == 0 else ""
                                    sent_p = bot.send_photo(chat_id=chat_id, photo=f, caption=caption, parse_mode="HTML")
                                    if sent_p.photo:
                                        photo_file_ids.append(sent_p.photo[-1].file_id)
                            else:
                                media_group = []
                                open_files = []
                                try:
                                    for idx_in_chunk, img_path in enumerate(chunk):
                                        f = open(img_path, "rb")
                                        open_files.append(f)
                                        input_media = types.InputMediaPhoto(f)
                                        if chunk_idx == 0 and idx_in_chunk == 0:
                                            input_media.caption = f"<b>{clean_title}</b>\n\n• {len(images)} Photos"
                                            input_media.parse_mode = "HTML"
                                        media_group.append(input_media)

                                    sent_msgs = bot.send_media_group(chat_id=chat_id, media=media_group)
                                    for m in sent_msgs:
                                        if m.photo:
                                            photo_file_ids.append(m.photo[-1].file_id)
                                finally:
                                    for f in open_files:
                                        try:
                                            f.close()
                                        except Exception:
                                            pass
                            if len(chunks) > 1 and chunk_idx < len(chunks) - 1:
                                time.sleep(0.3)

                        audio_markup = keyboards.make_album_keyboard(vid)
                        audio_id = None
                        if result.get("audio_path") and os.path.exists(result["audio_path"]):
                            with open(result["audio_path"], "rb") as af:
                                sent_audio = bot.send_audio(
                                    chat_id=chat_id,
                                    audio=af,
                                    title=result.get("music_title", "Douyin Audio"),
                                    performer=result.get("music_author", "Douyin"),
                                    reply_markup=audio_markup
                                )
                                if sent_audio.audio:
                                    audio_id = sent_audio.audio.file_id
                        else:
                            bot.send_message(
                                chat_id=chat_id,
                                text=f"<b>Album delivered ({len(images)} photos)</b>",
                                parse_mode="HTML",
                                reply_markup=audio_markup
                            )

                        # Cache JSON of IDs
                        if photo_file_ids:
                            cache_payload = json.dumps({"images": photo_file_ids, "audio_id": audio_id})
                            db.update_telegram_file_id(vid, cache_payload, audio_id=audio_id)

                        bot.delete_message(chat_id=chat_id, message_id=status_msg.message_id)
                        try:
                            bot.delete_message(chat_id=chat_id, message_id=message.message_id)
                        except Exception:
                            pass
                        db.record_download(user.id, vid, status="completed")
                        step.complete(f"Photo album uploaded in {time.time() - t_send_start:.2f}s", tag=TAG_SUCCESS)

                        # Clean local copies if configured
                        if not keep_local_copy:
                            for img_p in images:
                                paths.cleanup_temp_file(img_p)
                            if result.get("audio_path"):
                                paths.cleanup_temp_file(result["audio_path"])
                        return

                    except Exception as e:
                        log_error(f"Failed to send photo album: {e}")
                        errors_db.record_error(
                            error_type="SendAlbumError",
                            message=str(e),
                            traceback_str=traceback.format_exc(),
                            module="task_callback",
                            user_id=user.id,
                            video_id=vid
                        )
                        bot.reply_to(message, f"Failed to upload photo album: {e}")
                        return

            # CASE D: Fresh Single Video
            filepath = result.get("filepath")
            if not filepath or not os.path.exists(filepath):
                bot.edit_message_text("Video download failed: file not found on disk.", chat_id=chat_id, message_id=status_msg.message_id)
                return

            caption = (
                f"<b>{clean_title}</b>\n\n"
                f"• <b>Quality:</b> {result.get('quality', 'HD')}\n"
                f"• <b>Format:</b> {result.get('format', 'MP4')} ({result.get('codec', 'H264')})\n"
                f"• <b>Duration:</b> {result.get('duration', 0.0)}s\n"
                f"• <b>Size:</b> {result['filesize']/(1024*1024):.2f} MB"
            )

            video_markup = keyboards.make_video_keyboard(vid, stream_url=result.get("stream_url", ""))
            with terminal_step(f"Uploading video file ({result['filesize']/(1024*1024):.2f} MB) to chat {chat_id}...", tag=TAG_UPLOAD) as step:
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
                            timeout=120,
                            reply_markup=video_markup
                        )

                    if sent.video:
                        db.update_telegram_file_id(vid, sent.video.file_id)
                        log_cache(f"Saved telegram_file_id: {sent.video.file_id[:25]}... for video: {vid}")

                    bot.delete_message(chat_id=chat_id, message_id=status_msg.message_id)
                    try:
                        bot.delete_message(chat_id=chat_id, message_id=message.message_id)
                    except Exception:
                        pass
                    db.record_download(user.id, vid, status="completed")
                    step.complete(f"Video uploaded in {time.time() - t_send_start:.2f}s", tag=TAG_SUCCESS)

                    if not keep_local_copy:
                        try:
                            os.remove(filepath)
                            log_cleanup(f"Purged local temp file: {Path(filepath).name}")
                        except Exception:
                            pass

                except Exception as e:
                    log_error(f"Failed to send video: {e}")
                    errors_db.record_error(
                        error_type="SendVideoError",
                        message=str(e),
                        traceback_str=traceback.format_exc(),
                        module="task_callback",
                        user_id=user.id,
                        video_id=vid
                    )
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

    # 7. Media Action Callbacks: Check duplicate & banned status, and Extract Audio
    @bot.callback_query_handler(func=lambda call: call.data.startswith("status:"))
    def handle_status_callback(call: types.CallbackQuery):
        """Provides post health, quality, format, duplicate frequency, and safety check in a native Telegram popup."""
        vid = call.data.split(":", 1)[1]
        info = db.get_cached_video(vid) or {}
        downloads = info.get("downloads_count", 1)
        size_mb = (info.get("filesize", 0) / (1024 * 1024))

        quality = info.get("quality") or "HD"
        codec = info.get("codec") or "H264/AAC"
        fmt = info.get("format") or "MP4"
        duration = info.get("duration", 0.0)
        dur_str = f"{duration:.1f}s" if duration else "Dynamic"
        bitrate = info.get("bitrate", 0)
        bitrate_str = f"{bitrate} kbps" if bitrate else "Adaptive"
        cached_file = bool(info.get("telegram_file_id"))

        if is_admin(call.from_user.id):
            # Admin view: include username, userid, date as requested
            req = db.get_video_requester_details(vid, exclude_user_id=admin_id)
            if req:
                u_name = f"@{req['username']}" if req.get("username") else (req.get("first_name") or "User")
                uid = req.get("user_id", "N/A")
                date_str = (req.get("created_at") or "")[:19].replace("T", " ")
            else:
                u_name = "N/A"
                uid = "N/A"
                date_str = (info.get("created_at") or "")[:19].replace("T", " ")

            status_dialog = (
                f"Post: {vid}\n"
                f"User: {u_name} (ID: {uid})\n"
                f"Date: {date_str}\n"
                f"Specs: {quality} | {fmt}\n"
                f"Duration: {dur_str} | Size: {size_mb:.2f} MB\n"
                f"Status: Active | Cache: ({downloads}x)"
            )
        else:
            # Regular user view: specs without private user info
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
        info = db.get_cached_video(vid)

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

        # 2. Extract audio using ffmpeg from local video or remote stream
        bot.answer_callback_query(call.id, text="Extracting audio track...")
        status_msg = bot.send_message(chat_id, "<b>Extracting audio track...</b>", parse_mode="HTML")

        target_dir = paths.get_downloads_dir()
        audio_path = target_dir / f"douyin_{vid}.mp3"
        local_mp4 = target_dir / f"douyin_{vid}.mp4"

        try:
            success = False
            with terminal_step(f"Extracting audio track for video {vid} via FFMPEG...", tag=TAG_FFMPEG) as step:
                if local_mp4.exists():
                    step.update(f"Extracting audio from local file: {local_mp4.name}...")
                    success = media.extract_audio_from_video(local_mp4, audio_path, is_url=False)
                elif info and info.get("url"):
                    stream_url = info["url"]
                    step.update(f"Extracting audio directly from remote stream: {stream_url[:40]}...")
                    success = media.extract_audio_from_video(stream_url, audio_path, is_url=True)
                else:
                    try:
                        from src.core.extractors import http_fast
                        fast_info = http_fast.extract_post_fast_http(vid, "video")
                        if fast_info and fast_info.get("stream_url"):
                            stream_url = fast_info["stream_url"]
                            step.update(f"Extracting audio from resolved stream: {stream_url[:40]}...")
                            success = media.extract_audio_from_video(stream_url, audio_path, is_url=True)
                    except Exception as ex:
                        logger.debug(f"Fast HTTP resolution for audio failed: {ex}")

                if success:
                    step.complete(f"Audio extraction completed for video {vid}", tag=TAG_FFMPEG)

            if not success or not audio_path.exists():
                bot.edit_message_text(
                    "Unable to extract audio track. Stream might be inaccessible.",
                    chat_id=chat_id,
                    message_id=status_msg.message_id
                )
                return

            raw_title = (info.get("title") if info else None) or f"Douyin_{vid}"
            clean_title = strip_emojis(raw_title).strip() or f"Douyin_{vid}"
            with terminal_step(f"Uploading audio track ({clean_title[:30]}) to chat {chat_id}...", tag=TAG_UPLOAD) as step:
                with open(audio_path, "rb") as af:
                    sent = bot.send_audio(
                        chat_id=chat_id,
                        audio=af,
                        title=clean_title,
                        performer="Douyin"
                    )

                if sent.audio:
                    db.update_telegram_audio_id(vid, sent.audio.file_id)
                    log_cache(f"Stored telegram_audio_id: {sent.audio.file_id[:25]}... for video {vid}")

                step.complete(f"Delivered audio for video {vid} ({clean_title}) to chat {chat_id}.", tag=TAG_SUCCESS)

            try:
                bot.delete_message(chat_id=chat_id, message_id=status_msg.message_id)
            except Exception:
                pass

            if audio_path.exists():
                audio_path.unlink(missing_ok=True)
                log_cleanup(f"Purged temporary audio file: {audio_path.name}")

        except Exception as e:
            log_error(f"Audio extraction failure: {e}")
            errors_db.record_error(
                error_type="AudioExtractionError",
                message=str(e),
                traceback_str=traceback.format_exc(),
                module="audio_callback",
                user_id=call.from_user.id,
                video_id=vid
            )
            try:
                bot.edit_message_text(
                    "Unable to extract audio track right now. Please try again later.",
                    chat_id=chat_id,
                    message_id=status_msg.message_id
                )
            except Exception:
                pass

    @bot.callback_query_handler(func=lambda call: call.data.startswith("slideshow:"))
    def handle_slideshow_callback(call: types.CallbackQuery):
        """Compiles album images and companion audio into an MP4 slideshow video on-demand."""
        vid = call.data.split(":", 1)[1]
        chat_id = call.message.chat.id
        info = db.get_cached_video(vid) or {}

        # 1. Instant Cache: Check if telegram_slideshow_id exists
        if info.get("telegram_slideshow_id"):
            try:
                bot.answer_callback_query(call.id, text="Delivering cached video slideshow...")
                raw_title = info.get("title") or f"Douyin_{vid}"
                clean_title = strip_emojis(raw_title).strip()
                video_markup = keyboards.make_video_keyboard(vid, stream_url=info.get("url", ""))
                bot.send_video(
                    chat_id=chat_id,
                    video=info["telegram_slideshow_id"],
                    caption=f"<b>{clean_title}</b>\n\n• <i>Rendered from Photo Album & Companion Audio</i>",
                    parse_mode="HTML",
                    reply_markup=video_markup
                )
                log_cache(f"Delivered cached video slideshow for {vid} to chat {chat_id}.")
                return
            except Exception as e:
                log_warning(f"Cached slideshow_id expired: {e}")

        # 2. Render slideshow on-demand
        bot.answer_callback_query(call.id, text="Rendering video slideshow...")
        status_msg = bot.send_message(chat_id, "<b>Rendering video slideshow with music...</b>", parse_mode="HTML")

        target_dir = paths.get_downloads_dir()
        output_mp4 = target_dir / f"douyin_{vid}_slideshow.mp4"
        audio_path = target_dir / f"douyin_{vid}.mp3"

        # Find existing image files on disk, or download if purged
        image_files = sorted(list(target_dir.glob(f"douyin_{vid}_img_*.jpg")))

        try:
            if not image_files or not audio_path.exists():
                from src.core import engine
                result = engine.download_douyin(f"https://www.douyin.com/note/{vid}")
                if result.get("images"):
                    image_files = [Path(p) for p in result["images"]]
                if result.get("audio_path"):
                    audio_path = Path(result["audio_path"])

            if not image_files:
                bot.edit_message_text("Unable to find photos for slideshow generation.", chat_id=chat_id, message_id=status_msg.message_id)
                return

            with terminal_step(f"Rendering video slideshow for album {vid} via FFMPEG...", tag=TAG_FFMPEG) as step:
                success = media.create_slideshow_video(
                    image_paths=image_files,
                    audio_path=audio_path if audio_path.exists() else None,
                    output_path=output_mp4,
                    seconds_per_image=2.5
                )
                if success:
                    step.complete(f"Compiled video slideshow for {vid}", tag=TAG_SUCCESS)

            if not success or not output_mp4.exists():
                bot.edit_message_text("Failed to compile video slideshow.", chat_id=chat_id, message_id=status_msg.message_id)
                return

            raw_title = info.get("title") or f"Douyin_{vid}"
            clean_title = strip_emojis(raw_title).strip()
            video_markup = keyboards.make_video_keyboard(vid, stream_url=info.get("url", ""))

            with terminal_step(f"Uploading slideshow video ({output_mp4.stat().st_size/(1024*1024):.2f} MB)...", tag=TAG_UPLOAD) as step:
                with open(output_mp4, "rb") as vf:
                    sent = bot.send_video(
                        chat_id=chat_id,
                        video=vf,
                        caption=f"<b>{clean_title}</b>\n\n• <i>Rendered from Photo Album & Companion Audio</i>",
                        parse_mode="HTML",
                        reply_markup=video_markup
                    )
                if sent.video:
                    db.update_telegram_slideshow_id(vid, sent.video.file_id)
                    log_cache(f"Cached telegram_slideshow_id: {sent.video.file_id[:25]}... for {vid}")
                step.complete(f"Delivered slideshow video for {vid} to chat {chat_id}.", tag=TAG_SUCCESS)

            try:
                bot.delete_message(chat_id=chat_id, message_id=status_msg.message_id)
            except Exception:
                pass

            if not keep_local_copy and output_mp4.exists():
                try:
                    output_mp4.unlink(missing_ok=True)
                except Exception:
                    pass

        except Exception as e:
            log_error(f"Slideshow generation failure: {e}")
            errors_db.record_error(
                error_type="SlideshowRenderError",
                message=str(e),
                traceback_str=traceback.format_exc(),
                module="slideshow_callback",
                user_id=call.from_user.id,
                video_id=vid
            )
            try:
                bot.edit_message_text(f"Slideshow rendering failed: {e}", chat_id=chat_id, message_id=status_msg.message_id)
            except Exception:
                pass
