"""
Unit tests for src/storage/db.py
"""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.storage import db, paths


class TestDatabase(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_douyin.db"
        self.patcher = patch.object(paths, "get_db_path", return_value=self.db_path)
        self.patcher.start()
        db.init_db()

    def tearDown(self):
        self.patcher.stop()
        self.temp_dir.cleanup()

    def test_user_crud(self):
        db.upsert_user(12345, username="testuser", first_name="Test", last_name="User")
        stats = db.get_user_stats(12345)
        self.assertIsNotNone(stats["user"])
        self.assertEqual(stats["user"]["username"], "testuser")

    def test_video_crud_and_caching(self):
        db.record_video(
            video_id="7123456789012345678",
            url="https://aweme.snssdk.com/video.mp4",
            title="Test Video Title",
            filesize=1048576,
            telegram_file_id="BAACAgIAAxkBAAIB...",
            quality="1080p",
            format="MP4"
        )
        cached = db.get_cached_video("7123456789012345678")
        self.assertIsNotNone(cached)
        self.assertEqual(cached["title"], "Test Video Title")
        self.assertEqual(cached["telegram_file_id"], "BAACAgIAAxkBAAIB...")

        # Test download record
        db.record_download(12345, "7123456789012345678", status="completed")
        sys_stats = db.get_system_stats()
        self.assertEqual(sys_stats["total_completed_downloads"], 1)


if __name__ == "__main__":
    unittest.main()
