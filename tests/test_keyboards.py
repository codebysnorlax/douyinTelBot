"""
Unit tests for src/bot/keyboards.py
"""

import unittest
from src.bot import keyboards


class TestKeyboards(unittest.TestCase):

    def test_admin_main_keyboard(self):
        kb = keyboards.make_admin_main_keyboard()
        self.assertIsNotNone(kb.keyboard)
        callbacks = [btn.callback_data for row in kb.keyboard for btn in row if btn.callback_data]
        self.assertIn("adm:errs:1", callbacks)
        self.assertIn("adm:clean", callbacks)
        self.assertTrue(len(kb.keyboard) >= 3)

    def test_pagination_keyboard(self):
        page_videos = [
            {"video_id": "7111222333", "title": "Test video"}
        ]
        kb = keyboards.make_history_pagination_keyboard(1, 2, page_videos)
        self.assertIsNotNone(kb.keyboard)
        callbacks = [btn.callback_data for row in kb.keyboard for btn in row if btn.callback_data]
        self.assertIn("adm:show:7111222333", callbacks)
        self.assertIn("status:7111222333", callbacks)
        self.assertIn("adm:hist:2", callbacks)

    def test_video_keyboard(self):
        kb = keyboards.make_video_keyboard("7699399848038466010", stream_url="https://example.com/video.mp4")
        self.assertIsNotNone(kb.keyboard)
        callbacks = [btn.callback_data for row in kb.keyboard for btn in row if btn.callback_data]
        urls = [btn.url for row in kb.keyboard for btn in row if btn.url]
        self.assertIn("audio:7699399848038466010", callbacks)
        self.assertIn("status:7699399848038466010", callbacks)
        self.assertIn("https://example.com/video.mp4", urls)
        self.assertIn("https://www.douyin.com/video/7699399848038466010", urls)

    def test_album_keyboard(self):
        kb = keyboards.make_album_keyboard("7699399848038466011")
        self.assertIsNotNone(kb.keyboard)
        callbacks = [btn.callback_data for row in kb.keyboard for btn in row if btn.callback_data]
        urls = [btn.url for row in kb.keyboard for btn in row if btn.url]
        self.assertNotIn("slideshow:7699399848038466011", callbacks)
        self.assertIn("status:7699399848038466011", callbacks)
        self.assertIn("https://www.douyin.com/note/7699399848038466011", urls)

    def test_multi_video_keyboard(self):
        kb = keyboards.make_multi_video_keyboard("7699399848038466012")
        self.assertIsNotNone(kb.keyboard)
        callbacks = [btn.callback_data for row in kb.keyboard for btn in row if btn.callback_data]
        urls = [btn.url for row in kb.keyboard for btn in row if btn.url]
        self.assertNotIn("slideshow:7699399848038466012", callbacks)
        self.assertIn("status:7699399848038466012", callbacks)
        self.assertIn("https://www.douyin.com/video/7699399848038466012", urls)


    def test_errors_pagination_keyboard(self):
        errors = [
            {"id": 42, "error_type": "HttpError", "module": "fetch"}
        ]
        kb = keyboards.make_errors_pagination_keyboard(1, 2, errors)
        self.assertIsNotNone(kb.keyboard)
        callbacks = [btn.callback_data for row in kb.keyboard for btn in row if btn.callback_data]
        self.assertIn("adm:err_show:42:1", callbacks)
        self.assertIn("adm:err_clear", callbacks)
        self.assertIn("adm:errs:2", callbacks)

    def test_single_error_keyboard(self):
        kb = keyboards.make_single_error_keyboard(return_page=3)
        self.assertIsNotNone(kb.keyboard)
        callbacks = [btn.callback_data for row in kb.keyboard for btn in row if btn.callback_data]
        self.assertIn("adm:errs:3", callbacks)
        self.assertIn("adm:menu", callbacks)


if __name__ == "__main__":
    unittest.main()
