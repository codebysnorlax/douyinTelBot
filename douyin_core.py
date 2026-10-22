"""
Douyin Core Downloader Module
Optimized for mobile / Termux / server environments as well as desktop Linux.
"""

import os
import re
import sys
import time
import shutil
import json
import logging
import subprocess
from pathlib import Path
from urllib.parse import urlparse

import requests

logger = logging.getLogger("douyin_core")

# Common mobile & desktop user agents
DEFAULT_UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
HEADERS_EXTRA = {
    "sec-ch-ua": '"Chromium";v="128", "Not;A=Brand";v="24", "Google Chrome";v="128"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"Linux"',
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

from terminal_ui import log_browser, log_http, log_download, log_info


def is_termux() -> bool:
    """Check if currently running inside Termux environment."""
    return "TERMUX_VERSION" in os.environ or os.path.exists("/data/data/com.termux")


def get_default_download_dir() -> Path:
    """Get the appropriate download directory (Termux storage if available)."""
    if is_termux():
        # Prefer Android Downloads folder if storage permission granted
        sdcard_dl = Path("/sdcard/Download")
        if sdcard_dl.exists() and os.access(str(sdcard_dl), os.W_OK):
            return sdcard_dl
        termux_dl = Path.home() / "storage" / "downloads"
        if termux_dl.exists() and os.access(str(termux_dl), os.W_OK):
            return termux_dl

    # Fallback to local 'downloads' folder or current directory
    local_dl = Path.cwd() / "downloads"
    local_dl.mkdir(parents=True, exist_ok=True)
    return local_dl


def extract_url(text: str) -> str | None:
    """Extract a Douyin or iesdouyin share URL from arbitrary text."""
    pattern = r'https?://(?:[a-zA-Z0-9.-]+\.)?(?:douyin|iesdouyin|tiktok)\.com/[A-Za-z0-9_./?=&#%+-]+'
    match = re.search(pattern, text)
    return match.group(0) if match else None


def resolve_post_info(url: str) -> tuple[str | None, str]:
    """
    Extracts post ID and determines content type ('video' or 'note').
    Returns (post_id, content_type).
    """
    # 1. Check explicit URL path pattern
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

    # Follow redirect with mobile UA and allow_redirects=False for instant 302 location check
    headers = {
        "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1",
    }
    try:
        resp = requests.get(url, headers=headers, allow_redirects=False, timeout=6)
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
        logger.warning(f"Error resolving redirect for {url}: {e}")

    # Fallback to GET with redirects allowed
    try:
        resp = requests.get(url, headers=headers, allow_redirects=True, timeout=8, stream=True)
        final_url = resp.url
        c_type = "note" if "/note" in final_url else "video"
        m = re.search(r'[0-9]{15,21}', final_url)
        if m:
            return m.group(0), c_type
    except Exception as e:
        logger.warning(f"Error resolving GET redirect for {url}: {e}")

    m = re.search(r'[0-9]{15,21}', url)
    if m:
        return m.group(0), "video"

    return None, "video"


def resolve_video_id(url: str) -> str | None:
    """Extract video ID directly from URL or resolve short URL via HTTP redirect."""
    vid, _ = resolve_post_info(url)
    return vid


def decode_pace_str(raw: str) -> str:
    """Properly decodes Next.js RSC unicode escape sequences to UTF-8 string."""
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
            detail = aweme.get("detail") or obj.get("detail") or {}
            if detail:
                return detail
        except Exception:
            pass
    return None


def extract_post_fast_http(vid: str, post_type: str = "video") -> dict | None:
    """
    Tier 1: High-Speed Direct HTTP Post Extractor.
    Fetches Douyin SSR page via lightweight HTTP request and parses video/album payload.
    Takes 1-3 seconds and requires zero browser overhead.
    """
    cookies = get_available_cookies()
    if not cookies:
        return None

    s = requests.Session()
    for c in cookies:
        s.cookies.set(c["name"], c["value"], domain=c.get("domain", ".douyin.com"))

    headers = {
        "User-Agent": DEFAULT_UA,
        "Referer": "https://www.douyin.com/",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    }
    endpoints = ["note", "video"] if post_type == "note" else ["video", "note"]
    for ep in endpoints:
        url = f"https://www.douyin.com/{ep}/{vid}"
        try:
            log_http(f"GET {url} (Fast-path HTTP analysis)")
            r = s.get(url, headers=headers, timeout=6)
            if r.status_code != 200 or len(r.text) < 10000:
                continue

            detail = parse_pace_f_aweme_detail(r.text)
            if not detail:
                continue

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
                return {
                    "type": "video",
                    "id": vid,
                    "title": desc,
                    "stream_url": best_url,
                    "candidate_streams": [s[1] for s in streams],
                    "width": vid_obj.get("width", 0),
                    "height": vid_obj.get("height", 0),
                    "duration": round(float(vid_obj.get("duration", 0)) / 1000.0, 1) if vid_obj.get("duration") else 0.0,
                }
        except Exception as e:
            logger.debug(f"HTTP fast extraction attempt for {url} failed: {e}")

    return None



def get_available_cookies() -> list[dict]:
    """
    Load Douyin cookies from:
    1. Local cookies.txt (Netscape format)
    2. DOUYIN_COOKIE environment variable (name=val; name2=val2 string)
    3. Chrome desktop profile (if available on Linux/Mac/Windows)
    """
    cookies = []

    # 1. Environment variable DOUYIN_COOKIE
    env_cookie = os.environ.get("DOUYIN_COOKIE")
    if env_cookie:
        for item in env_cookie.split(";"):
            item = item.strip()
            if "=" in item:
                k, v = item.split("=", 1)
                cookies.append({
                    "name": k.strip(),
                    "value": v.strip(),
                    "domain": ".douyin.com",
                    "path": "/",
                    "expires": int(time.time() + 86400 * 365),
                    "secure": True
                })
        if cookies:
            return cookies

    # 2. Local cookies.txt (check working directory and script directory)
    for cookie_file in [Path("cookies.txt"), Path(__file__).resolve().parent / "cookies.txt"]:
        if cookie_file.exists():
            try:
                with open(cookie_file, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line or line.startswith("#"):
                            continue
                        parts = line.split("\t")
                        if len(parts) >= 7 and "douyin" in parts[0]:
                            cookies.append({
                                "domain": parts[0],
                                "path": parts[2],
                                "secure": parts[3].upper() == "TRUE",
                                "expires": int(time.time() + 86400 * 365),
                                "name": parts[5],
                                "value": parts[6]
                            })
                if cookies:
                    return cookies
            except Exception as e:
                logger.warning(f"Failed to read {cookie_file}: {e}")

    # 3. System Google Chrome profile extraction (Desktop only)
    if not is_termux():
        try:
            import yt_dlp.cookies
            raw = yt_dlp.cookies.extract_cookies_from_browser('chrome')
            for c in raw:
                if 'douyin' in c.domain:
                    cookies.append({
                        'name': c.name,
                        'value': c.value,
                        'domain': c.domain,
                        'path': c.path or '/',
                        'expires': int(time.time() + 86400 * 365),
                        'secure': bool(c.secure)
                    })
        except Exception:
            pass

    return cookies


def find_browser_executable() -> tuple[str | None, str | None]:
    """
    Locates the best Chromium/Chrome executable on the current system.
    Returns (channel, executable_path).
    """
    # Check Termux specific paths
    prefix = os.environ.get("PREFIX", "/data/data/com.termux/files/usr")
    for cand in [
        f"{prefix}/bin/chromium",
        f"{prefix}/bin/chromium-browser",
        "/data/data/com.termux/files/usr/bin/chromium",
        "/data/data/com.termux/files/usr/bin/chromium-browser",
    ]:
        if os.path.exists(cand) and os.access(cand, os.X_OK):
            return (None, cand)

    # Standard binaries in PATH
    for name in ["google-chrome", "google-chrome-stable"]:
        p = shutil.which(name)
        if p:
            return ("chrome", p)

    for name in ["chromium", "chromium-browser"]:
        p = shutil.which(name)
        if p:
            return (None, p)

    return (None, None)


def is_video_url(url: str) -> bool:
    """Filter candidate CDN video stream URLs."""
    u = url.lower()
    if "mime_type=audio" in u or "/audio/tos/" in u or "/audio/" in u:
        return False
    if any(ext in u for ext in [".css", ".js", ".png", ".jpg", ".jpeg", ".webp", ".html", ".svg", ".ico"]):
        return False
    if "mime_type=video_mp4" in u or "mime_type=video" in u:
        return True
    if any(cdn in u for cdn in ["douyinvod.com", "zjcdn.com", "bytegoofy.com", "volces.com"]):
        if any(keyword in u for keyword in ["video", ".mp4", "tos-cn-v", "tos-cn-ve", "vod"]):
            return True
    return False


def get_bitrate(url: str) -> int:
    m = re.search(r'br=(\d+)', url)
    return int(m.group(1)) if m else 0


def extract_media_info(filepath: Path | str) -> dict:
    """Uses ffprobe to extract video technical specifications (quality, codec, format, bitrate, dimensions, duration)."""
    info = {
        "width": 0,
        "height": 0,
        "duration": 0.0,
        "quality": "HD",
        "codec": "H264/AAC",
        "format": "MP4",
        "bitrate": 0
    }
    p = Path(filepath)
    if not p.exists() or p.stat().st_size == 0:
        return info

    try:
        cmd = [
            "ffprobe", "-v", "quiet",
            "-print_format", "json",
            "-show_format", "-show_streams",
            str(p)
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10)
        if res.returncode == 0:
            data = json.loads(res.stdout.decode("utf-8"))
            fmt = data.get("format", {})
            try:
                info["duration"] = round(float(fmt.get("duration", 0)), 1)
            except Exception:
                pass
            try:
                info["bitrate"] = int(fmt.get("bit_rate", 0)) // 1000
            except Exception:
                pass

            v_codec_name = "H264"
            a_codec_name = "AAC"
            for stream in data.get("streams", []):
                ctype = stream.get("codec_type")
                if ctype == "video" and not info["width"]:
                    w = int(stream.get("width", 0))
                    h = int(stream.get("height", 0))
                    info["width"] = w
                    info["height"] = h
                    v_codec_name = stream.get("codec_name", "h264").upper()
                    
                    min_dim = min(w, h) if (w > 0 and h > 0) else max(w, h)
                    if min_dim >= 2160:
                        info["quality"] = f"4K UHD ({w}x{h})"
                    elif min_dim >= 1440:
                        info["quality"] = f"2K QHD ({w}x{h})"
                    elif min_dim >= 1080:
                        info["quality"] = f"1080p FHD ({w}x{h})"
                    elif min_dim >= 720:
                        info["quality"] = f"720p HD ({w}x{h})"
                    elif w > 0 and h > 0:
                        info["quality"] = f"{w}x{h} SD"
                elif ctype == "audio":
                    a_codec_name = stream.get("codec_name", "aac").upper()

            info["codec"] = f"{v_codec_name}/{a_codec_name}"
    except Exception as e:
        logger.warning(f"ffprobe media analysis notice: {e}")

    return info


def extract_post_via_browser(vid: str, post_type: str) -> dict:
    """
    Tier 2: Optimized Headless Chromium Post Extractor with route blocking & early script evaluation.
    Used when direct HTTP extraction misses or anti-bot challenge is presented.
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise RuntimeError(
            "Playwright browser engine is missing in this environment. In Termux, run:\n"
            "pkg install -y x11-repo chromium nodejs python-greenlet procps && pip install termux-playwright && termux-playwright-install"
        )

    channel, exec_path = find_browser_executable()
    launch_args = [
        "--no-sandbox",
        "--disable-setuid-sandbox",
        "--disable-blink-features=AutomationControlled",
        "--disable-infobars",
    ]
    if is_termux():
        launch_args.extend([
            "--disable-dev-shm-usage",
            "--disable-gpu",
            "--disable-software-rasterizer",
            "--js-flags=--max-old-space-size=256",
        ])

    launch_kwargs = {"headless": True, "args": launch_args}
    if channel:
        launch_kwargs["channel"] = channel
    elif exec_path:
        launch_kwargs["executable_path"] = exec_path

    found_urls = set()
    video_metadata = {"title": None}
    extracted_post = None

    def on_response(response):
        nonlocal extracted_post
        try:
            u = response.url
            if is_video_url(u):
                found_urls.add(u)
            elif "aweme/v1/web/aweme/detail" in u:
                try:
                    data = response.json()
                    detail = data.get("aweme_detail", {})
                    if detail:
                        video_metadata["title"] = detail.get("desc")
                        api_images = detail.get("images") or []
                        if api_images and not extracted_post:
                            img_urls = []
                            for img in api_images:
                                ul = img.get("urlList") or img.get("url_list") or []
                                if ul:
                                    img_urls.append(ul[0])
                            music = detail.get("music") or {}
                            m_urls = music.get("playUrl", {}).get("urlList") or music.get("play_url", {}).get("url_list") or []
                            extracted_post = {
                                "type": "album",
                                "id": vid,
                                "title": detail.get("desc") or f"Douyin_{vid}",
                                "image_urls": img_urls,
                                "music_url": m_urls[0] if m_urls else None,
                                "music_title": music.get("title") or "Douyin Audio",
                                "music_author": music.get("author") or "Douyin",
                                "width": api_images[0].get("width", 0) if api_images else 0,
                                "height": api_images[0].get("height", 0) if api_images else 0,
                            }
                        vid_obj = detail.get("video", {})
                        for addr in vid_obj.get("play_addr", {}).get("url_list", []):
                            if is_video_url(addr):
                                found_urls.add(addr)
                        for br_item in vid_obj.get("bit_rate", []):
                            for addr in br_item.get("play_addr", {}).get("url_list", []):
                                if is_video_url(addr):
                                    found_urls.add(addr)
                except Exception:
                    pass
        except Exception:
            pass

    log_browser(f"Launching headless Chromium (channel={channel or 'bundled'}, headless=True) for post: {vid} (type={post_type})")
    with sync_playwright() as p:
        browser = p.chromium.launch(**launch_kwargs)
        context = browser.new_context(
            user_agent=DEFAULT_UA,
            viewport={"width": 1280, "height": 800},
            locale="zh-CN",
            extra_http_headers=HEADERS_EXTRA
        )
        context.add_init_script("Object.defineProperty(navigator, 'webdriver', { get: () => undefined });")

        cookies = get_available_cookies()
        if cookies:
            try:
                context.add_cookies(cookies)
                log_browser(f"Injected {len(cookies)} Douyin session cookies into browser context")
            except Exception as e:
                logger.warning(f"Failed to inject cookies: {e}")

        page = context.new_page()

        # Route blocking: Abort heavy static assets and tracking scripts to optimize speed and RAM
        def on_route(route):
            rt = route.request.resource_type
            u = route.request.url.lower()
            if is_video_url(u):
                found_urls.add(route.request.url)
                try:
                    route.abort()
                except Exception:
                    pass
                return
            if rt in ("image", "font", "stylesheet", "media"):
                try:
                    route.abort()
                except Exception:
                    pass
                return
            if any(h in u for h in ("slardar", "zijieapi", "ibytedapm", "analytics", "mcs.snssdk")):
                try:
                    route.abort()
                except Exception:
                    pass
                return
            try:
                route.continue_()
            except Exception:
                pass

        page.route("**/*", on_route)
        page.on("response", on_response)
        page.on("request", lambda req: found_urls.add(req.url) if is_video_url(req.url) else None)

        endpoint_type = "note" if post_type == "note" else "video"
        target_url = f"https://www.douyin.com/{endpoint_type}/{vid}"
        try:
            log_browser(f"Navigating to Douyin endpoint: {target_url}")
            page.goto(target_url, wait_until="domcontentloaded", timeout=12000)

            # Evaluate script payload immediately
            try:
                html_content = page.content()
                detail = parse_pace_f_aweme_detail(html_content)
                if detail:
                    video_metadata["title"] = detail.get("desc")
                    images = detail.get("images") or []
                    if images and not extracted_post:
                        img_urls = [u for img in images for u in (img.get("urlList") or img.get("url_list") or []) if u]
                        music = detail.get("music") or {}
                        m_urls = music.get("playUrl", {}).get("urlList") or music.get("play_url", {}).get("url_list") or []
                        extracted_post = {
                            "type": "album",
                            "id": vid,
                            "title": detail.get("desc") or f"Douyin_{vid}",
                            "image_urls": img_urls,
                            "music_url": m_urls[0] if m_urls else None,
                            "music_title": music.get("title") or "Douyin Audio",
                            "music_author": music.get("author") or "Douyin",
                            "width": images[0].get("width", 0) if images else 0,
                            "height": images[0].get("height", 0) if images else 0,
                        }
                    vid_obj = detail.get("video") or {}
                    for b in vid_obj.get("bitRateList") or vid_obj.get("bit_rate") or []:
                        p_addr = b.get("play_addr") or b.get("playAddr") or []
                        if isinstance(p_addr, list):
                            for item in p_addr:
                                if isinstance(item, dict) and item.get("src") and is_video_url(item["src"]):
                                    found_urls.add(item["src"])
                        elif isinstance(p_addr, dict):
                            for u in p_addr.get("url_list") or p_addr.get("urlList") or []:
                                if is_video_url(u):
                                    found_urls.add(u)
            except Exception as e:
                logger.debug(f"Page script inspection notice: {e}")

            # Quick polling loop (max 4-5s)
            start_wait = time.time()
            max_wait = 4 if post_type == "note" else 5
            while time.time() - start_wait < max_wait:
                if (found_urls and post_type != "note") or extracted_post:
                    break
                page.wait_for_timeout(300)

            # Secondary fallback: If started as video but no stream found, quickly test /note/ endpoint
            if not found_urls and not extracted_post and post_type != "note":
                try:
                    note_url = f"https://www.douyin.com/note/{vid}"
                    log_browser(f"Video stream not found. Checking note endpoint: {note_url}")
                    page.goto(note_url, wait_until="domcontentloaded", timeout=8000)
                    html_content = page.content()
                    detail = parse_pace_f_aweme_detail(html_content)
                    if detail:
                        video_metadata["title"] = detail.get("desc")
                        images = detail.get("images") or []
                        if images and not extracted_post:
                            img_urls = [u for img in images for u in (img.get("urlList") or img.get("url_list") or []) if u]
                            music = detail.get("music") or {}
                            m_urls = music.get("playUrl", {}).get("urlList") or music.get("play_url", {}).get("url_list") or []
                            extracted_post = {
                                "type": "album",
                                "id": vid,
                                "title": detail.get("desc") or f"Douyin_{vid}",
                                "image_urls": img_urls,
                                "music_url": m_urls[0] if m_urls else None,
                                "music_title": music.get("title") or "Douyin Audio",
                                "music_author": music.get("author") or "Douyin",
                                "width": images[0].get("width", 0) if images else 0,
                                "height": images[0].get("height", 0) if images else 0,
                            }
                        vid_obj = detail.get("video") or {}
                        for b in vid_obj.get("bitRateList") or vid_obj.get("bit_rate") or []:
                            p_addr = b.get("play_addr") or b.get("playAddr") or []
                            if isinstance(p_addr, list):
                                for item in p_addr:
                                    if isinstance(item, dict) and item.get("src") and is_video_url(item["src"]):
                                        found_urls.add(item["src"])
                except Exception as e:
                    logger.warning(f"Note fallback navigation notice: {e}")

            try:
                p_title = page.title()
                if p_title and not video_metadata.get("title"):
                    p_title = re.sub(r"\s*[-|_]\s*抖音.*$", "", p_title).strip()
                    if p_title:
                        video_metadata["title"] = p_title
            except Exception:
                pass

        except Exception as e:
            logger.warning(f"Playwright navigation notice: {e}")
        finally:
            browser.close()

    if extracted_post:
        return extracted_post

    if not found_urls:
        raise RuntimeError("No downloadable video stream or photo album found for this Douyin post.")

    best_stream = sorted(list(found_urls), key=get_bitrate, reverse=True)[0]
    return {
        "type": "video",
        "id": vid,
        "title": video_metadata.get("title") or f"Douyin_{vid}",
        "stream_url": best_stream,
        "candidate_streams": list(found_urls),
    }


def download_douyin(url_or_text: str, output_path: str | Path | None = None, progress_hook=None) -> dict:
    """
    Extracts and downloads a Douyin video or photo album.
    Employs Tier 1 Fast HTTP extraction first (1-3s), falling back to Tier 2 Headless Browser if required.
    """
    url = extract_url(url_or_text)
    if not url:
        raise ValueError("No valid Douyin URL found in input.")

    if progress_hook:
        progress_hook("resolving", f"Resolving {url}...")

    vid, post_type = resolve_post_info(url)
    if not vid:
        raise ValueError("Failed to resolve post ID from URL.")

    if output_path is None:
        target_dir = get_default_download_dir()
        target_file = target_dir / f"douyin_{vid}.mp4"
    else:
        target_file = Path(output_path)
        target_file.parent.mkdir(parents=True, exist_ok=True)

    if progress_hook:
        progress_hook("opening", f"Connecting to Douyin (ID: {vid})...")

    t_start = time.time()
    extracted = None

    # Tier 1: High-Speed Direct HTTP Post Extraction (Zero browser launch overhead)
    try:
        extracted = extract_post_fast_http(vid, post_type)
    except Exception as e:
        logger.debug(f"Fast HTTP extraction exception: {e}")

    if extracted:
        log_info(f"Fast HTTP extraction completed in {time.time() - t_start:.2f}s (zero browser overhead)")
    else:
        # Tier 2: Optimized Headless Browser Fallback
        log_browser("Fast HTTP extraction unavailable. Falling back to headless browser...")
        extracted = extract_post_via_browser(vid, post_type)
        log_info(f"Browser extraction completed in {time.time() - t_start:.2f}s")

    # --- CASE 1: PHOTO ALBUM / IMAGE NOTE POST ---
    if extracted.get("type") == "album" and extracted.get("image_urls"):
        if progress_hook:
            progress_hook("downloading", "Downloading photo album & audio...")

        target_dir = get_default_download_dir()
        downloaded_images = []
        total_bytes = 0
        req_headers = {
            "User-Agent": DEFAULT_UA,
            "Referer": "https://www.douyin.com/"
        }

        # 1. Download images
        for idx, img_url in enumerate(extracted["image_urls"]):
            img_path = target_dir / f"douyin_{vid}_img_{idx+1}.jpg"
            log_http(f"GET {img_url[:65]}... (Photo {idx+1}/{len(extracted['image_urls'])})")
            r = requests.get(img_url, headers=req_headers, timeout=30)
            r.raise_for_status()
            img_path.write_bytes(r.content)
            downloaded_images.append(str(img_path.resolve()))
            total_bytes += len(r.content)
            log_download(f"Saved photo {idx+1}/{len(extracted['image_urls'])} ({len(r.content)/1024:.1f} KB)")

        # 2. Download companion audio track if available
        audio_path_str = None
        audio_dur = 0.0
        audio_bitrate = 320
        if extracted.get("music_url"):
            audio_path = target_dir / f"douyin_{vid}.mp3"
            log_http(f"GET {extracted['music_url'][:65]}... (Companion Audio)")
            try:
                r_a = requests.get(extracted["music_url"], headers=req_headers, timeout=30)
                if r_a.status_code == 200:
                    audio_path.write_bytes(r_a.content)
                    audio_path_str = str(audio_path.resolve())
                    total_bytes += len(r_a.content)
                    log_download(f"Saved audio track ({len(r_a.content)/1024:.1f} KB): {audio_path.name}")
                    ainfo = extract_media_info(audio_path)
                    audio_dur = ainfo.get("duration", 0.0)
                    if ainfo.get("bitrate"):
                        audio_bitrate = ainfo["bitrate"]
            except Exception as e:
                logger.warning(f"Could not download audio track: {e}")

        title = extracted.get("title") or f"Douyin_{vid}"
        log_info(f"Album Specs: {len(downloaded_images)} Photos ({extracted.get('width', 0)}x{extracted.get('height', 0)}) | Audio ({audio_dur:.1f}s) | Total: {total_bytes/(1024*1024):.2f} MB")

        return {
            "type": "album",
            "id": vid,
            "title": title,
            "images": downloaded_images,
            "audio_path": audio_path_str,
            "music_title": extracted.get("music_title") or "Douyin Audio",
            "music_author": extracted.get("music_author") or "Douyin",
            "filesize": total_bytes,
            "stream_url": extracted.get("music_url") or f"https://www.douyin.com/note/{vid}",
            "width": extracted.get("width", 0),
            "height": extracted.get("height", 0),
            "duration": audio_dur,
            "quality": f"{len(downloaded_images)} Photos",
            "codec": "JPEG/MP3",
            "format": "Photo Album",
            "bitrate": audio_bitrate
        }

    # --- CASE 2: REGULAR VIDEO STREAM ---
    best_stream = extracted.get("stream_url")
    if not best_stream:
        raise RuntimeError("No downloadable video stream or photo album found for this Douyin post.")

    log_browser(f"Selected video stream: {best_stream[:60]}... (bitrate: {get_bitrate(best_stream)})")

    if progress_hook:
        progress_hook("downloading", "Downloading video stream (best quality)...")

    # Download stream to file
    log_http(f"GET {best_stream[:75]}... (Host: {urlparse(best_stream).netloc})")
    req_headers = {
        "User-Agent": DEFAULT_UA,
        "Referer": "https://www.douyin.com/"
    }
    r = requests.get(best_stream, headers=req_headers, stream=True, timeout=60)
    r.raise_for_status()

    total_bytes = 0
    with open(target_file, "wb") as f:
        for chunk in r.iter_content(chunk_size=32768):
            if chunk:
                f.write(chunk)
                total_bytes += len(chunk)

    log_download(f"Wrote {total_bytes:,} bytes ({total_bytes / (1024 * 1024):.2f} MB) to {target_file.name}")
    title = extracted.get("title") or f"Douyin_{vid}"

    # Extract technical video specifications (quality, codec, format, bitrate, duration)
    media_info = extract_media_info(target_file)
    log_info(f"Video Specs: {media_info['quality']} | {media_info['format']} ({media_info['codec']}) | {media_info['duration']}s | {media_info['bitrate']} kbps")

    return {
        "type": "video",
        "id": vid,
        "title": title,
        "filepath": str(target_file.resolve()),
        "filesize": total_bytes,
        "stream_url": best_stream,
        "width": media_info.get("width", 0),
        "height": media_info.get("height", 0),
        "duration": media_info.get("duration", 0.0),
        "quality": media_info.get("quality", "HD"),
        "codec": media_info.get("codec", "H264/AAC"),
        "format": media_info.get("format", "MP4"),
        "bitrate": media_info.get("bitrate", 0)
    }
