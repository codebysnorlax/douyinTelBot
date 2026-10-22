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

    def test_audio_id_caching(self):
        db.record_video(
            video_id="7999888",
            url="https://example.com/stream.mp4",
            title="Audio Test",
            filesize=500000
        )
        db.update_telegram_audio_id("7999888", "AUDIO_FILE_ID_123")
        cached = db.get_cached_video("7999888")
        self.assertEqual(cached["telegram_audio_id"], "AUDIO_FILE_ID_123")

    def test_downloads_history_exclusion(self):
        # Admin ID: 999
        # Other user: 888
        db.upsert_user(999, username="admin")
        db.upsert_user(888, username="regular_user")

        db.record_download(999, "vid_admin_1", status="completed")
        db.record_download(888, "vid_user_1", status="completed")

        # Query all
        all_items, total_all, _ = db.get_downloads_history(page=1, page_size=10)
        self.assertEqual(total_all, 2)

        # Query excluding admin
        user_items, total_user, _ = db.get_downloads_history(page=1, page_size=10, exclude_user_id=999)
        self.assertEqual(total_user, 1)
        self.assertEqual(user_items[0]["video_id"], "vid_user_1")
        self.assertEqual(user_items[0]["user_id"], 888)

        # Export query
        export_items = db.get_all_downloads_for_export(exclude_user_id=999)
        self.assertEqual(len(export_items), 1)
        self.assertEqual(export_items[0]["video_id"], "vid_user_1")


if __name__ == "__main__":
    unittest.main()
