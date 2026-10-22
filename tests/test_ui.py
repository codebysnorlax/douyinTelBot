"""
Unit tests for src/system/ui.py
"""

import unittest
from src.system import ui


class TestUI(unittest.TestCase):

    def test_strip_emojis(self):
        text = "Hello 🎬 world 🚀! 😃"
        cleaned = ui.strip_emojis(text)
        self.assertEqual(cleaned, "Hello world !")

    def test_format_line(self):
        line = ui._format_line(ui.TAG_INFO, "Testing format line")
        self.assertIn("[INFO]", line)
        self.assertIn("Testing format line", line)


if __name__ == "__main__":
    unittest.main()
