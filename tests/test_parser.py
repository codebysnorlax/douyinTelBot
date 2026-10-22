"""
Unit tests for src/core/parser.py
"""

import unittest
from pathlib import Path

from src.core import parser


class TestParser(unittest.TestCase):

    def test_extract_url(self):
        text = "Check this out: 0.79 复制打开抖音... https://v.douyin.com/gu3EnSpAEm4/ test"
        url = parser.extract_url(text)
        self.assertEqual(url, "https://v.douyin.com/gu3EnSpAEm4/")

    def test_direct_video_id(self):
        url = "https://www.douyin.com/video/7697251662818497131"
        vid, post_type = parser.resolve_post_info(url)
        self.assertEqual(vid, "7697251662818497131")
        self.assertEqual(post_type, "video")

    def test_direct_note_id(self):
        url = "https://www.douyin.com/note/7697251662818497132"
        vid, post_type = parser.resolve_post_info(url)
        self.assertEqual(vid, "7697251662818497132")
        self.assertEqual(post_type, "note")

    def test_parse_pace_f_aweme_detail_from_fixture(self):
        fixture_path = Path("tests/fixtures/test_note.html")
        if fixture_path.exists():
            html_content = fixture_path.read_text(encoding="utf-8")
            detail = parser.parse_pace_f_aweme_detail(html_content)
            self.assertIsNotNone(detail)
            # Detail should contain description or images or aweme_id
            self.assertTrue("desc" in detail or "images" in detail or "awemeId" in detail or "aweme_id" in detail)


if __name__ == "__main__":
    unittest.main()
