"""
Unit tests for src/system/env.py
"""

import os
import unittest
from unittest.mock import patch

from src.system import env


class TestEnvironmentDetection(unittest.TestCase):

    def test_termux_detection(self):
        with patch.dict(os.environ, {"TERMUX_VERSION": "0.118.0"}):
            self.assertTrue(env.is_termux())
            self.assertEqual(env.get_platform_name(), "Android (Termux)")
            self.assertEqual(env.get_recommended_workers(), 1)
            self.assertFalse(env.can_use_browser())

    def test_container_detection(self):
        with patch.dict(os.environ, {"RAILWAY_ENVIRONMENT": "production"}, clear=True):
            self.assertFalse(env.is_termux())
            self.assertTrue(env.is_container())
            self.assertEqual(env.get_platform_name(), "Container (Cloud/Docker)")

    def test_linux_vps_detection(self):
        with patch.dict(os.environ, {}, clear=True):
            with patch("os.path.exists", return_value=False):
                self.assertFalse(env.is_termux())
                self.assertFalse(env.is_container())
                self.assertEqual(env.get_platform_name(), "Linux Server / VPS")

    def test_worker_scaling_low_ram(self):
        with patch("src.system.env.is_termux", return_value=False):
            with patch("src.system.env.get_system_ram_mb", return_value=(2048, 1024)):
                self.assertEqual(env.get_recommended_workers(), 1)

    def test_worker_scaling_high_ram(self):
        with patch("src.system.env.is_termux", return_value=False):
            with patch("src.system.env.get_system_ram_mb", return_value=(8192, 6000)):
                with patch("src.system.env.get_cpu_cores", return_value=8):
                    self.assertEqual(env.get_recommended_workers(), 4)


if __name__ == "__main__":
    unittest.main()
