"""
Environment & Hardware Auto-Detection Module
Detects Termux (Android), Cloud Containers (Docker, Railway, Render),
and standard Linux VPS to dynamically adapt runtime parameters.
"""

import os
import shutil
import logging
import subprocess
from pathlib import Path

logger = logging.getLogger("douyin.system.env")


def is_termux() -> bool:
    """Checks whether the application is running inside the Termux environment on Android."""
    if "TERMUX_VERSION" in os.environ:
        return True
    prefix = os.environ.get("PREFIX", "")
    if "com.termux" in prefix:
        return True
    return os.path.exists("/data/data/com.termux")


def is_container() -> bool:
    """Checks whether running inside a Docker or cloud container environment."""
    if os.path.exists("/.dockerenv"):
        return True
    container_env_vars = [
        "RAILWAY_ENVIRONMENT",
        "RENDER",
        "FLY_ALLOC_ID",
        "HEROKU_APP_ID",
        "KUBERNETES_SERVICE_HOST"
    ]
    return any(k in os.environ for k in container_env_vars)


def get_platform_name() -> str:
    """Returns a user-friendly identifier for the current runtime platform."""
    if is_termux():
        return "Android (Termux)"
    if is_container():
        return "Container (Cloud/Docker)"
    return "Linux Server / VPS"


def get_system_ram_mb() -> tuple[int, int]:
    """
    Returns (total_ram_mb, available_ram_mb).
    Safely reads /proc/meminfo or falls back to sensible defaults.
    """
    total_mb, avail_mb = 0, 0
    try:
        if os.path.exists("/proc/meminfo"):
            with open("/proc/meminfo", "r") as f:
                lines = dict(line.split(":", 1) for line in f if ":" in line)
            total_kb = int(lines.get("MemTotal", "0").split()[0])
            avail_kb = int(lines.get("MemAvailable", lines.get("MemFree", "0")).split()[0])
            total_mb = total_kb // 1024
            avail_mb = avail_kb // 1024
    except Exception as e:
        logger.debug(f"Could not read /proc/meminfo: {e}")

    # Fallback if meminfo not accessible
    if total_mb == 0:
        total_mb = 2048
        avail_mb = 1024

    return total_mb, avail_mb


def get_cpu_cores() -> int:
    """Returns number of CPU cores available."""
    return os.cpu_count() or 1


def get_recommended_workers() -> int:
    """
    Calculates safe worker pool size based on hardware limits.
    - Termux / Mobile: Strictly 1 worker to prevent Android OOM kills.
    - Low-RAM VPS / Container (<2GB RAM): 1 worker.
    - VPS (>=2GB RAM): 2 to 4 workers depending on CPU cores.
    """
    if is_termux():
        return 1

    total_mb, avail_mb = get_system_ram_mb()
    if avail_mb < 2048:
        return 1

    cores = get_cpu_cores()
    return min(4, max(2, cores // 2))


def can_use_browser() -> bool:
    """
    Determines if headless Playwright browser can and should be used.
    - Termux: Strictly FALSE (Termux operates completely browser-free).
    - Low RAM (<800MB available): FALSE (OOM protection).
    - Otherwise: TRUE if playwright is importable and browser executable is found.
    """
    if is_termux():
        return False

    _, avail_mb = get_system_ram_mb()
    if avail_mb < 800:
        logger.info("Skipping browser fallback: Low system memory (<800MB free).")
        return False

    try:
        import playwright
        channel, path = find_browser_executable()
        return bool(channel or path)
    except ImportError:
        return False


def find_browser_executable() -> tuple[str | None, str | None]:
    """
    Finds available system Chrome/Chromium executable.
    Returns (channel, executable_path).
    """
    if is_termux():
        return None, None

    for name in ["google-chrome", "google-chrome-stable"]:
        p = shutil.which(name)
        if p:
            return "chrome", p

    for name in ["chromium", "chromium-browser"]:
        p = shutil.which(name)
        if p:
            return None, p

    return None, None


def acquire_wake_lock():
    """Acquires Android CPU wake lock when running in Termux."""
    if is_termux() and shutil.which("termux-wake-lock"):
        try:
            subprocess.run(["termux-wake-lock"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            logger.info("Acquired Termux wake-lock.")
        except Exception:
            pass


def release_wake_lock():
    """Releases Android CPU wake lock when running in Termux."""
    if is_termux() and shutil.which("termux-wake-unlock"):
        try:
            subprocess.run(["termux-wake-unlock"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            logger.info("Released Termux wake-lock.")
        except Exception:
            pass
