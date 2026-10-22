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


def _print_formatted(formatted: str):
    """Prints a log line, temporarily clearing any active spinner in interactive mode."""
    with _print_lock:
        with _spinner_lock:
            if _is_interactive() and _active_spinners:
                try:
                    sys.stdout.write("\r\033[K")
                except Exception:
                    pass
            try:
                sys.stdout.write(formatted + "\n")
                sys.stdout.flush()
            except Exception:
                pass


def log_tag(tag: str, msg: str):
    """Logs message with given tag and appropriate ANSI color."""
    color = ""
    if tag == TAG_SUCCESS:
        color = GREEN
    elif tag == TAG_WARNING:
        color = YELLOW
    elif tag == TAG_ERROR:
        color = RED
    elif tag in (TAG_DOWNLOAD, TAG_FFMPEG, TAG_CACHE):
        color = BLUE
    elif tag in (TAG_UPLOAD,):
        color = GREEN
    elif tag in (TAG_FETCH, TAG_HTTP):
        color = CYAN
    elif tag in (TAG_QUEUE, TAG_BROWSER):
        color = MAGENTA
    _print_formatted(_format_line(tag, msg, color))


def log_info(msg: str):
    _print_formatted(_format_line(TAG_INFO, msg))


def log_success(msg: str):
    _print_formatted(_format_line(TAG_SUCCESS, msg, GREEN))


def log_warning(msg: str):
    _print_formatted(_format_line(TAG_WARNING, msg, YELLOW))


def log_error(msg: str):
    _print_formatted(_format_line(TAG_ERROR, msg, RED))


def log_queue(msg: str):
    _print_formatted(_format_line(TAG_QUEUE, msg, MAGENTA))


def log_cache(msg: str):
    _print_formatted(_format_line(TAG_CACHE, msg, BLUE))


def log_fetch(msg: str):
    _print_formatted(_format_line(TAG_FETCH, msg, CYAN))


def log_download(msg: str):
    _print_formatted(_format_line(TAG_DOWNLOAD, msg, BLUE))


def log_upload(msg: str):
    _print_formatted(_format_line(TAG_UPLOAD, msg, GREEN))


def log_cleanup(msg: str):
    _print_formatted(_format_line(TAG_CLEANUP, msg, GRAY))


def log_sqlite(msg: str):
    _print_formatted(_format_line(TAG_SQLITE, msg, YELLOW))


def log_http(msg: str):
    _print_formatted(_format_line(TAG_HTTP, msg, CYAN))


def log_browser(msg: str):
    _print_formatted(_format_line(TAG_BROWSER, msg, MAGENTA))


def log_ffmpeg(msg: str):
    _print_formatted(_format_line(TAG_FFMPEG, msg, BLUE))


# Spinner Background Thread Synchronization
_print_lock = threading.Lock()
_spinner_lock = threading.Lock()
_active_spinners: list["TerminalSpinner"] = []
_spinner_thread: threading.Thread | None = None
_spinner_stop_event = threading.Event()


def _is_interactive() -> bool:
    """Returns True if stdout is an interactive terminal or forcing spinner."""
    import os
    try:
        return sys.stdout.isatty() or os.environ.get("FORCE_SPINNER", "").lower() in ("1", "true")
    except Exception:
        return False


def _spinner_loop():
    idx = 0
    while not _spinner_stop_event.is_set():
        with _spinner_lock:
            if not _active_spinners:
                break
            current = _active_spinners[-1]
            frame = TerminalSpinner.FRAMES[idx % len(TerminalSpinner.FRAMES)]
            msg = current.message
            tag = current.tag
            tag_str = f"{tag} " if tag else ""
            line = f"\r{CYAN}[ {frame} ]{RESET} {tag_str}{msg}   "
            if _is_interactive():
                try:
                    sys.stdout.write(line)
                    sys.stdout.flush()
                except Exception:
                    pass
        idx += 1
        time.sleep(0.08)


def _start_spinner(spinner: "TerminalSpinner"):
    global _spinner_thread
    with _spinner_lock:
        if spinner not in _active_spinners:
            _active_spinners.append(spinner)
        if _is_interactive():
            if _spinner_thread is None or not _spinner_thread.is_alive():
                _spinner_stop_event.clear()
                _spinner_thread = threading.Thread(target=_spinner_loop, daemon=True)
                _spinner_thread.start()


def _stop_spinner(spinner: "TerminalSpinner"):
    global _spinner_thread
    with _spinner_lock:
        if spinner in _active_spinners:
            _active_spinners.remove(spinner)
        if _is_interactive():
            try:
                sys.stdout.write("\r\033[K")
                sys.stdout.flush()
            except Exception:
                pass
        if not _active_spinners:
            _spinner_stop_event.set()
            _spinner_thread = None


class TerminalSpinner:
    """
    Braille spinner running on a daemon thread.
    Animates in terminal in real-time with '⣷' and transitions to final log upon completion.
    """
    FRAMES = ["⣷", "⣯", "⣟", "⡿", "⢿", "⣻", "⣽", "⣾"]

    def __init__(self, message: str = "Processing...", tag: str = ""):
        self.message = strip_emojis(message)
        self.tag = tag
        self.running = False
        self._thread = None

    def update_message(self, new_message: str):
        self.message = strip_emojis(new_message)

    def start(self):
        if not self.running:
            self.running = True
            _start_spinner(self)

    def stop(self, final_msg: str | None = None, final_tag: str | None = None, final_type: str | None = None):
        if self.running:
            self.running = False
            _stop_spinner(self)
            if final_msg:
                tag = final_tag
                if not tag:
                    type_map = {
                        "download": TAG_DOWNLOAD,
                        "upload": TAG_UPLOAD,
                        "fetch": TAG_FETCH,
                        "info": TAG_INFO,
                        "ffmpeg": TAG_FFMPEG,
                        "success": TAG_SUCCESS
                    }
                    tag = type_map.get((final_type or "").lower(), TAG_SUCCESS)
                log_tag(tag, final_msg)

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.stop()


class TerminalStep:
    """Context manager for tracking a unit of work with spinner and completion log."""
    def __init__(self, message: str, tag: str = "", final_msg: str | None = None, final_tag: str | None = None):
        self.message = message
        self.tag = tag
        self.final_msg = final_msg
        self.final_tag = final_tag
        self._spinner = TerminalSpinner(message, tag=tag)
        self._completed = False

    def update(self, new_message: str):
        self.message = new_message
        self._spinner.update_message(new_message)

    def complete(self, final_msg: str | None = None, tag: str | None = None, final_type: str | None = None):
        if not self._completed:
            self._completed = True
            msg = final_msg or self.final_msg
            t = tag or self.final_tag
            self._spinner.stop(final_msg=msg, final_tag=t, final_type=final_type)

    def __enter__(self):
        self._spinner.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if not self._completed:
            self._spinner.stop()


def terminal_step(
    message: str,
    tag: str = "",
    final_msg: str | None = None,
    final_tag: str | None = None
) -> TerminalStep:
    """Creates a step context manager animating '⣷' while executing."""
    return TerminalStep(message, tag=tag, final_msg=final_msg, final_tag=final_tag)
