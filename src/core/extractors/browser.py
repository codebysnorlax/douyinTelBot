"""
Tier 2: Headless Playwright Browser Fallback Extractor
Optional fallback for desktop Linux VPS with route blocking to minimize RAM overhead.
Strictly guarded: completely bypassed on Termux and low-RAM environments.
"""

import time
import logging
from typing import Any

from src.system import env
from src.core import parser, cookies
from src.system.ui import log_browser, log_info

logger = logging.getLogger("douyin.core.extractors.browser")


def extract_post_via_browser(vid: str, post_type: str = "video") -> dict | None:
    """
    Tier 2 Extraction:
    Launches headless Chromium to intercept network responses for Douyin web posts.
    Safely guarded: skips if running on Termux, low RAM, or if browser engine is absent.
    """
    if not env.can_use_browser():
        log_info("Tier 2 browser extraction skipped: Platform or memory policy disallows browser launch.")
        return None

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        logger.warning("Playwright is not installed. Skipping browser tier.")
        return None

    channel, exec_path = env.find_browser_executable()
    launch_args = [
        "--no-sandbox",
        "--disable-setuid-sandbox",
        "--disable-blink-features=AutomationControlled",
        "--disable-infobars",
        "--disable-dev-shm-usage",
        "--disable-gpu",
        "--disable-software-rasterizer",
        "--js-flags=--max-old-space-size=256",
    ]

    launch_kwargs: dict[str, Any] = {"headless": True, "args": launch_args}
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
            if parser.is_video_url(u):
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
                            if parser.is_video_url(addr):
                                found_urls.add(addr)
                except Exception:
                    pass
        except Exception:
            pass

    target_url = f"https://www.douyin.com/{post_type}/{vid}"
    log_browser(f"Launching headless browser for ID: {vid}")

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(**launch_kwargs)
            context = browser.new_context(
                viewport={"width": 1280, "height": 720},
                user_agent=parser.MOBILE_UA,
            )

            # Inject session cookies if present
            available_cookies = cookies.get_available_cookies()
            if available_cookies:
                pw_cookies = []
                for c in available_cookies:
                    pw_cookies.append({
                        "name": c["name"],
                        "value": c["value"],
                        "domain": c.get("domain", ".douyin.com"),
                        "path": c.get("path", "/"),
                    })
                try:
                    context.add_cookies(pw_cookies)
                except Exception as e:
                    logger.debug(f"Could not inject cookies into browser context: {e}")

            page = context.new_page()

            # Route blocking to minimize RAM and bandwidth usage
            def on_route(route):
                req = route.request
                rtype = req.resource_type
                if rtype in ("image", "media", "font") and not parser.is_video_url(req.url):
                    route.abort()
                else:
                    route.continue_()

            page.route("**/*", on_route)
            page.on("response", on_response)

            try:
                page.goto(target_url, timeout=15000, wait_until="domcontentloaded")
            except Exception as e:
                logger.debug(f"Playwright navigation notice: {e}")

            # Allow up to 3 seconds for async aweme/v1/detail API network events
            time.sleep(3.0)
            browser.close()

            if extracted_post:
                return extracted_post

            if found_urls:
                sorted_urls = sorted(list(found_urls), key=parser.get_bitrate, reverse=True)
                return {
                    "type": "video",
                    "id": vid,
                    "title": video_metadata.get("title") or f"Douyin_{vid}",
                    "stream_url": sorted_urls[0],
                    "candidate_streams": sorted_urls,
                    "width": 0,
                    "height": 0,
                    "duration": 0.0,
                }

    except Exception as e:
        logger.warning(f"Browser extraction exception for {vid}: {e}")

    return None
