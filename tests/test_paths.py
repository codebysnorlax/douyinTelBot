"""
Unit tests for src/storage/paths.py
"""

import os
import unittest
from unittest.mock import patch
from pathlib import Path

from src.storage import paths


class TestPathResolution(unittest.TestCase):

    def test_default_paths(self):
        with patch.dict(os.environ, {}, clear=True):
            db_path = paths.get_db_path()
            self.assertTrue(db_path.name.endswith(".db"))
            dl_path = paths.get_downloads_dir()
            self.assertTrue(dl_path.exists())

    def test_custom_data_dir(self):
        custom_dir = str(paths.PROJECT_ROOT / "test_temp_data")
        try:
            with patch.dict(os.environ, {"DATA_DIR": custom_dir}):
                self.assertEqual(paths.get_base_data_dir(), Path(custom_dir))
                self.assertEqual(paths.get_db_path(), Path(custom_dir) / "douyin_bot.db")
        finally:
            if os.path.exists(custom_dir):
                os.rmdir(custom_dir)

    def test_cleanup_temp_file(self):
        tmp_file = paths.get_downloads_dir() / "test_cleanup.tmp"
        tmp_file.write_text("temporary data")
        self.assertTrue(tmp_file.exists())
        res = paths.cleanup_temp_file(tmp_file)
        self.assertTrue(res)
        self.assertFalse(tmp_file.exists())
        self.assertFalse(paths.cleanup_temp_file(None))
        self.assertFalse(paths.cleanup_temp_file("non_existent_file.xyz"))


if __name__ == "__main__":
    unittest.main()
