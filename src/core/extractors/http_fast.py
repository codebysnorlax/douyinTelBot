"""
Tier 0: Direct Mobile API & High-Speed SSR Post Extractor
Fetches Douyin web / share payloads using lightweight HTTP requests with zero browser overhead.
Cookies are purely OPTIONAL: works with or without cookies.
"""

import logging
import requests
from typing import Any

from src.core import parser, cookies
from src.system.ui import log_http

logger = logging.getLogger("douyin.core.extractors.http_fast")

DEFAULT_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/128.0.0.0 Safari/537.36"
)
MOBILE_UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1"
)


def extract_from_detail(detail: dict, vid: str = "") -> dict | None:
    """Parses aweme_detail dictionary into standard video or album payload."""
    if not detail:
        return None

    vid = str(detail.get("aweme_id") or detail.get("awemeId") or vid)
    desc = detail.get("desc") or f"Douyin_{vid}"

    # 1. Photo album check
    images = detail.get("images") or []
    if images:
        img_urls = []
        for img in images:
            ul = img.get("urlList") or img.get("url_list") or []
            if ul:
                img_urls.append(ul[0])
        music = detail.get("music") or {}
        m_urls = music.get("playUrl", {}).get("urlList") or music.get("play_url", {}).get("url_list") or []
        first_img = images[0] if images else {}
        return {
            "type": "album",
            "id": vid,
            "title": desc,
            "image_urls": img_urls,
            "music_url": m_urls[0] if m_urls else None,
            "music_title": music.get("title") or "Douyin Audio",
            "music_author": music.get("author") or "Douyin",
            "width": first_img.get("width", 0),
            "height": first_img.get("height", 0),
        }

    # 2. Video stream check
    vid_obj = detail.get("video") or {}
    streams = []
    for b in vid_obj.get("bitRateList") or vid_obj.get("bit_rate") or []:
        br_val = b.get("bit_rate") or b.get("bitRate") or 0
        p_addr = b.get("play_addr") or b.get("playAddr") or []
        if isinstance(p_addr, list):
            for item in p_addr:
                if isinstance(item, dict) and item.get("src"):
                    streams.append((br_val, item["src"]))
        elif isinstance(p_addr, dict):
            for u in p_addr.get("url_list") or p_addr.get("urlList") or []:
                streams.append((br_val, u))

    p_addr = vid_obj.get("playAddr") or vid_obj.get("play_addr")
    if isinstance(p_addr, list):
        for item in p_addr:
            if isinstance(item, dict) and item.get("src"):
                streams.append((0, item["src"]))
    elif isinstance(p_addr, dict):
        for u in p_addr.get("url_list") or p_addr.get("urlList") or []:
            streams.append((0, u))

    if streams:
        streams.sort(key=lambda x: x[0], reverse=True)
        best_url = streams[0][1]
        duration_ms = vid_obj.get("duration", 0)
        return {
            "type": "video",
            "id": vid,
            "title": desc,
            "stream_url": best_url,
            "candidate_streams": [s[1] for s in streams],
            "width": vid_obj.get("width", 0),
            "height": vid_obj.get("height", 0),
            "duration": round(float(duration_ms) / 1000.0, 1) if duration_ms else 0.0,
        }

    return None


def extract_from_html(html_text: str, vid: str = "") -> dict | None:
    """Extracts post metadata directly from raw HTML."""
    detail = parser.parse_pace_f_aweme_detail(html_text)
    if detail:
        extracted = extract_from_detail(detail, vid)
        if extracted:
            return extracted
    return None


def extract_post_fast_http(vid: str, post_type: str = "video") -> dict | None:
    """
    Tier 0 Extraction:
    Performs fast HTTP fetches against Douyin desktop and mobile SSR endpoints.
    Cookies are attached if available, but NOT required.
    """
    available_cookies = cookies.get_available_cookies()
    s = requests.Session()
    if available_cookies:
        for c in available_cookies:
            s.cookies.set(c["name"], c["value"], domain=c.get("domain", ".douyin.com"))

    headers_desktop = {
        "User-Agent": DEFAULT_UA,
        "Referer": "https://www.douyin.com/",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    }
    headers_mobile = {
        "User-Agent": MOBILE_UA,
        "Referer": "https://www.iesdouyin.com/",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    }

    # 1. Desktop SSR URLs
    endpoints = ["note", "video"] if post_type == "note" else ["video", "note"]
    for ep in endpoints:
        url = f"https://www.douyin.com/{ep}/{vid}"
        try:
            log_http(f"GET {url} (Tier 0 Fast SSR analysis)")
            r = s.get(url, headers=headers_desktop, timeout=6)
            if r.status_code == 200 and len(r.text) > 5000:
                result = extract_from_html(r.text, vid)
                if result:
                    return result
        except Exception as e:
            logger.debug(f"Tier 0 desktop endpoint error for {url}: {e}")

    # 2. Mobile share SSR URLs
    for ep in endpoints:
        url = f"https://www.iesdouyin.com/share/{ep}/{vid}/"
        try:
            log_http(f"GET {url} (Tier 0 Mobile share analysis)")
            r = s.get(url, headers=headers_mobile, timeout=6)
            if r.status_code == 200 and len(r.text) > 3000:
                result = extract_from_html(r.text, vid)
                if result:
                    return result
        except Exception as e:
            logger.debug(f"Tier 0 mobile endpoint error for {url}: {e}")

    return None
