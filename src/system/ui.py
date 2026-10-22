"""
Terminal UI & ANSI Styling Module
Provides clean ANSI colored logging with timestamps and braille spinner animation.
Optimized for mobile / Termux screens and server consoles without emojis or word wrapping.
"""

import sys
import re
import time
import shutil
import threading

# ANSI Colors & Formatting
RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"

# Standard & High-Intensity ANSI Colors
RED = "\033[91m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
BLUE = "\033[94m"
MAGENTA = "\033[95m"
CYAN = "\033[96m"
WHITE = "\033[97m"
GRAY = "\033[90m"

# Bold Colored Badges
TAG_INFO = f"{BOLD}{CYAN}[INFO]{RESET}"
TAG_SUCCESS = f"{BOLD}{GREEN}[SUCCESS]{RESET}"
TAG_WARNING = f"{BOLD}{YELLOW}[WARNING]{RESET}"
TAG_ERROR = f"{BOLD}{RED}[ERROR]{RESET}"
TAG_QUEUE = f"{BOLD}{MAGENTA}[QUEUE]{RESET}"
TAG_CACHE = f"{BOLD}{BLUE}[CACHE]{RESET}"
TAG_FETCH = f"{BOLD}{CYAN}[FETCH]{RESET}"
TAG_DOWNLOAD = f"{BOLD}{BLUE}[DOWNLOAD]{RESET}"
TAG_UPLOAD = f"{BOLD}{GREEN}[UPLOAD]{RESET}"
TAG_CLEANUP = f"{BOLD}{GRAY}[CLEANUP]{RESET}"
TAG_SQLITE = f"{BOLD}{YELLOW}[SQLITE]{RESET}"
TAG_HTTP = f"{BOLD}{CYAN}[HTTP]{RESET}"
TAG_BROWSER = f"{BOLD}{MAGENTA}[BROWSER]{RESET}"
TAG_FFMPEG = f"{BOLD}{BLUE}[FFMPEG]{RESET}"


def strip_emojis(text: str) -> str:
    """Removes all emojis, pictographs, and dingbats from text."""
    if not text:
        return ""
    pattern = re.compile(
        "["
        "\U00010000-\U0010ffff"
        "\u2600-\u26ff"
        "\u2700-\u27bf"
        "\u2300-\u23ff"
        "\u2b50\u2b55\u231a\u231b\u2328\u23cf"
        "\u25aa\u25ab\u25fe\u25fd\u25fb\u25fc"
        "\ufe0f"
        "]+",
        flags=re.UNICODE
    )
    cleaned = pattern.sub("", text)
    return re.sub(r"\s+", " ", cleaned).strip()


def get_term_width() -> int:
    """Returns safe terminal width for mobile/Termux display."""
    try:
        cols = shutil.get_terminal_size((80, 20)).columns
        return max(40, cols)
    except Exception:
        return 80


def _format_line(tag: str, msg: str, text_color: str = "") -> str:
    """Formats log line with a dim timestamp and colored tag."""
    timestamp = f"{GRAY}[{time.strftime('%H:%M:%S')}]{RESET}"
    clean_msg = strip_emojis(msg)
    if text_color:
        return f"{timestamp} {tag} {text_color}{clean_msg}{RESET}"
    return f"{timestamp} {tag} {clean_msg}"


def log_info(msg: str):
    print(_format_line(TAG_INFO, msg), flush=True)


def log_success(msg: str):
    print(_format_line(TAG_SUCCESS, msg, GREEN), flush=True)


def log_warning(msg: str):
    print(_format_line(TAG_WARNING, msg, YELLOW), flush=True)


def log_error(msg: str):
    print(_format_line(TAG_ERROR, msg, RED), flush=True)


def log_queue(msg: str):
    print(_format_line(TAG_QUEUE, msg, MAGENTA), flush=True)


def log_cache(msg: str):
    print(_format_line(TAG_CACHE, msg, BLUE), flush=True)


def log_fetch(msg: str):
    print(_format_line(TAG_FETCH, msg, CYAN), flush=True)


def log_download(msg: str):
    print(_format_line(TAG_DOWNLOAD, msg, BLUE), flush=True)


def log_upload(msg: str):
    print(_format_line(TAG_UPLOAD, msg, GREEN), flush=True)


def log_cleanup(msg: str):
    print(_format_line(TAG_CLEANUP, msg, GRAY), flush=True)


def log_sqlite(msg: str):
    print(_format_line(TAG_SQLITE, msg, YELLOW), flush=True)


def log_http(msg: str):
    print(_format_line(TAG_HTTP, msg, CYAN), flush=True)


def log_browser(msg: str):
    print(_format_line(TAG_BROWSER, msg, MAGENTA), flush=True)


def log_ffmpeg(msg: str):
    print(_format_line(TAG_FFMPEG, msg, BLUE), flush=True)


class TerminalSpinner:
    """
    Minimal braille spinner running on a daemon thread.
    Animates in terminal without emojis.
    """
    FRAMES = ["⣾", "⣽", "⣻", "⢿", "⡿", "⣟", "⣯", "⣷"]

    def __init__(self, message: str = "Processing..."):
        self.message = strip_emojis(message)
        self.running = False
        self._thread = None

    def _spin(self):
        idx = 0
        while self.running:
            frame = self.FRAMES[idx % len(self.FRAMES)]
            sys.stdout.write(f"\r{CYAN}[ {frame} ]{RESET} {self.message}   ")
            sys.stdout.flush()
            idx += 1
            time.sleep(0.1)

    def update_message(self, new_message: str):
        self.message = strip_emojis(new_message)

    def start(self):
        if not self.running and sys.stdout.isatty():
            self.running = True
            self._thread = threading.Thread(target=self._spin, daemon=True)
            self._thread.start()

    def stop(self, final_msg: str | None = None):
        if self.running:
            self.running = False
            if self._thread:
                self._thread.join(timeout=0.3)
            sys.stdout.write("\r\033[K")
            sys.stdout.flush()
            if final_msg:
                log_info(final_msg)
