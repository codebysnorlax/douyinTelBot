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


    def test_terminal_spinner_lifecycle(self):
        spinner = ui.TerminalSpinner("Processing item...", tag=ui.TAG_DOWNLOAD)
        self.assertEqual(spinner.message, "Processing item...")
        self.assertEqual(spinner.tag, ui.TAG_DOWNLOAD)
        self.assertIn("⣷", ui.TerminalSpinner.FRAMES)
        spinner.start()
        self.assertTrue(spinner.running)
        spinner.update_message("Downloading 50%...")
        self.assertEqual(spinner.message, "Downloading 50%...")
        spinner.stop("Downloaded successfully!", final_tag=ui.TAG_SUCCESS)
        self.assertFalse(spinner.running)

    def test_terminal_step_context_manager(self):
        with ui.terminal_step("Step running...", tag=ui.TAG_FETCH) as step:
            self.assertTrue(step._spinner.running)
            step.update("Step almost done...")
            self.assertEqual(step._spinner.message, "Step almost done...")
            step.complete("Step finished!", tag=ui.TAG_INFO)
            self.assertTrue(step._completed)
            self.assertFalse(step._spinner.running)

    def test_terminal_step_exception_cleanup(self):
        try:
            with ui.terminal_step("Will fail...", tag=ui.TAG_UPLOAD) as step:
                self.assertTrue(step._spinner.running)
                raise RuntimeError("Test simulated crash")
        except RuntimeError:
            pass
        self.assertFalse(step._spinner.running)


if __name__ == "__main__":
    unittest.main()
