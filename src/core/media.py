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


def find_ffmpeg_executable() -> str | None:
    """Locates ffmpeg binary in standard PATH or Termux prefix."""
    p = shutil.which("ffmpeg")
    if p:
        return p

    if is_termux():
        prefix = os.environ.get("PREFIX", "/data/data/com.termux/files/usr")
        termux_ffmpeg = f"{prefix}/bin/ffmpeg"
        if os.path.exists(termux_ffmpeg) and os.access(termux_ffmpeg, os.X_OK):
            return termux_ffmpeg

    return None


def extract_audio_from_video(source_path_or_url: str | Path, output_path: str | Path, is_url: bool = False) -> bool:
    """
    Extracts high-quality MP3 audio from a local video file or remote stream URL using ffmpeg.
    """
    ffmpeg_bin = find_ffmpeg_executable()
    if not ffmpeg_bin:
        logger.error("ffmpeg binary not found in PATH or Termux prefix.")
        return False

    out_p = Path(output_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)

    if is_url:
        cmd = [
            ffmpeg_bin,
            "-headers", "User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64)\r\nReferer: https://www.douyin.com/\r\n",
            "-i", str(source_path_or_url),
            "-vn", "-c:a", "libmp3lame", "-q:a", "2",
            "-y", str(out_p.resolve())
        ]
    else:
        src_p = Path(source_path_or_url)
        if not src_p.exists():
            logger.error(f"Source video file not found: {src_p}")
            return False
        cmd = [
            ffmpeg_bin,
            "-i", str(src_p.resolve()),
            "-vn", "-c:a", "libmp3lame", "-q:a", "2",
            "-y", str(out_p.resolve())
        ]

    try:
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=45)
        if res.returncode == 0 and out_p.exists() and out_p.stat().st_size > 0:
            return True
        logger.error(f"ffmpeg audio extraction failed (code {res.returncode}): {res.stderr.decode('utf-8', errors='ignore')[:200]}")
        return False
    except Exception as e:
        logger.error(f"ffmpeg extraction exception: {e}")
        return False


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


def create_slideshow_video(
    image_paths: list[str | Path],
    audio_path: str | Path | None,
    output_path: str | Path,
    seconds_per_image: float = 2.5
) -> bool:
    """
    Compiles a sequence of images and optional companion audio into an MP4 video slideshow using ffmpeg.
    Cycles through images to match the audio duration smoothly.
    """
    import math

    ffmpeg_bin = find_ffmpeg_executable()
    if not ffmpeg_bin:
        logger.error("ffmpeg binary not found for slideshow generation.")
        return False

    valid_images = [Path(p).resolve() for p in image_paths if Path(p).exists()]
    if not valid_images:
        logger.error("No valid images provided for slideshow generation.")
        return False

    out_p = Path(output_path).resolve()
    out_p.parent.mkdir(parents=True, exist_ok=True)

    # Calculate audio duration if available
    audio_dur = 0.0
    has_audio = False
    if audio_path:
        a_p = Path(audio_path).resolve()
        if a_p.exists():
            has_audio = True
            ainfo = extract_media_info(a_p)
            audio_dur = ainfo.get("duration", 0.0)

    # Determine image loop count to cover audio duration
    img_dur = max(1.5, seconds_per_image)
    cycle_dur = len(valid_images) * img_dur
    loops = 1
    if has_audio and audio_dur > 0 and cycle_dur > 0:
        loops = max(1, math.ceil(audio_dur / cycle_dur))

    # Build ffmpeg concat list
    concat_lines = []
    for _ in range(loops):
        for img in valid_images:
            concat_lines.append(f"file '{img}'")
            concat_lines.append(f"duration {img_dur:.2f}")
    concat_lines.append(f"file '{valid_images[-1]}'")

    concat_file = out_p.parent / f"concat_{out_p.stem}.txt"
    try:
        concat_file.write_text("\n".join(concat_lines), encoding="utf-8")

        cmd = [
            ffmpeg_bin, "-y",
            "-f", "concat", "-safe", "0",
            "-i", str(concat_file)
        ]

        if has_audio:
            cmd.extend(["-i", str(Path(audio_path).resolve())])

        cmd.extend([
            "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
            "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-r", "25"
        ])

        if has_audio:
            cmd.extend(["-c:a", "aac", "-shortest"])

        cmd.append(str(out_p))

        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90)
        if res.returncode == 0 and out_p.exists() and out_p.stat().st_size > 0:
            return True
        logger.error(f"ffmpeg slideshow failed (code {res.returncode}): {res.stderr.decode('utf-8', errors='ignore')[:300]}")
        return False
    except Exception as e:
        logger.error(f"ffmpeg slideshow generation error: {e}")
        return False
    finally:
        if concat_file.exists():
            try:
                concat_file.unlink()
            except Exception:
                pass
