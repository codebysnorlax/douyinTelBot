# Tasks: Multiplatform Modular Architecture & Adaptive Engine

## 1. Directory Structure and Scaffolding

- [x] 1.1 Create `src/` directory tree (`src/core/extractors`, `src/bot`, `src/system`, `src/storage`, `tests/fixtures`) and verify directory structure.
- [x] 1.2 Split requirements into core `requirements.txt` (cross-platform, Termux-friendly) and `requirements-browser.txt` (optional desktop Playwright) and verify dependencies install without compilation errors.
- [x] 1.3 Move sample test HTML fixtures (`test_note.html`, `test_share.html`) into `tests/fixtures/` and verify clean root directory.

## 2. System and Storage Modules

- [x] 2.1 Implement `src/system/env.py` for auto-detecting Termux, containers, RAM, CPU, and wake locks; verify with unit test simulating Termux and Linux.
- [x] 2.2 Implement `src/storage/paths.py` for platform-aware download and database directory resolution; verify paths resolve to valid writable locations.
- [x] 2.3 Move and refactor SQLite database logic into `src/storage/db.py`; verify WAL initialization, migrations, and CRUD operations pass.
- [x] 2.4 Refactor terminal UI and logging into `src/system/ui.py`; verify ANSI badges, spinner, and emoji filtering functions work as expected.
- [x] 2.5 Refactor task queue into `src/system/queue.py` with dynamic worker sizing based on `src.system.env`; verify worker count is 1 under simulated Termux/low-RAM.

## 3. Media Extraction Engine

- [x] 3.1 Extract URL parsing, aweme ID resolution, and RSC string decoding into `src/core/parser.py`; verify parsing of standard and short Douyin share links.
- [x] 3.2 Implement cookie handling in `src/core/cookies.py` supporting `cookies.txt`, environment variables, and runtime updates; verify parsing Netscape and raw cookie strings.
- [x] 3.3 Implement Tier 0 direct mobile API and SSR parsing in `src/core/extractors/http_fast.py` with cookie-optional operation; verify extraction from test fixture without cookies.
- [x] 3.4 Implement Tier 1 native `yt-dlp` extraction wrapper in `src/core/extractors/ytdlp_engine.py`; verify stream extraction without browser processes.
- [x] 3.5 Implement Tier 2 lazy-loaded Playwright browser fallback in `src/core/extractors/browser.py` with strict guard checking `env.can_use_browser`; verify it gracefully bypasses browser on Termux.
- [x] 3.6 Implement `src/core/media.py` for FFmpeg metadata analysis and companion audio extraction; verify duration, codec, and bitrate extraction.
- [x] 3.7 Implement unified orchestrator in `src/core/engine.py` coordinating Tier 0 -> Tier 1 -> Tier 2 fallbacks; verify successful video and album downloads.

## 4. Telegram Bot and CLI Interface

- [x] 4.1 Implement `src/bot/keyboards.py` for Telegram inline menus and dashboard controls; verify keyboard markup generation.
- [x] 4.2 Implement `src/bot/admin.py` for admin panels, system stats, history pagination, and temp storage purging; verify admin ID gating.
- [x] 4.3 Implement `src/bot/handlers.py` and `src/bot/app.py` for message routing, task submission, and polling lifecycle; verify bot starts and connects cleanly.
- [x] 4.4 Implement `src/cli.py` and update `douyin-dl.sh` to forward into the CLI; verify CLI downloads video and album links.
- [x] 4.5 Add root backward-compatibility shim `bot.py` calling `src.bot.app`; verify `python bot.py` launches the modular bot.

## 5. Deployment Scripts, Docker and Documentation

- [x] 5.1 Implement universal `setup.sh` that detects Termux vs Linux and installs appropriate system and Python packages; verify syntax with `bash -n`.
- [x] 5.2 Implement universal `run.sh` that manages virtual environment, wake locks on Termux, and process execution; verify syntax with `bash -n`.
- [x] 5.3 Implement `Dockerfile` and `docker-compose.yml` for background worker execution without web ports; verify Docker build configuration.
- [x] 5.4 Update documentation (`README.md`, `README_TERMUX.md`) with instructions for Linux VPS, Termux, and Docker deployment; verify all command references are accurate.
