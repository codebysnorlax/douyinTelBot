"""
Unit tests for src/system/queue.py
"""

import unittest
from unittest.mock import patch, MagicMock

from src.system.queue import TaskQueueManager, DownloadTask


class TestTaskQueueManager(unittest.TestCase):

    def test_dynamic_worker_initialization(self):
        with patch("src.system.env.get_recommended_workers", return_value=1):
            qm = TaskQueueManager()
            self.assertEqual(qm.max_workers, 1)

        with patch("src.system.env.get_recommended_workers", return_value=4):
            qm = TaskQueueManager()
            self.assertEqual(qm.max_workers, 4)

    def test_in_flight_deduplication(self):
        qm = TaskQueueManager(max_workers=1)
        mock_callback1 = MagicMock()
        mock_callback2 = MagicMock()
        mock_progress = MagicMock()

        task1 = DownloadTask(user_id=1, raw_text="https://v.douyin.com/abc/", callback=mock_callback1, progress_callback=mock_progress)
        task2 = DownloadTask(user_id=2, raw_text="https://v.douyin.com/abc/", callback=mock_callback2, progress_callback=mock_progress)

        with patch("src.storage.db.get_cached_video", return_value=None):
            pos1 = qm.submit_task(task1, parser_extract_url=lambda t: t, parser_resolve_id=lambda u: "12345")
            self.assertEqual(pos1, 1)

            pos2 = qm.submit_task(task2, parser_extract_url=lambda t: t, parser_resolve_id=lambda u: "12345")
            # Should be merged into the existing in-flight task
            self.assertEqual(pos2, 2)
            self.assertIn("12345", qm._in_flight)
            self.assertEqual(len(qm._in_flight["12345"]), 2)


if __name__ == "__main__":
    unittest.main()
