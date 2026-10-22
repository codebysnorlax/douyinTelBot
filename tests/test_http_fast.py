"""
Unit tests for src/core/extractors/http_fast.py
"""

import unittest
from unittest.mock import patch, MagicMock

from src.core.extractors import http_fast


class TestHttpFastExtractor(unittest.TestCase):

    def test_extract_video_detail(self):
        sample_detail = {
            "aweme_id": "7111222333444555666",
            "desc": "Great video test",
            "video": {
                "width": 1080,
                "height": 1920,
                "duration": 15000,
                "play_addr": {
                    "url_list": [
                        "https://aweme.snssdk.com/video/tos/sample.mp4"
                    ]
                }
            }
        }
        res = http_fast.extract_from_detail(sample_detail)
        self.assertIsNotNone(res)
        self.assertEqual(res["type"], "video")
        self.assertEqual(res["id"], "7111222333444555666")
        self.assertEqual(res["stream_url"], "https://aweme.snssdk.com/video/tos/sample.mp4")

    def test_extract_album_detail(self):
        sample_detail = {
            "aweme_id": "7999888777666555444",
            "desc": "Photo album test",
            "images": [
                {"url_list": ["https://p3.douyinpic.com/img1.jpg"]},
                {"url_list": ["https://p3.douyinpic.com/img2.jpg"]}
            ],
            "music": {
                "title": "BGM Song",
                "author": "Artist",
                "play_url": {"url_list": ["https://sf3-cdn-tos.douyinstatic.com/music.mp3"]}
            }
        }
        res = http_fast.extract_from_detail(sample_detail)
        self.assertIsNotNone(res)
        self.assertEqual(res["type"], "album")
        self.assertEqual(len(res["image_urls"]), 2)
        self.assertEqual(res["music_url"], "https://sf3-cdn-tos.douyinstatic.com/music.mp3")

    def test_cookie_optional_execution(self):
        # Verify that absence of cookies does NOT stop extraction from trying HTTP endpoints
        with patch("src.core.cookies.get_available_cookies", return_value=[]):
            with patch("requests.Session.get") as mock_get:
                mock_resp = MagicMock()
                mock_resp.status_code = 404
                mock_get.return_value = mock_resp

                res = http_fast.extract_post_fast_http("12345")
                self.assertIsNone(res)
                # Ensure it actually attempted HTTP get calls instead of aborting early
                self.assertTrue(mock_get.called)

    def test_extract_multi_video_live_photos(self):
        sample_detail = {
            "aweme_id": "7699207823171383269",
            "desc": "Live photo note with 2 video clips",
            "images": [
                {
                    "url_list": ["https://p3.douyinpic.com/img1.jpg"],
                    "video": {
                        "play_addr": {
                            "url_list": ["https://v26.douyinvod.com/clip1.mp4"]
                        }
                    }
                },
                {
                    "url_list": ["https://p3.douyinpic.com/img2.jpg"],
                    "video": {
                        "play_addr": {
                            "url_list": ["https://v26.douyinvod.com/clip2.mp4"]
                        }
                    }
                }
            ],
            "music": {
                "title": "BGM Audio",
                "author": "Creator",
                "play_url": {"url_list": ["https://sf3-cdn-tos.douyinstatic.com/music.mp3"]}
            }
        }
        res = http_fast.extract_from_detail(sample_detail)
        self.assertIsNotNone(res)
        self.assertEqual(res["type"], "multi_video")
        self.assertEqual(len(res["video_urls"]), 2)
        self.assertEqual(res["video_urls"][0], "https://v26.douyinvod.com/clip1.mp4")
        self.assertEqual(res["video_urls"][1], "https://v26.douyinvod.com/clip2.mp4")
        self.assertEqual(res["music_url"], "https://sf3-cdn-tos.douyinstatic.com/music.mp3")


if __name__ == "__main__":
    unittest.main()
