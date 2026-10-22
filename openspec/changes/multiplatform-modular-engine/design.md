# Design: Multiplatform Modular Architecture & Adaptive Engine

## Context

The system currently runs as a set of flat scripts in the repository root. `bot.py` (1,234 lines) and `douyin_core.py` (858 lines) bundle together transport, parsing, extraction, UI, concurrency, and persistence. 

Crucially, when Fast HTTP extraction misses or cookies are absent, `douyin_core.py` unconditionally attempts to import and launch Playwright. On Android Termux (Nokia 6.1 Plus, Qualcomm SDM636, 1.6GB free RAM) and in lightweight cloud containers (Docker, Railway, Render), this causes immediate failures (missing shared libraries, unsupported aarch64 glibc wheels, or Android OOM kills).

## Goals / Non-Goals

**Goals:**
- Modularize the codebase into single-responsibility components under `src/`.
- Enable 100% crash-free execution on Termux without installing or launching Chromium or Playwright.
- Provide native `yt-dlp` integration as Tier 1 stream extraction before any browser fallback.
- Auto-detect runtime environments (Termux, Container/Cloud, Linux VPS), system RAM, and CPU to dynamically set worker pool sizes and storage paths.
- Package for continuous background worker execution in Docker/Railway/Render without requiring an open HTTP port.
- Unify setup and launch workflows into `setup.sh` and `run.sh`, while preserving `bot.py` and `douyin-dl.sh` backward compatibility.

**Non-Goals:**
- Altering the SQLite schema or breaking existing database persistence (`douyin_bot.db`).
- Altering Telegram bot user-facing commands or removing the ANSI terminal styling.
- Adding a web frontend or external REST API.

## Decisions

### 1. Module Structure under `src/`
Organize code logically into cohesive packages:
- `src/core/`:
  - `engine.py`: High-level downloader orchestrating extraction tiers.
  - `extractors/http_fast.py`: Cookie-optional direct mobile API & Next.js SSR parser (Tier 0).
  - `extractors/ytdlp_engine.py`: Zero-browser `yt-dlp` extractor (Tier 1).
  - `extractors/browser.py`: Lazy-loaded Playwright fallback (Tier 2, desktop VPS only).
  - `cookies.py`: Cookie loading (file, environment variable, Telegram command).
  - `parser.py`: URL regexes, aweme ID resolution, and RSC string decoding.
  - `media.py`: FFmpeg/ffprobe technical metadata extraction.
- `src/system/`:
  - `env.py`: Environment inspection (Termux, container, Linux, RAM, CPU, browser capability).
  - `queue.py`: Task queue with concurrency limits and in-flight request deduplication.
  - `ui.py`: ANSI color logging, badges, and terminal braille spinner.
- `src/storage/`:
  - `db.py`: SQLite WAL-mode connection, migrations, user and video records.
  - `paths.py`: Path resolution (`/sdcard/Download`, container `/data`, local `./downloads`).
- `src/bot/`:
  - `app.py`: Bot initialization, signal handling, and long-polling runner.
  - `handlers.py`: Telegram message and URL dispatchers.
  - `admin.py`: Admin panel, system health metrics, download history, and storage purge.
  - `keyboards.py`: Inline keyboard builders.
- `src/cli.py`: Unified standalone CLI downloader.

*Alternative Considered*: Keeping all code in root flat files. Rejected due to poor testability, high merge conflicts, and architectural fragility.

### 2. Tiered Extraction Pipeline
```
Tier 0 (Fast Mobile API & SSR)  -->  Tier 1 (yt-dlp Native)  -->  Tier 2 (Headless Browser)
   [Cookie-Optional, Fast]              [Zero-Browser]               [VPS Only / Optional]
```
- **Tier 0**: Attempts direct mobile API / SSR parsing with or without cookies. If cookies are absent, public links still succeed.
- **Tier 1**: If Tier 0 cannot resolve the stream, invoke `yt-dlp` Python API directly. yt-dlp handles Douyin without launching a browser and consumes only ~50MB RAM.
- **Tier 2**: Guarded by `env.can_use_browser`. Disabled on Termux and low-RAM VPS. Only invoked if Tier 0 and Tier 1 fail on a supported Linux VPS.

*Alternative Considered*: Requiring headless browser everywhere. Rejected because Termux cannot reliably run Playwright and cloud containers fail with OOM errors.

### 3. Environment Auto-Detection (`src/system/env.py`)
- Detects Termux via `PREFIX` or `/data/data/com.termux`.
- Detects container via `/.dockerenv`, `RAILWAY_ENVIRONMENT`, `RENDER`, or `FLY_ALLOC_ID`.
- Reads available RAM from `/proc/meminfo` or `psutil`.
- Evaluates worker count:
  - If Termux or RAM < 2GB: strictly 1 worker.
  - If Linux VPS with RAM >= 2GB: `min(4, max(2, os.cpu_count() // 2))`.
- Controls `termux-wake-lock` on startup and `termux-wake-unlock` on exit.

### 4. Container & Cloud Deployment
- Provide `Dockerfile` based on `python:3.11-slim` with `ffmpeg` and required build tools.
- Configure as a background worker process executing `python -m src.bot.app`.
- Support mounting `/data` volume for persistent database and downloads.

### 5. Unified Scripts & Backward Compatibility
- `setup.sh`: Auto-detects Termux (`pkg install python ffmpeg`) vs standard Linux (`apt install ffmpeg python3-venv`), creates `venv`, installs `requirements.txt`.
- `run.sh`: Universal launcher that starts the virtual environment and boots `python -m src.bot.app`.
- `bot.py` and `douyin-dl.sh` remain at root as thin shims calling `src.bot.app` and `src.cli`.

## Risks / Trade-offs

- **[Risk] Douyin anti-bot challenge on expired session**: When Douyin demands a slider captcha or WebID challenge, cookie-less requests may fail.
  - *Mitigation*: The bot will catch this cleanly, notify the user with an actionable message, and allow the admin to update cookies via `/setcookie <raw_cookie>` directly in Telegram.
- **[Risk] yt-dlp upstream changes**: Douyin API changes occasionally require updating yt-dlp.
  - *Mitigation*: `requirements.txt` keeps yt-dlp current, and Tier 0 handles primary traffic directly.
- **[Risk] Scoped Storage on Android 10+**: Access to `/sdcard/Download` can fail if Termux storage permission is revoked.
  - *Mitigation*: `src/storage/paths.py` tests write permissions before choosing `/sdcard/Download`, gracefully falling back to Termux internal storage (`~/storage/downloads` or `./downloads`).
