"""
Terminal UI Utility Module
Provides clean ANSI colored logging with timestamps and braille spinner animation (⣻ style).
Optimized for small screens (Termux / mobile) without text wrapping or emojis.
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
    """Formats log line with a dim timestamp and colored tag with full technical detail."""
    timestamp = f"{GRAY}[{time.strftime('%H:%M:%S')}]{RESET}"
    msg = strip_emojis(msg)
    if text_color:
        return f"{timestamp} {tag} {text_color}{msg}{RESET}"
    return f"{timestamp} {tag} {msg}"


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


class Spinner:
    """
    Classic 2x3 Braille dot spinner animation (⠋ ⠙ ⠹ ⠸ ⠼ ⠴ ⠦ ⠧ ⠇ ⠏).
    Smoothly rotates a dot along the perimeter of a 2x3 dot matrix.
    Safely throttled in non-interactive / daemon environments to prevent log spam.
    """
    FRAMES = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]

    def __init__(self, message: str = "Processing...", delay: float = 0.08):
        self.message = strip_emojis(message)
        self.delay = delay
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()
        self._is_tty = hasattr(sys.stdout, "isatty") and sys.stdout.isatty()
        self._last_logged_msg = None

    def _spin(self):
        if not self._is_tty:
            return
        idx = 0
        while not self._stop_event.is_set():
            with self._lock:
                frame = self.FRAMES[idx % len(self.FRAMES)]
                msg = self.message

            cols = get_term_width()
            max_len = max(20, min(cols - 8, 38))
            if len(msg) > max_len:
                msg = msg[:max_len - 3] + "..."

            sys.stdout.write(f"\r\033[2K {BOLD}{CYAN}{frame}{RESET} {WHITE}{msg}{RESET}")
            sys.stdout.flush()
            idx += 1
            time.sleep(self.delay)

    def start(self):
        """Starts spinner only if interactive TTY is present."""
        if not self._is_tty:
            if self._last_logged_msg != self.message:
                self._last_logged_msg = self.message
                log_info(self.message)
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._spin, daemon=True)
        self._thread.start()

    def update_text(self, new_message: str):
        """Updates spinner text safely."""
        clean = strip_emojis(new_message)
        with self._lock:
            self.message = clean
        if not self._is_tty:
            if self._last_logged_msg != clean:
                self._last_logged_msg = clean
                log_info(clean)

    def stop(self):
        """Stops the spinner and clears line."""
        if self._thread and self._thread.is_alive():
            self._stop_event.set()
            self._thread.join()
            sys.stdout.write("\r\033[2K")
            sys.stdout.flush()

    def succeed(self, final_msg: str):
        """Stops the spinner and prints a green success line."""
        self.stop()
        log_success(final_msg)

    def fail(self, final_msg: str):
        """Stops the spinner and prints a red error line."""
        self.stop()
        log_error(final_msg)

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type and not issubclass(exc_type, (SystemExit, KeyboardInterrupt)):
            self.fail(f"Failed: {exc_val}")
        else:
            self.stop()


