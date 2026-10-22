"""
Media Processing & Inspection Module
Extracts technical specifications (codec, quality, bitrate, resolution) using ffprobe
and handles companion audio processing with ffmpeg.
"""

import os
import json
import shutil
import logging
import subprocess
from pathlib import Path

from src.system.env import is_termux

logger = logging.getLogger("douyin.core.media")


def find_ffprobe_executable() -> str | None:
    """Locates ffprobe binary in standard PATH or Termux prefix."""
    # Check PATH
    p = shutil.which("ffprobe")
    if p:
        return p

    # Check Termux prefix
    if is_termux():
        prefix = os.environ.get("PREFIX", "/data/data/com.termux/files/usr")
        termux_ffprobe = f"{prefix}/bin/ffprobe"
        if os.path.exists(termux_ffprobe) and os.access(termux_ffprobe, os.X_OK):
            return termux_ffprobe

    return None


def extract_media_info(filepath: Path | str) -> dict:
    """
    Extracts stream metadata (width, height, duration, codec, bitrate, quality) using ffprobe.
    Falls back gracefully to sensible defaults if ffprobe is absent.
    """
    defaults = {
        "width": 0,
        "height": 0,
        "duration": 0.0,
        "bitrate": 0,
        "codec": "H264/AAC",
        "format": "MP4",
        "quality": "HD"
    }

    ffprobe_bin = find_ffprobe_executable()
    if not ffprobe_bin:
        return defaults

    p = Path(filepath)
    if not p.exists() or p.stat().st_size == 0:
        return defaults

    cmd = [
        ffprobe_bin,
        "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        str(p.resolve())
    ]

    try:
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=10)
        if res.returncode != 0 or not res.stdout:
            return defaults

        data = json.loads(res.stdout)
        streams = data.get("streams", [])
        fmt = data.get("format", {})

        video_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
        audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)

        width = int(video_stream.get("width", 0)) if video_stream else 0
        height = int(video_stream.get("height", 0)) if video_stream else 0

        # Duration resolution
        raw_dur = 0.0
        if video_stream and video_stream.get("duration"):
            raw_dur = float(video_stream["duration"])
        elif fmt.get("duration"):
            raw_dur = float(fmt["duration"])
        duration = round(raw_dur, 1)

        # Bitrate resolution (in kbps)
        raw_br = int(fmt.get("bit_rate", 0))
        bitrate = int(raw_br / 1000) if raw_br > 0 else 0

        # Codec detection
        v_codec = (video_stream.get("codec_name") or "h264").upper() if video_stream else ""
        a_codec = (audio_stream.get("codec_name") or "aac").upper() if audio_stream else ""
        codec_str = f"{v_codec}/{a_codec}".strip("/") if (v_codec or a_codec) else "H264/AAC"

        # Quality badge label
        min_dim = min(width, height) if (width and height) else 0
        if min_dim >= 2160 or max(width, height) >= 3840:
            quality = "4K Ultra HD"
        elif min_dim >= 1440 or max(width, height) >= 2560:
            quality = "2K QHD"
        elif min_dim >= 1080 or max(width, height) >= 1920:
            quality = "1080p FHD"
        elif min_dim >= 720 or max(width, height) >= 1280:
            quality = "720p HD"
        elif min_dim > 0:
            quality = f"{min_dim}p"
        else:
            quality = "HD"

        format_name = "MP4"
        if not video_stream and audio_stream:
            format_name = "MP3"

        return {
            "width": width,
            "height": height,
            "duration": duration,
            "bitrate": bitrate,
            "codec": codec_str,
            "format": format_name,
            "quality": quality
        }

    except Exception as e:
        logger.debug(f"ffprobe extraction notice for {filepath}: {e}")
        return defaults
