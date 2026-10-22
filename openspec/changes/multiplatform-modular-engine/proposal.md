# Proposal: Multiplatform Modular Engine & Architecture

## Why

The current codebase suffers from monolithic file organization (`bot.py` has 1,234 lines and `douyin_core.py` has 858 lines in the project root) and brittle runtime assumptions. Specifically, running on low-resource environments like mobile Termux (Nokia 6.1 Plus, Snapdragon 636, 1.6GB free RAM) or cloud container platforms (Docker, Railway, Render) causes crashes due to missing Chromium/Playwright dependencies, Android OOM kills, or hardcoded local paths. 

Refactoring into a clean, modular `src/` layout with automatic environment detection and resilient multi-tier extraction allows the bot and CLI to operate reliably across all machines in `machine.txt`—running completely without Chromium/Playwright on Termux, as a headless background worker on cloud platforms, and maintaining high performance on Linux VPS.

## What Changes

- **Clean Package Layout (`src/`)**: Modularize root scripts into structured modules:
  - `src/core/`: Multi-tier extraction (Fast HTTP, yt-dlp, Playwright fallback), cookie management, media inspection, and link parser.
  - `src/bot/`: Telegram bot runner, message handlers, admin dashboard, and keyboards.
  - `src/system/`: Environment detector, concurrency worker queue, and ANSI terminal logger.
  - `src/storage/`: SQLite database with WAL mode and platform-aware path resolution.
  - `src/cli.py`: Unified CLI downloader.
- **Environment Auto-Detection (`environment-adaptation`)**:
  - Automatically identifies whether running in Termux (Android), Docker/Cloud container, or Linux VPS.
  - Dynamically checks available RAM and sets worker concurrency (1 worker on <2GB RAM/Termux; 2–4 on Linux VPS).
  - Automatically manages `termux-wake-lock` on Android Termux.
  - Resolves safe storage paths (`/sdcard/Download` or `~/storage/downloads` on Termux, `/data` in containers, `./downloads` on standard Linux).
- **Playwright-Free Termux & Fallback-First Extraction (`media-extraction`)**:
  - Termux runs completely without Chromium or Playwright, eliminating OOM killer crashes and heavy package installs.
  - Direct Mobile API & SSR parser (Tier 0) operates with or without cookies.
  - Integrates `yt-dlp` as Tier 1 stream extractor for resilient, zero-browser fallback.
  - Headless Playwright (Tier 2) is strictly optional, lazy-loaded only when installed, and completely bypassed on Termux and low-RAM environments.
- **Background Worker & Cloud Deployment**:
  - Configures container deployment (`Dockerfile`, `docker-compose.yml`) for Docker/Railway/Render as an unexposed background worker.
- **Unified Scripts & Backward Compatibility**:
  - Unifies setup into `setup.sh` and runner into `run.sh` that adapt automatically to the platform.
  - Preserves root shims (`bot.py`, `douyin-dl.sh`) forwarding to `src/` modules.

## Capabilities

### New Capabilities
- `environment-adaptation`: Auto-detects runtime platform (Termux, Cloud container, Linux VPS), measures available resources (RAM, CPU), dynamically sizes worker concurrency, controls wake locks, and configures storage directories.
- `media-extraction`: Multi-tier extraction pipeline for Douyin videos and photo albums, transitioning from cookie-optional Direct Mobile API/SSR parsing to native yt-dlp extraction, and reserving Playwright as an optional desktop/VPS fallback.
- `bot-service`: Telegram bot lifecycle, command routing, in-flight request deduplication, and SQLite file caching running as a continuous background service.

### Modified Capabilities
*(None - this is the initial specification set for the project)*

## Impact

- **File Layout**: Flat root structure replaced with organized `src/`, `scripts/`, `tests/fixtures/`, and `docs/`.
- **Dependencies**: Split into core `requirements.txt` (clean, cross-platform, Termux-friendly) and optional `requirements-browser.txt` (Playwright for desktop VPS).
- **Compatibility**: Termux no longer requires `termux-playwright`, `nodejs`, or `chromium`.
- **Existing Entrypoints**: `python bot.py` and `./douyin-dl.sh` continue to work via thin shims.
