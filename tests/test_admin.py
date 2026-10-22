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

    @patch("src.storage.errors_db.get_errors")
    def test_build_admin_errors_panel_empty(self, mock_get_errors):
        mock_get_errors.return_value = ([], 0, 1)
        text, markup = admin.build_admin_errors_panel(page=1)
        self.assertIn("Server Error Logs", text)
        self.assertIn("No errors recorded", text)
        self.assertIsNotNone(markup)

    @patch("src.storage.errors_db.get_errors")
    def test_build_admin_errors_panel_with_items(self, mock_get_errors):
        errors = [
            {"id": 1, "error_type": "DownloadError", "module": "engine", "message": "Connection timed out", "user_id": 12345, "created_at": "2026-10-22T19:00:00"}
        ]
        mock_get_errors.return_value = (errors, 1, 1)
        text, markup = admin.build_admin_errors_panel(page=1)
        self.assertIn("Server Error Logs", text)
        self.assertIn("DownloadError", text)
        self.assertIn("Connection timed out", text)
        self.assertIsNotNone(markup)

    @patch("src.storage.errors_db.get_error_by_id")
    def test_build_single_error_card(self, mock_get_err):
        mock_get_err.return_value = {
            "id": 1,
            "error_type": "CriticalError",
            "module": "worker",
            "message": "Crash trace",
            "traceback": "Traceback:\n  File foo.py",
            "user_id": 12345,
            "video_id": "7111222",
            "created_at": "2026-10-22T19:00:00"
        }
        text, markup = admin.build_single_error_card(error_id=1, return_page=1)
        self.assertIn("CriticalError", text)
        self.assertIn("Traceback", text)
        self.assertIsNotNone(markup)

    @patch("src.storage.errors_db.clear_all_errors")
    def test_purge_all_errors(self, mock_clear):
        mock_clear.return_value = 5
        count = admin.purge_all_errors()
        self.assertEqual(count, 5)


if __name__ == "__main__":
    unittest.main()
