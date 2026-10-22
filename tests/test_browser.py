"""
Unit tests for src/core/extractors/browser.py
"""

import unittest
from unittest.mock import patch

from src.core.extractors import browser


class TestBrowserExtractor(unittest.TestCase):

    def test_bypasses_on_termux_or_policy(self):
        with patch("src.system.env.can_use_browser", return_value=False):
            res = browser.extract_post_via_browser("12345")
            self.assertIsNone(res)

    def test_bypasses_when_playwright_missing(self):
        with patch("src.system.env.can_use_browser", return_value=True):
            with patch.dict("sys.modules", {"playwright": None}):
                res = browser.extract_post_via_browser("12345")
                self.assertIsNone(res)


if __name__ == "__main__":
    unittest.main()
