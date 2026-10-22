"""
Core Downloader Orchestrator
Coordinates Tier 0 (Fast HTTP), Tier 1 (yt-dlp), and Tier 2 (Headless Browser) extraction,
streaming media download chunks, and compiling standardized payloads.
"""

import time
import logging
import requests
from pathlib import Path
from urllib.parse import urlparse

from src.core import parser, cookies, media
from src.core.extractors import http_fast, ytdlp_engine, browser
from src.storage import paths
from src.system.ui import (
    log_info, log_http, log_download, log_browser, strip_emojis,
    terminal_step, TAG_DOWNLOAD, TAG_HTTP, TAG_BROWSER, TAG_FETCH, TAG_INFO
)

logger = logging.getLogger("douyin.core.engine")

DEFAULT_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/128.0.0.0 Safari/537.36"
)


def download_douyin(url_or_text: str, output_path: str | Path | None = None, progress_hook=None) -> dict:
    """
    Extracts and downloads a Douyin video or photo album.
    Orchestrates Tier 0 (Fast HTTP) -> Tier 1 (yt-dlp) -> Tier 2 (Browser fallback).
    """
    url = parser.extract_url(url_or_text)
    if not url:
        raise ValueError("No valid Douyin URL found in input.")

    if progress_hook:
        progress_hook("resolving", f"Resolving {url}...")

    with terminal_step(f"Resolving post info from {url[:55]}...", tag=TAG_FETCH) as step:
        vid, post_type = parser.resolve_post_info(url)
        if not vid:
            raise ValueError("Failed to resolve post ID from URL.")
        step.complete(f"Target identified: ID {vid} ({post_type})", tag=TAG_INFO)

    if output_path is None:
        target_dir = paths.get_downloads_dir()
        target_file = target_dir / f"douyin_{vid}.mp4"
    else:
        target_file = Path(output_path)
        target_dir = target_file.parent
        target_dir.mkdir(parents=True, exist_ok=True)

    if progress_hook:
        progress_hook("opening", f"Connecting to Douyin (ID: {vid})...")

    t_start = time.time()
    extracted = None

    # Tier 0: Direct Mobile API & Fast SSR Extraction (zero browser overhead, sub-second)
    with terminal_step(f"Analyzing {post_type} {vid} metadata (Tier 0 Fast HTTP)...", tag=TAG_HTTP) as step:
        try:
            extracted = http_fast.extract_post_fast_http(vid, post_type)
        except Exception as e:
            logger.debug(f"Tier 0 Fast HTTP exception: {e}")

        if extracted:
            step.complete(f"Tier 0 (Fast HTTP) extracted ID {vid} in {time.time() - t_start:.2f}s", tag=TAG_INFO)

    if not extracted:
        # Tier 1: Native yt-dlp Extractor Engine (zero browser overhead)
        with terminal_step(f"Analyzing {post_type} {vid} metadata (Tier 1 yt-dlp)...", tag=TAG_HTTP) as step:
            try:
                extracted = ytdlp_engine.extract_post_ytdlp(url, vid)
            except Exception as e:
                logger.debug(f"Tier 1 yt-dlp exception: {e}")

            if extracted:
                step.complete(f"Tier 1 (yt-dlp) extracted ID {vid} in {time.time() - t_start:.2f}s", tag=TAG_INFO)

    if not extracted:
        # Tier 2: Headless Browser Fallback (only on supported Linux VPS with safe RAM)
        with terminal_step("Tiers 0 & 1 missed. Checking Tier 2 browser fallback...", tag=TAG_BROWSER) as step:
            try:
                extracted = browser.extract_post_via_browser(vid, post_type)
            except Exception as e:
                logger.debug(f"Tier 2 browser exception: {e}")

            if extracted:
                step.complete(f"Tier 2 (Browser) extracted ID {vid} in {time.time() - t_start:.2f}s", tag=TAG_INFO)

    if not extracted:
        raise RuntimeError(
            f"Failed to extract Douyin media for ID {vid}. "
            "Please verify the link is public or update session cookies via /setcookie."
        )

    # --- CASE 1: PHOTO ALBUM / IMAGE NOTE POST ---
    if extracted.get("type") == "album" and extracted.get("image_urls"):
        if progress_hook:
            progress_hook("downloading", "Downloading photo album & audio...")

        target_dir = paths.get_downloads_dir()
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
            with terminal_step(f"Downloading photo {idx+1}/{len(extracted['image_urls'])}...", tag=TAG_DOWNLOAD) as step:
                r = requests.get(img_url, headers=req_headers, timeout=30)
                r.raise_for_status()
                img_path.write_bytes(r.content)
                downloaded_images.append(str(img_path.resolve()))
                total_bytes += len(r.content)
                step.complete(f"Saved photo {idx+1}/{len(extracted['image_urls'])} ({len(r.content)/1024:.1f} KB)", tag=TAG_DOWNLOAD)

        # 2. Download companion audio track if available
        audio_path_str = None
        audio_dur = 0.0
        audio_bitrate = 320
        if extracted.get("music_url"):
            audio_path = target_dir / f"douyin_{vid}.mp3"
            log_http(f"GET {extracted['music_url'][:65]}... (Companion Audio)")
            with terminal_step("Downloading companion audio track...", tag=TAG_DOWNLOAD) as step:
                try:
                    r_a = requests.get(extracted["music_url"], headers=req_headers, timeout=30)
                    if r_a.status_code == 200:
                        audio_path.write_bytes(r_a.content)
                        audio_path_str = str(audio_path.resolve())
                        total_bytes += len(r_a.content)
                        step.complete(f"Saved audio track ({len(r_a.content)/1024:.1f} KB): {audio_path.name}", tag=TAG_DOWNLOAD)
                        ainfo = media.extract_media_info(audio_path)
                        audio_dur = ainfo.get("duration", 0.0)
                        if ainfo.get("bitrate"):
                            audio_bitrate = ainfo["bitrate"]
                except Exception as e:
                    logger.warning(f"Could not download audio track: {e}")

        title = extracted.get("title") or f"Douyin_{vid}"
        log_info(
            f"Album Specs: {len(downloaded_images)} Photos "
            f"({extracted.get('width', 0)}x{extracted.get('height', 0)}) | "
            f"Audio ({audio_dur:.1f}s) | Total: {total_bytes/(1024*1024):.2f} MB"
        )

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

    # --- CASE 1.5: MULTI-VIDEO / LIVE PHOTOS NOTE ---
    if extracted.get("type") == "multi_video" and extracted.get("video_urls"):
        if progress_hook:
            progress_hook("downloading", "Downloading video clips & companion audio...")

        target_dir = paths.get_downloads_dir()
        downloaded_videos = []
        total_bytes = 0
        req_headers = {
            "User-Agent": DEFAULT_UA,
            "Referer": "https://www.douyin.com/"
        }

        for idx, v_url in enumerate(extracted["video_urls"]):
            v_path = target_dir / f"douyin_{vid}_part_{idx+1}.mp4"
            log_http(f"GET {v_url[:65]}... (Video clip {idx+1}/{len(extracted['video_urls'])})")
            with terminal_step(f"Downloading video clip {idx+1}/{len(extracted['video_urls'])}...", tag=TAG_DOWNLOAD) as step:
                r_v = requests.get(v_url, headers=req_headers, stream=True, timeout=60)
                r_v.raise_for_status()
                with open(v_path, "wb") as f_out:
                    for chunk in r_v.iter_content(chunk_size=32768):
                        if chunk:
                            f_out.write(chunk)
                downloaded_videos.append(str(v_path.resolve()))
                file_sz = v_path.stat().st_size
                total_bytes += file_sz
                step.complete(f"Saved video clip {idx+1}/{len(extracted['video_urls'])} ({file_sz/1024:.1f} KB)", tag=TAG_DOWNLOAD)

        audio_path_str = None
        audio_dur = 0.0
        audio_bitrate = 320
        if extracted.get("music_url"):
            audio_path = target_dir / f"douyin_{vid}.mp3"
            log_http(f"GET {extracted['music_url'][:65]}... (Companion Audio)")
            with terminal_step("Downloading companion audio track...", tag=TAG_DOWNLOAD) as step:
                try:
                    r_a = requests.get(extracted["music_url"], headers=req_headers, timeout=30)
                    if r_a.status_code == 200:
                        audio_path.write_bytes(r_a.content)
                        audio_path_str = str(audio_path.resolve())
                        total_bytes += len(r_a.content)
                        step.complete(f"Saved audio track: {audio_path.name}", tag=TAG_DOWNLOAD)
                        ainfo = media.extract_media_info(audio_path)
                        audio_dur = ainfo.get("duration", 0.0)
                        if ainfo.get("bitrate"):
                            audio_bitrate = ainfo["bitrate"]
                except Exception as e:
                    logger.warning(f"Could not download audio track: {e}")

        title = extracted.get("title") or f"Douyin_{vid}"
        log_info(
            f"Multi-Video Specs: {len(downloaded_videos)} Clips | "
            f"Audio ({audio_dur:.1f}s) | Total: {total_bytes/(1024*1024):.2f} MB"
        )

        return {
            "type": "multi_video",
            "id": vid,
            "title": title,
            "videos": downloaded_videos,
            "audio_path": audio_path_str,
            "music_title": extracted.get("music_title") or "Douyin Audio",
            "music_author": extracted.get("music_author") or "Douyin",
            "filesize": total_bytes,
            "stream_url": extracted.get("stream_url") or f"https://www.douyin.com/note/{vid}",
            "width": extracted.get("width", 0),
            "height": extracted.get("height", 0),
            "duration": audio_dur,
            "quality": f"{len(downloaded_videos)} Clips",
            "codec": "H264/AAC",
            "format": "Multi-Video",
            "bitrate": audio_bitrate
        }

    # --- CASE 2: REGULAR VIDEO STREAM ---
    best_stream = extracted.get("stream_url")
    if not best_stream:
        raise RuntimeError("No downloadable video stream or photo album found for this Douyin post.")

    log_browser(f"Selected video stream: {best_stream[:60]}... (bitrate: {parser.get_bitrate(best_stream)})")

    if progress_hook:
        progress_hook("downloading", "Downloading video stream (best quality)...")

    # Download stream to file
    log_http(f"GET {best_stream[:75]}... (Host: {urlparse(best_stream).netloc})")
    req_headers = {
        "User-Agent": DEFAULT_UA,
        "Referer": "https://www.douyin.com/"
    }

    with terminal_step(f"Downloading video stream for ID {vid}...", tag=TAG_DOWNLOAD) as step:
        r = requests.get(best_stream, headers=req_headers, stream=True, timeout=60)
        r.raise_for_status()

        total_bytes = 0
        with open(target_file, "wb") as f:
            for chunk in r.iter_content(chunk_size=32768):
                if chunk:
                    f.write(chunk)
                    total_bytes += len(chunk)
                    step.update(f"Downloading video stream ({total_bytes / (1024 * 1024):.2f} MB written)...")

        step.complete(f"Wrote {total_bytes:,} bytes ({total_bytes / (1024 * 1024):.2f} MB) to {target_file.name}", tag=TAG_DOWNLOAD)

    title = extracted.get("title") or f"Douyin_{vid}"

    # Extract technical video specifications
    media_info = media.extract_media_info(target_file)
    log_info(
        f"Video Specs: {media_info['quality']} | {media_info['format']} ({media_info['codec']}) | "
        f"{media_info['duration']}s | {media_info['bitrate']} kbps"
    )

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
