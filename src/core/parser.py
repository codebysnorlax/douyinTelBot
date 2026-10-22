"""
Douyin URL, ID & HTML Parser Module
Handles link extraction, HTTP redirect resolution for shortlinks,
and decoding of Next.js RSC / Pace_f data payloads.
"""

import re
import json
import logging
import requests
from urllib.parse import urlparse

logger = logging.getLogger("douyin.core.parser")

MOBILE_UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1"
)

_resolver_session = requests.Session()
_adapter = requests.adapters.HTTPAdapter(pool_connections=10, pool_maxsize=20, max_retries=1)
_resolver_session.mount("https://", _adapter)
_resolver_session.mount("http://", _adapter)


def extract_url(text: str) -> str | None:
    """Extracts a Douyin, iesdouyin, or tiktok share URL from arbitrary text."""
    if not text:
        return None
    pattern = r'https?://(?:[a-zA-Z0-9.-]+\.)?(?:douyin|iesdouyin|tiktok)\.com/[A-Za-z0-9_./?=&#%+-]+'
    match = re.search(pattern, text)
    return match.group(0) if match else None


def resolve_post_info(url: str) -> tuple[str | None, str]:
    """
    Extracts post ID and determines content type ('video' or 'note').
    Returns (post_id, content_type).
    """
    # 1. Direct path check for /video/<id> or /note/<id>
    m = re.search(r'/(video|note)/([0-9]{15,21})', url)
    if m:
        return m.group(2), m.group(1)

    # 2. Check path digits before query parameters
    try:
        path = urlparse(url).path
        m = re.search(r'[0-9]{15,21}', path)
        if m:
            c_type = "note" if "/note" in path else "video"
            return m.group(0), c_type
    except Exception:
        pass

    # 3. Follow redirect with mobile UA and allow_redirects=False for instant 302 location check
    headers = {"User-Agent": MOBILE_UA}
    try:
        resp = _resolver_session.get(url, headers=headers, allow_redirects=False, timeout=5)
        loc = resp.headers.get("Location", "")
        if loc:
            c_type = "note" if "/note" in loc else "video"
            m = re.search(r'[0-9]{15,21}', loc)
            if m:
                return m.group(0), c_type
        if resp.status_code == 200:
            final_url = resp.url
            c_type = "note" if "/note" in final_url else "video"
            m = re.search(r'[0-9]{15,21}', final_url)
            if m:
                return m.group(0), c_type
    except Exception as e:
        logger.debug(f"Redirect check error for {url}: {e}")

    # 4. Fallback to GET with redirects allowed
    try:
        resp = _resolver_session.get(url, headers=headers, allow_redirects=True, timeout=6, stream=True)
        final_url = resp.url
        c_type = "note" if "/note" in final_url else "video"
        m = re.search(r'[0-9]{15,21}', final_url)
        if m:
            return m.group(0), c_type
    except Exception as e:
        logger.debug(f"GET redirect error for {url}: {e}")

    m = re.search(r'[0-9]{15,21}', url)
    if m:
        return m.group(0), "video"

    return None, "video"


def resolve_video_id(url: str) -> str | None:
    """Resolves post ID from direct URL or follows redirects for short links."""
    vid, _ = resolve_post_info(url)
    return vid


def decode_pace_str(raw: str) -> str:
    """Properly decodes Next.js RSC unicode escape sequences to a UTF-8 string."""
    try:
        return raw.encode("utf-8").decode("unicode-escape").encode("latin-1").decode("utf-8")
    except Exception:
        try:
            return bytes(raw, "utf-8").decode("unicode-escape")
        except Exception:
            return raw


def parse_pace_f_aweme_detail(html_text: str) -> dict | None:
    """Parses aweme_detail object from Douyin SSR HTML self.__pace_f push payloads."""
    matches = re.finditer(r'self\.__pace_f\.push\(\[\d+,\s*\"(.*)\"\]\)', html_text)
    for m in matches:
        raw = m.group(1)
        unescaped = decode_pace_str(raw)
        idx = unescaped.find('{"awemeId"')
        if idx == -1:
            continue
        try:
            decoder = json.JSONDecoder()
            obj, _ = decoder.raw_decode(unescaped[idx:])
            aweme = obj.get("aweme") or {}
            detail = aweme.get("detail") or aweme.get("awemeDetail") or aweme.get("aweme_detail") or aweme
            if detail:
                return detail
        except Exception:
            pass

    # Alternative fallback: check RENDER_DATA or _ROUTER_DATA JSON script tags
    router_matches = re.finditer(r'window\._ROUTER_DATA\s*=\s*(\{.*?\})\s*;?\s*</script>', html_text, re.DOTALL)
    for rm in router_matches:
        try:
            rdata = json.loads(rm.group(1))
            loader = rdata.get("loaderData", {})
            for page_key, pdata in loader.items():
                if isinstance(pdata, dict) and pdata.get("itemId"):
                    return {"awemeId": pdata["itemId"], "desc": f"Douyin_{pdata['itemId']}"}
        except Exception:
            pass

    r_matches = re.finditer(r'<script id="RENDER_DATA" type="application/json">([^<]+)</script>', html_text)
    for rm in r_matches:
        try:
            from urllib.parse import unquote
            data = json.loads(unquote(rm.group(1)))
            for k, v in data.items():
                if isinstance(v, dict) and "aweme" in v:
                    return v["aweme"].get("detail") or v["aweme"]
        except Exception:
            pass

    return None


def is_video_url(url: str) -> bool:
    """Checks if a URL points to a playable Douyin video CDN stream."""
    if not url:
        return False
    cdn_indicators = [
        "aweme.snssdk.com",
        "douyinvod.com",
        "byteeffectser.com",
        "zjcdn",
        "video_id=",
        "video/tos/"
    ]
    is_cdn = any(ind in url for ind in cdn_indicators)
    is_media = any(ext in url.lower() for ext in [".mp4", ".m4a", ".mp3", "video"])
    return is_cdn or is_media


def get_bitrate(url: str) -> int:
    """Extracts bitrate integer from stream URL parameters if present."""
    m = re.search(r'[?&]br=([0-9]+)', url)
    return int(m.group(1)) if m else 0
