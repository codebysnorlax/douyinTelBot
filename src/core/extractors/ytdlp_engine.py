"""
Tier 1: Native yt-dlp Extractor Engine
Extracts video and media stream information directly using yt-dlp without launching any browser.
Consumes minimal memory (~50MB) and works consistently on Termux, Docker, and Linux VPS.
"""

import logging
from typing import Any

from src.core import cookies
from src.storage import paths
from src.system.ui import log_fetch

logger = logging.getLogger("douyin.core.extractors.ytdlp")


def extract_post_ytdlp(url: str, vid: str = "") -> dict | None:
    """
    Tier 1 Extraction:
    Utilizes yt-dlp's native extractor to resolve direct Douyin stream URLs.
    Zero browser overhead, resilient to standard web layout changes.
    """
    try:
        import yt_dlp
    except ImportError:
        logger.warning("yt-dlp library is not installed in the environment.")
        return None

    log_fetch(f"Invoking Tier 1 (yt-dlp engine) for target: {url}")

    ydl_opts: dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "extract_flat": False,
        "noplaylist": True,
        "socket_timeout": 10,
    }

    # Attach cookies if available
    cookie_path = paths.get_cookies_path()
    if cookie_path.exists():
        ydl_opts["cookiefile"] = str(cookie_path)

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            if not info:
                return None

            # Handle playlists or multi-item entries
            if "entries" in info:
                entries = [e for e in info["entries"] if e]
                if not entries:
                    return None
                info = entries[0]

            resolved_id = str(info.get("id") or vid)
            title = info.get("title") or info.get("description") or f"Douyin_{resolved_id}"

            # Check if this is a slideshow / image note
            thumbnails = info.get("thumbnails") or []
            is_slideshow = (
                info.get("ext") in ("jpg", "png", "webp") or
                "slideshow" in str(info.get("extractor_key", "")).lower() or
                (not info.get("url") and not info.get("formats") and thumbnails)
            )

            if is_slideshow and thumbnails:
                image_urls = [t["url"] for t in thumbnails if t.get("url")]
                return {
                    "type": "album",
                    "id": resolved_id,
                    "title": title,
                    "image_urls": image_urls,
                    "music_url": None,
                    "music_title": "Douyin Audio",
                    "music_author": "Douyin",
                    "width": info.get("width", 0),
                    "height": info.get("height", 0),
                }

            # Regular video stream: find best quality stream URL
            stream_url = None
            best_br = 0
            formats = info.get("formats") or []
            for f in formats:
                f_url = f.get("url")
                if not f_url:
                    continue
                vcodec = f.get("vcodec", "")
                if vcodec == "none":
                    continue  # skip audio only
                tbr = f.get("tbr") or f.get("abr") or 0
                if tbr >= best_br or not stream_url:
                    best_br = tbr
                    stream_url = f_url

            if not stream_url:
                stream_url = info.get("url")

            if not stream_url:
                return None

            return {
                "type": "video",
                "id": resolved_id,
                "title": title,
                "stream_url": stream_url,
                "candidate_streams": [stream_url],
                "width": info.get("width", 0),
                "height": info.get("height", 0),
                "duration": round(float(info.get("duration", 0)), 1) if info.get("duration") else 0.0,
            }

    except Exception as e:
        logger.debug(f"yt-dlp extraction failed for {url}: {e}")
        return None
