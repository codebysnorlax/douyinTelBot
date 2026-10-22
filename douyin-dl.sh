#!/usr/bin/env bash

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
RED='\033[0;31m'
NC='\033[0m'

echo -e "${CYAN}==========================================${NC}"
echo -e "${GREEN}        Smart Douyin Downloader           ${NC}"
echo -e "${CYAN}==========================================${NC}"

# Locate script directory and preferred Python environment
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ -f "$SCRIPT_DIR/venv/bin/python" ]; then
    PYTHON="$SCRIPT_DIR/venv/bin/python"
    export PATH="$SCRIPT_DIR/venv/bin:$PATH"
elif [ -n "$VIRTUAL_ENV" ] && [ -f "$VIRTUAL_ENV/bin/python" ]; then
    PYTHON="$VIRTUAL_ENV/bin/python"
elif command -v python3 >/dev/null 2>&1; then
    PYTHON="python3"
else
    echo -e "${RED}[ERROR] Python 3 is required but not found.${NC}"
    exit 1
fi

# Get input
if [ -z "$1" ]; then
    echo -e "${YELLOW}Paste Douyin share text or URL: ${NC}"
    read -r INPUT
else
    INPUT="$1"
fi

if [ -z "$INPUT" ]; then
    echo -e "${RED}[ERROR] No input provided.${NC}"
    exit 1
fi

# Run via core engine with terminal spinner and database deduplication
"$PYTHON" - "$INPUT" << 'PYEOF'
import sys
import os
from pathlib import Path
import database
import douyin_core
from terminal_ui import log_info, log_success, log_error, log_cache, strip_emojis

input_text = sys.argv[1]

# Fast URL & ID extraction
url = douyin_core.extract_url(input_text)
if not url:
    log_error("No valid Douyin URL found in input.")
    sys.exit(1)

log_info(f"Target URL: {url}")

vid = douyin_core.resolve_video_id(url)
if vid:
    # Check SQLite database for deduplication
    cached = database.get_cached_video(vid)
    if cached:
        log_cache(f"Found record in database: {vid}")
        dest = douyin_core.get_default_download_dir() / f"douyin_{vid}.mp4"
        if dest.exists() and dest.stat().st_size > 0:
            size_mb = dest.stat().st_size / (1024 * 1024)
            log_success(f"File exists locally: {dest.name} ({size_mb:.2f} MB)")
            sys.exit(0)

res = None
def on_progress(step, msg):
    short_map = {
        "resolving": "Resolving link...",
        "opening": "Connecting Douyin...",
        "downloading": "Downloading stream..."
    }
    display_msg = short_map.get(step.lower(), f"{step.capitalize()}...")
    log_info(f"⣻ {display_msg}")

try:
    res = douyin_core.download_douyin(input_text, progress_hook=on_progress)
    size_mb = res["filesize"] / (1024 * 1024)
    clean_title = strip_emojis(res.get("title") or f"Douyin_{res['id']}")
    
    # Save to database
    database.record_video(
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
except Exception as e:
    log_error(f"Download failed: {e}")
    sys.exit(1)

if res:
    size_mb = res["filesize"] / (1024 * 1024)
    if res.get("type") == "album":
        print(f"Type:     Photo Album ({len(res.get('images', []))} photos)")
        print(f"Images:   {', '.join(res.get('images', []))}")
        print(f"Audio:    {res.get('audio_path')}")
    else:
        print(f"File:     {res.get('filepath')}")
    print(f"Size:     {size_mb:.2f} MB")
    print(f"Post ID:  {res['id']}")
sys.exit(0)
PYEOF
