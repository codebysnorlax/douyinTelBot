"""
Storage & Path Resolution Module
Resolves platform-aware paths for downloads, databases, and configs
across Termux (/sdcard/Download), Containers (/data), and Linux VPS.
"""

import os
import logging
from pathlib import Path

from src.system.env import is_termux, is_container

logger = logging.getLogger("douyin.storage.paths")

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


def get_base_data_dir() -> Path:
    """Returns the persistent base directory for database and storage."""
    # 1. Explicit environment variable override
    env_dir = os.environ.get("DATA_DIR")
    if env_dir:
        p = Path(env_dir)
        p.mkdir(parents=True, exist_ok=True)
        return p

    # 2. Container persistent volume mount (/data)
    if is_container() and os.path.exists("/data") and os.access("/data", os.W_OK):
        return Path("/data")

    # 3. Default to project root directory
    return PROJECT_ROOT


def get_downloads_dir() -> Path:
    """Returns the target directory for downloaded videos and photo albums."""
    # 1. Explicit environment variable override
    env_dl = os.environ.get("DOWNLOAD_DIR")
    if env_dl:
        p = Path(env_dl)
        p.mkdir(parents=True, exist_ok=True)
        return p

    # 2. Termux on Android: Prefer external shared storage if accessible
    if is_termux():
        sdcard_dl = Path("/sdcard/Download")
        try:
            if sdcard_dl.exists() and os.access(str(sdcard_dl), os.W_OK):
                return sdcard_dl
        except PermissionError:
            pass

        termux_dl = Path.home() / "storage" / "downloads"
        try:
            if termux_dl.exists() and os.access(str(termux_dl), os.W_OK):
                return termux_dl
        except PermissionError:
            pass

    # 3. Standard fallback: local 'downloads' folder inside base data dir
    local_dl = get_base_data_dir() / "downloads"
    local_dl.mkdir(parents=True, exist_ok=True)
    return local_dl


def get_db_path() -> Path:
    """Returns the absolute path to the SQLite database file."""
    return get_base_data_dir() / "douyin_bot.db"


def get_errors_db_path() -> Path:
    """Returns the absolute path to the separate SQLite error database."""
    env_err = os.environ.get("ERRORS_DB_PATH")
    if env_err:
        p = Path(env_err)
        p.parent.mkdir(parents=True, exist_ok=True)
        return p
    return get_base_data_dir() / "errors.db"


def get_config_path() -> Path:
    """Returns the absolute path to the config.json file."""
    # Check current working dir first, then base data dir
    if Path("config.json").exists():
        return Path("config.json").resolve()
    return get_base_data_dir() / "config.json"


def get_cookies_path() -> Path:
    """Returns the path to the cookies.txt file if present."""
    cand1 = Path("cookies.txt").resolve()
    if cand1.exists():
        return cand1
    cand2 = PROJECT_ROOT / "cookies.txt"
    if cand2.exists():
        return cand2
    return get_base_data_dir() / "cookies.txt"


def cleanup_temp_file(file_path: str | Path | None) -> bool:
    """Safely deletes a local temporary file if it exists."""
    if not file_path:
        return False
    try:
        p = Path(file_path)
        if p.exists() and p.is_file():
            p.unlink()
            return True
    except Exception as e:
        logger.debug(f"Failed to delete temp file {file_path}: {e}")
    return False

