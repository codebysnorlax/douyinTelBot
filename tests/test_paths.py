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


if __name__ == "__main__":
    unittest.main()
