"""
Unit tests for src/core/cookies.py
"""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.core import cookies


class TestCookies(unittest.TestCase):

    def test_parse_raw_cookie_string(self):
        raw = "sessionid=abc123xyz; passport_csrf_token=token456"
        parsed = cookies.parse_raw_cookie_string(raw)
        self.assertEqual(len(parsed), 2)
        names = {c["name"]: c["value"] for c in parsed}
        self.assertEqual(names["sessionid"], "abc123xyz")
        self.assertEqual(names["passport_csrf_token"], "token456")

    def test_save_and_parse_netscape_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "test_cookies.txt"
            raw = "odin_tt=val1; msToken=val2"
            cookies.save_cookies_txt(raw, filepath=file_path)

            self.assertTrue(file_path.exists())
            parsed = cookies.parse_netscape_cookie_file(file_path)
            self.assertEqual(len(parsed), 2)
            names = {c["name"]: c["value"] for c in parsed}
            self.assertEqual(names["odin_tt"], "val1")
            self.assertEqual(names["msToken"], "val2")


if __name__ == "__main__":
    unittest.main()
