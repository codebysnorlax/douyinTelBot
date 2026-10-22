"""
Unified Standalone CLI Downloader
Downloads Douyin videos and photo albums directly in the terminal with database deduplication.
"""

import sys
import os
from pathlib import Path

from src.core import parser, engine
from src.storage import db, paths
from src.system.ui import (
    log_info, log_success, log_error, log_cache, strip_emojis,
    CYAN, GREEN, RESET, TerminalSpinner
)


def main():
    print(f"\n{CYAN}=========================================={RESET}")
    print(f"{GREEN}        Smart Douyin Downloader           {RESET}")
    print(f"{CYAN}=========================================={RESET}")

    if len(sys.argv) > 1 and sys.argv[1].strip():
        input_text = " ".join(sys.argv[1:])
    else:
        try:
            input_text = input("Paste Douyin share text or URL: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nAborted.")
            sys.exit(0)

    if not input_text:
        log_error("No input provided.")
        sys.exit(1)

    url = parser.extract_url(input_text)
    if not url:
        log_error("No valid Douyin URL found in input.")
        sys.exit(1)

    log_info(f"Target URL: {url}")

    # Check database cache for deduplication
    db.init_db()
    vid = parser.resolve_video_id(url)
    if vid:
        cached = db.get_cached_video(vid)
        if cached:
            log_cache(f"Found record in database: {vid}")
            dest = paths.get_downloads_dir() / f"douyin_{vid}.mp4"
            if dest.exists() and dest.stat().st_size > 0:
                size_mb = dest.stat().st_size / (1024 * 1024)
                log_success(f"File exists locally: {dest.name} ({size_mb:.2f} MB)")
                sys.exit(0)

    spinner = TerminalSpinner("Processing Douyin media...")
    spinner.start()

    def on_progress(step, msg):
        short_map = {
            "resolving": "Resolving link...",
            "opening": "Connecting Douyin...",
            "downloading": "Downloading stream..."
        }
        display_msg = short_map.get(step.lower(), f"{step.capitalize()}...")
        spinner.update_message(display_msg)

    try:
        res = engine.download_douyin(input_text, progress_hook=on_progress)
        spinner.stop()

        size_mb = res["filesize"] / (1024 * 1024)
        clean_title = strip_emojis(res.get("title") or f"Douyin_{res['id']}")

        # Save to database
        db.record_video(
            video_id=res["id"],
            url=res.get("stream_url", ""),
            title=clean_title,
            filesize=res.get("filesize", 0),
            width=res.get("width", 0),
            height=res.get("height", 0),
            duration=res.get("duration", 0.0),
            quality=res.get("quality", "HD"),
            codec=res.get("codec", "H264/AAC"),
            format=res.get("format", "MP4"),
            bitrate=res.get("bitrate", 0)
        )

        log_success(f"Saved: {clean_title} ({size_mb:.2f} MB)")

        if res.get("type") == "album":
            print(f"Type:     Photo Album ({len(res.get('images', []))} photos)")
            print(f"Images:   {', '.join(res.get('images', []))}")
            if res.get("audio_path"):
                print(f"Audio:    {res.get('audio_path')}")
        else:
            print(f"File:     {res.get('filepath')}")
        print(f"Size:     {size_mb:.2f} MB")
        print(f"Post ID:  {res['id']}")
        sys.exit(0)

    except Exception as e:
        spinner.stop()
        log_error(f"Download failed: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
