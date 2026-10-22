"""
Unit tests for src/bot/app.py
"""

import os
import unittest
from unittest.mock import patch, MagicMock

from src.bot import app


class TestApp(unittest.TestCase):

    def test_load_config_env(self):
        with patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": "12345:ABCDEF", "ADMIN_ID": "98765"}):
            cfg = app.load_config()
            self.assertEqual(cfg["bot_token"], "12345:ABCDEF")
            self.assertEqual(cfg["admin_id"], 98765)


if __name__ == "__main__":
    unittest.main()
