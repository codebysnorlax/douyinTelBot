"""
Unit tests for src/bot/keyboards.py
"""

import unittest
from src.bot import keyboards


class TestKeyboards(unittest.TestCase):

    def test_admin_main_keyboard(self):
        kb = keyboards.make_admin_main_keyboard()
        self.assertIsNotNone(kb.keyboard)
        self.assertTrue(len(kb.keyboard) >= 3)

    def test_pagination_keyboard(self):
        page_videos = [
            {"video_id": "7111222333", "title": "Test video"}
        ]
        kb = keyboards.make_history_pagination_keyboard(1, 2, page_videos)
        self.assertIsNotNone(kb.keyboard)
        callbacks = [btn.callback_data for row in kb.keyboard for btn in row]
        self.assertIn("adm:vshow:7111222333:1", callbacks)
        self.assertIn("adm:hist:2", callbacks)


if __name__ == "__main__":
    unittest.main()
