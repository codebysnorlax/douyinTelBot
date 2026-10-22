"""
Unit tests for src/bot/handlers.py
"""

import unittest
from unittest.mock import MagicMock, patch
from telebot import TeleBot

from src.bot import handlers


class TestHandlers(unittest.TestCase):

    def setUp(self):
        self.bot = TeleBot("123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11", threaded=False)
        self.config = {
            "telegram_token": "123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11",
            "admin_id": 5442726683,
            "keep_local_copy": False
        }
        handlers.register_handlers(self.bot, self.config)

    def test_handlers_registered(self):
        # Verify message handlers exist
        self.assertTrue(len(self.bot.message_handlers) > 0)
        # Verify callback query handlers exist
        self.assertTrue(len(self.bot.callback_query_handlers) > 0)

    @patch("src.storage.db.get_cached_video")
    def test_status_callback_handler(self, mock_get_video):
        mock_get_video.return_value = {
            "video_id": "7699399848038466010",
            "title": "Test Video",
            "filesize": 2694840,
            "quality": "4K Ultra HD",
            "format": "MP4",
            "codec": "HEVC/AAC",
            "duration": 5.5,
            "bitrate": 3740,
            "downloads_count": 2,
            "telegram_file_id": "BAACAgIAAxkBAA..."
        }

        call = MagicMock()
        call.id = "cb_123"
        call.data = "status:7699399848038466010"
        call.from_user.id = 12345
        call.message.chat.id = 12345

        with patch.object(self.bot, "answer_callback_query") as mock_answer:
            self.bot.process_new_callback_query([call])
            self.assertTrue(mock_answer.called)
            args, kwargs = mock_answer.call_args
            text = kwargs.get("text", "")
            self.assertIn("Quality: 4K Ultra HD", text)
            self.assertIn("Banned: None", text)
            self.assertIn("Cache: Instant (Active) (2x)", text)
            self.assertTrue(kwargs.get("show_alert", False))

    @patch("src.storage.db.get_cached_video")
    def test_cached_audio_callback_handler(self, mock_get_video):
        mock_get_video.return_value = {
            "video_id": "7699399848038466010",
            "title": "Test Video",
            "telegram_audio_id": "CQACAgIAAxkBAA..."
        }

        call = MagicMock()
        call.id = "cb_456"
        call.data = "audio:7699399848038466010"
        call.from_user.id = 12345
        call.message.chat.id = 12345

        with patch.object(self.bot, "send_audio") as mock_send_audio, \
             patch.object(self.bot, "answer_callback_query"):
            self.bot.process_new_callback_query([call])
            self.assertTrue(mock_send_audio.called)
            args, kwargs = mock_send_audio.call_args
            self.assertEqual(kwargs.get("audio"), "CQACAgIAAxkBAA...")

    @patch("src.storage.db.get_cached_video")
    @patch("src.storage.db.get_video_requester_details")
    def test_status_callback_handler_admin(self, mock_requester, mock_get_video):
        mock_get_video.return_value = {
            "video_id": "7699399848038466010",
            "title": "Test Video",
            "filesize": 2694840,
            "quality": "4K Ultra HD",
            "format": "MP4",
            "duration": 5.5,
            "downloads_count": 2,
            "telegram_file_id": "BAACAgIAAxkBAA..."
        }
        mock_requester.return_value = {
            "username": "tester_vip",
            "first_name": "VIP",
            "user_id": 998877,
            "created_at": "2026-10-21T20:33:26"
        }

        call = MagicMock()
        call.id = "cb_admin"
        call.data = "status:7699399848038466010"
        call.from_user.id = 5442726683  # Admin ID
        call.message.chat.id = 5442726683

        with patch.object(self.bot, "answer_callback_query") as mock_answer:
            self.bot.process_new_callback_query([call])
            self.assertTrue(mock_answer.called)
            args, kwargs = mock_answer.call_args
            text = kwargs.get("text", "")
            self.assertIn("User: @tester_vip (ID: 998877)", text)
            self.assertIn("Date: 2026-10-21 20:33:26", text)
            self.assertIn("Post: 7699399848038466010", text)
            self.assertTrue(kwargs.get("show_alert", False))

    @patch("src.storage.errors_db.get_errors")
    def test_errors_command_handler(self, mock_get_errors):
        mock_get_errors.return_value = ([], 0, 1)
        msg = MagicMock()
        msg.text = "/errors"
        msg.content_type = "text"
        msg.from_user.id = 5442726683
        msg.chat.id = 5442726683

        with patch.object(self.bot, "reply_to") as mock_reply:
            self.bot.process_new_messages([msg])
            self.assertTrue(mock_reply.called)
            args, kwargs = mock_reply.call_args
            text = args[1]
            self.assertIn("Server Error Logs", text)

    @patch("src.storage.db.get_cached_video")
    def test_slideshow_callback_cached(self, mock_get_video):
        mock_get_video.return_value = {
            "video_id": "7699207823171383269",
            "title": "Album Slideshow",
            "telegram_slideshow_id": "BAACAgIAAxkBAAslideshow..."
        }
        call = MagicMock()
        call.id = "cb_slide"
        call.data = "slideshow:7699207823171383269"
        call.from_user.id = 12345
        call.message.chat.id = 12345

        with patch.object(self.bot, "answer_callback_query"):
            with patch.object(self.bot, "send_video") as mock_send_video:
                self.bot.process_new_callback_query([call])
                self.assertTrue(mock_send_video.called)
                args, kwargs = mock_send_video.call_args
                self.assertEqual(kwargs.get("video"), "BAACAgIAAxkBAAslideshow...")

    def test_fast_url_acknowledgment(self):
        msg = MagicMock()
        msg.text = "7.22 03/24 l@G.jK 08/04 怎么说？ https://v.douyin.com/2SH2hnE6wRY/ 复制此链接"
        msg.content_type = "text"
        msg.from_user.id = 12345
        msg.from_user.username = "fast_user"
        msg.from_user.first_name = "Fast"
        msg.from_user.last_name = "User"
        msg.chat.id = 12345

        with patch("src.system.queue.queue_manager.submit_task", return_value=1):
            with patch.object(self.bot, "reply_to") as mock_reply:
                mock_reply.return_value = MagicMock(message_id=999)
                self.bot.process_new_messages([msg])
                self.assertTrue(mock_reply.called)
                reply_text = mock_reply.call_args[0][1]
                self.assertIn("Got the URL", reply_text)
                self.assertNotIn("⚡", reply_text)

    def test_zero_emojis_in_url_acknowledgment(self):
        msg = MagicMock()
        msg.text = "Check this https://v.douyin.com/2SH2hnE6wRY/"
        msg.content_type = "text"
        msg.from_user.id = 12345
        msg.chat.id = 12345

        with patch("src.system.queue.queue_manager.submit_task", return_value=1):
            with patch.object(self.bot, "reply_to") as mock_reply:
                mock_reply.return_value = MagicMock(message_id=999)
                self.bot.process_new_messages([msg])
                self.assertTrue(mock_reply.called)
                reply_text = mock_reply.call_args[0][1]
                # Strictly ensure no emojis
                for emoji_char in ["⚡", "🎬", "🎵", "✅", "❌", "🔥"]:
                    self.assertNotIn(emoji_char, reply_text)


if __name__ == "__main__":
    unittest.main()
