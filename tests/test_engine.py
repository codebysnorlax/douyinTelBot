"""
Unit tests for src/core/engine.py
"""

import unittest
from unittest.mock import patch, MagicMock

from src.core import engine


class TestEngine(unittest.TestCase):

    def test_invalid_url_raises(self):
        with self.assertRaises(ValueError):
            engine.download_douyin("not a douyin link")

    def test_tier0_success_skips_further_tiers(self):
        mock_extracted = {
            "type": "video",
            "id": "7111222",
            "title": "Tier 0 Video",
            "stream_url": "https://test.com/stream.mp4"
        }
        with patch("src.core.parser.resolve_post_info", return_value=("7111222", "video")):
            with patch("src.core.extractors.http_fast.extract_post_fast_http", return_value=mock_extracted):
                with patch("src.core.extractors.ytdlp_engine.extract_post_ytdlp") as mock_ytdlp:
                    with patch("src.core.extractors.browser.extract_post_via_browser") as mock_browser:
                        with patch("requests.get") as mock_get:
                            mock_resp = MagicMock()
                            mock_resp.iter_content.return_value = [b"videochunk"]
                            mock_get.return_value = mock_resp
                            with patch("src.core.media.extract_media_info", return_value={"quality": "HD", "format": "MP4", "codec": "H264", "duration": 10.0, "bitrate": 1000}):
                                with patch("builtins.open", MagicMock()):
                                    res = engine.download_douyin("https://www.douyin.com/video/7111222")
                                    self.assertEqual(res["id"], "7111222")
                                    self.assertFalse(mock_ytdlp.called)
                                    self.assertFalse(mock_browser.called)

    def test_tier1_invoked_when_tier0_fails(self):
        mock_extracted = {
            "type": "video",
            "id": "7222333",
            "title": "Tier 1 Video",
            "stream_url": "https://test.com/stream.mp4"
        }
        with patch("src.core.parser.resolve_post_info", return_value=("7222333", "video")):
            with patch("src.core.extractors.http_fast.extract_post_fast_http", return_value=None):
                with patch("src.core.extractors.ytdlp_engine.extract_post_ytdlp", return_value=mock_extracted) as mock_ytdlp:
                    with patch("src.core.extractors.browser.extract_post_via_browser") as mock_browser:
                        with patch("requests.get") as mock_get:
                            mock_resp = MagicMock()
                            mock_resp.iter_content.return_value = [b"videochunk"]
                            mock_get.return_value = mock_resp
                            with patch("src.core.media.extract_media_info", return_value={"quality": "HD", "format": "MP4", "codec": "H264", "duration": 10.0, "bitrate": 1000}):
                                with patch("builtins.open", MagicMock()):
                                    res = engine.download_douyin("https://www.douyin.com/video/7222333")
                                    self.assertEqual(res["id"], "7222333")
                                    self.assertTrue(mock_ytdlp.called)
                                    self.assertFalse(mock_browser.called)


if __name__ == "__main__":
    unittest.main()
