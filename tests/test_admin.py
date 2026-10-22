"""
Unit tests for src/bot/admin.py
"""

import unittest
from unittest.mock import patch

from src.bot import admin


class TestAdmin(unittest.TestCase):

    def test_build_admin_main_dashboard(self):
        text, markup = admin.build_admin_main_dashboard(admin_id=5442726683)
        self.assertIn("Admin Control Panel", text)
        self.assertIn("5442726683", text)
        self.assertIsNotNone(markup)

    def test_build_admin_server_panel(self):
        text, markup = admin.build_admin_server_panel()
        self.assertIn("Server & System Health", text)
        self.assertIn("Environment:", text)
        self.assertIsNotNone(markup)

    @patch("src.storage.db.get_downloads_history")
    def test_build_admin_history_panel_empty(self, mock_get_hist):
        mock_get_hist.return_value = ([], 0, 1)
        text, markup = admin.build_admin_history_panel(page=1, exclude_user_id=5442726683)
        self.assertIn("User Download History", text)
        self.assertIn("Admin's own downloads are excluded", text)
        self.assertIsNotNone(markup)

    @patch("src.storage.db.get_downloads_history")
    def test_build_admin_history_panel_with_items(self, mock_get_hist):
        items = [
            {"video_id": "7111222333", "format": "MP4", "filesize": 1048576, "quality": "HD", "title": "Test Title", "user_id": 12345, "created_at": "2026-10-22T12:00:00"}
        ]
        mock_get_hist.return_value = (items, 1, 1)
        text, markup = admin.build_admin_history_panel(page=1, exclude_user_id=5442726683)
        self.assertIn("User Download History", text)
        self.assertIn("7111222333", text)
        self.assertIn("12345", text)
        self.assertIsNotNone(markup)


if __name__ == "__main__":
    unittest.main()
