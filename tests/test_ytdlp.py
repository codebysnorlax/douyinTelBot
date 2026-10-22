"""
Unit tests for src/core/extractors/ytdlp_engine.py
"""

import unittest
from unittest.mock import patch, MagicMock

from src.core.extractors import ytdlp_engine


class TestYtDlpExtractor(unittest.TestCase):

    def test_extract_post_ytdlp_mocked(self):
        mock_info = {
            "id": "7555444333222111000",
            "title": "yt-dlp Extracted Title",
            "duration": 22.5,
            "width": 1080,
            "height": 1920,
            "formats": [
                {"url": "https://v.douyin.com/low.mp4", "tbr": 500, "vcodec": "h264"},
                {"url": "https://v.douyin.com/high.mp4", "tbr": 1800, "vcodec": "h264"}
            ]
        }

        with patch("yt_dlp.YoutubeDL") as MockYDL:
            instance = MockYDL.return_value.__enter__.return_value
            instance.extract_info.return_value = mock_info

            res = ytdlp_engine.extract_post_ytdlp("https://www.douyin.com/video/7555444333222111000")
            self.assertIsNotNone(res)
            self.assertEqual(res["type"], "video")
            self.assertEqual(res["id"], "7555444333222111000")
            self.assertEqual(res["stream_url"], "https://v.douyin.com/high.mp4")
            self.assertEqual(res["duration"], 22.5)

    def test_extract_post_ytdlp_failure_handling(self):
        with patch("yt_dlp.YoutubeDL") as MockYDL:
            instance = MockYDL.return_value.__enter__.return_value
            instance.extract_info.side_effect = Exception("Network error")

            res = ytdlp_engine.extract_post_ytdlp("https://invalid-url.com")
            self.assertIsNone(res)


if __name__ == "__main__":
    unittest.main()
