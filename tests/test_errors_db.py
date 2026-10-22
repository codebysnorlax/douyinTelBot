"""
Unit tests for src/storage/errors_db.py
"""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.storage import errors_db, paths


class TestErrorsDatabase(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_errors.db"
        self.patcher = patch.object(paths, "get_errors_db_path", return_value=self.db_path)
        self.patcher.start()
        errors_db.init_errors_db()

    def tearDown(self):
        self.patcher.stop()
        self.temp_dir.cleanup()

    def test_record_and_get_errors(self):
        err_id = errors_db.record_error(
            error_type="TestError",
            message="Something went wrong",
            traceback_str="Traceback (most recent call last):\n  File ...",
            module="test_mod",
            user_id=12345,
            video_id="7999888777"
        )
        self.assertTrue(err_id > 0)
        self.assertEqual(errors_db.count_errors(), 1)

        items, total_count, total_pages = errors_db.get_errors(page=1, page_size=5)
        self.assertEqual(total_count, 1)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["error_type"], "TestError")
        self.assertEqual(items[0]["user_id"], 12345)

        detail = errors_db.get_error_by_id(err_id)
        self.assertIsNotNone(detail)
        self.assertIn("Traceback", detail["traceback"])

    def test_clear_all_errors(self):
        errors_db.record_error("Err1", "msg1")
        errors_db.record_error("Err2", "msg2")
        self.assertEqual(errors_db.count_errors(), 2)

        cleared = errors_db.clear_all_errors()
        self.assertEqual(cleared, 2)
        self.assertEqual(errors_db.count_errors(), 0)


if __name__ == "__main__":
    unittest.main()
