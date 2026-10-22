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


if __name__ == "__main__":
    unittest.main()
