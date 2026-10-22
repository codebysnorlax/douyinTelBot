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


def _extract_streams_from_video_obj(vid_obj: dict) -> list[tuple[int, str]]:
    """Helper to extract bitrate-sorted stream URLs from a Douyin video object."""
    streams = []
    if not isinstance(vid_obj, dict):
        return streams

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

    streams.sort(key=lambda x: x[0], reverse=True)
    return streams


def extract_from_detail(detail: dict, vid: str = "") -> dict | None:
    """Parses aweme_detail dictionary into standard video, album, or multi-video payload."""
    if not detail:
        return None

    vid = str(detail.get("aweme_id") or detail.get("awemeId") or vid)
    desc = detail.get("desc") or f"Douyin_{vid}"

    # 1. Photo album and Live Photo check
    images = detail.get("images") or []
    if images:
        img_urls = []
        live_video_urls = []
        for img in images:
            ul = img.get("urlList") or img.get("url_list") or []
            if ul:
                img_urls.append(ul[0])
            v_obj = img.get("video")
            if isinstance(v_obj, dict):
                v_streams = _extract_streams_from_video_obj(v_obj)
                if v_streams:
                    live_video_urls.append(v_streams[0][1])

        music = detail.get("music") or {}
        m_urls = music.get("playUrl", {}).get("urlList") or music.get("play_url", {}).get("url_list") or []
        first_img = images[0] if images else {}

        # If individual live video clips are present, return multi_video so clips are delivered 1 by 1 + audio
        if live_video_urls:
            return {
                "type": "multi_video",
                "id": vid,
                "title": desc,
                "video_urls": live_video_urls,
                "image_urls": img_urls,
                "music_url": m_urls[0] if m_urls else None,
                "music_title": music.get("title") or "Douyin Audio",
                "music_author": music.get("author") or "Douyin",
                "width": first_img.get("width", 0),
                "height": first_img.get("height", 0),
            }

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
    streams = _extract_streams_from_video_obj(vid_obj)

    if streams:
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


def fetch_signed_aweme_detail(vid: str) -> dict | None:
    """Fetches post detail directly from /aweme/v1/web/aweme/detail/ using native signing."""
    try:
        from src.core import signing
        available_cookies = cookies.get_available_cookies()
        cookie_dict = {c["name"]: c["value"] for c in available_cookies}
        uifid = signing.pick_uifid(cookie_dict) or "0a839c9c63c7e3f07e03443571e24a9052b8929df651315ff9a47968becbfc2e"
        ua = DEFAULT_UA
        ab = signing.ABogus(user_agent=ua)
        pairs = [
            ("device_platform", "webapp"),
            ("aid", "6383"),
            ("channel", "channel_pc_web"),
            ("aweme_id", str(vid)),
            ("update_version_code", "170400"),
            ("pc_client_type", "1"),
            ("version_code", "190500"),
            ("version_name", "19.5.0"),
            ("cookie_enabled", "true"),
            ("screen_width", "1920"),
            ("screen_height", "1080"),
            ("browser_language", "zh-CN"),
            ("browser_platform", "Win32"),
            ("browser_name", "Chrome"),
            ("browser_version", "130.0.0.0"),
            ("browser_online", "true"),
            ("engine_name", "Blink"),
            ("engine_version", "130.0.0.0"),
            ("os_name", "Windows"),
            ("os_version", "10"),
            ("cpu_core_num", "8"),
            ("device_memory", "8"),
            ("platform", "PC"),
            ("downlink", "10"),
            ("effective_type", "4g"),
            ("round_trip_time", "0"),
        ]
        query_for_ab = signing.encode_pairs(pairs)
        a_bogus = ab.get_value(query_for_ab)
        pairs.append(("a_bogus", a_bogus))

        final_query, sig, sign_headers = signing.sign(pairs, uifid=uifid)
        cookie_header = "; ".join([f"{k}={v}" for k, v in cookie_dict.items()])
        headers = {
            "User-Agent": ua,
            "Referer": "https://www.douyin.com/",
            "Accept": "application/json, text/plain, */*",
            "Cookie": cookie_header,
            **sign_headers,
        }
        url = f"https://www.douyin.com/aweme/v1/web/aweme/detail/?{final_query}"
        log_http(f"GET {url[:60]}... (Tier 0 Signed Web API)")
        r = requests.get(url, headers=headers, timeout=6)
        if r.status_code == 200:
            data = r.json()
            det = data.get("aweme_detail")
            if det:
                return extract_from_detail(det, vid)
    except Exception as e:
        logger.debug(f"fetch_signed_aweme_detail error for {vid}: {e}")
    return None


def extract_post_fast_http(vid: str, post_type: str = "video") -> dict | None:
    """
    Tier 0 Extraction:
    Performs fast HTTP fetches against Douyin desktop and mobile SSR endpoints,
    falling back to signed Web API endpoints without launching any browser.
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

    # 2. Signed Native Web API
    try:
        signed_res = fetch_signed_aweme_detail(vid)
        if signed_res:
            return signed_res
    except Exception as e:
        logger.debug(f"Tier 0 signed API error for {vid}: {e}")

    # 3. Mobile share SSR URLs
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
