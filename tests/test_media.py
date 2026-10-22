"""
Unit tests for src/core/media.py
"""

import unittest
from unittest.mock import patch, MagicMock

from src.core import media


class TestMedia(unittest.TestCase):

    def test_extract_media_info_fallback(self):
        info = media.extract_media_info("/non/existent/file.mp4")
        self.assertEqual(info["format"], "MP4")
        self.assertEqual(info["codec"], "H264/AAC")
        self.assertEqual(info["width"], 0)

    def test_extract_media_info_mocked(self):
        mock_output = """{
            "streams": [
                {"codec_type": "video", "codec_name": "h264", "width": 1080, "height": 1920, "duration": "14.5"}
            ],
            "format": {
                "duration": "14.5",
                "bit_rate": "2500000"
            }
        }"""
        with patch("src.core.media.find_ffprobe_executable", return_value="/usr/bin/ffprobe"):
            with patch("pathlib.Path.exists", return_value=True):
                with patch("pathlib.Path.stat") as mock_stat:
                    mock_stat.return_value.st_size = 5000
                    with patch("subprocess.run") as mock_run:
                        mock_run.return_value = MagicMock(returncode=0, stdout=mock_output)
                        info = media.extract_media_info("sample.mp4")
                        self.assertEqual(info["width"], 1080)
                        self.assertEqual(info["height"], 1920)
                        self.assertEqual(info["duration"], 14.5)
                        self.assertEqual(info["bitrate"], 2500)
                        self.assertEqual(info["quality"], "1080p FHD")


    def test_create_slideshow_video_mocked(self):
        with patch("src.core.media.find_ffmpeg_executable", return_value="/usr/bin/ffmpeg"):
            with patch("pathlib.Path.exists", return_value=True):
                with patch("pathlib.Path.stat") as mock_stat:
                    mock_stat.return_value.st_size = 10000
                    with patch("subprocess.run") as mock_run:
                        mock_run.return_value = MagicMock(returncode=0)
                        success = media.create_slideshow_video(["img1.jpg", "img2.jpg"], "audio.mp3", "out.mp4")
                        self.assertTrue(success)
                        self.assertTrue(mock_run.called)


if __name__ == "__main__":
    unittest.main()
