# Smart Douyin Downloader & Telegram Bot

A high-performance, watermark-free Douyin video & photo album downloader and Telegram bot engineered to auto-detect and adapt seamlessly across:
1. **Linux Servers & VPS** (Ubuntu, Debian, CentOS, Arch)
2. **Cloud / Container Platforms** (Docker, Railway, Render, Fly.io)
3. **Android Mobile Servers via Termux** (Completely browser-free & OOM-safe)

---

## Key Features

- **Multi-Tier Adaptive Extraction:**
  - **Tier 0 (Fast HTTP / Mobile SSR):** Sub-second extraction with zero browser overhead; works with or without session cookies.
  - **Tier 1 (Native yt-dlp):** Resilient stream extractor consuming only ~50MB RAM.
  - **Tier 2 (Headless Playwright):** Guarded desktop VPS fallback (completely bypassed on Termux and low-RAM machines).
- **SQLite Database with WAL Mode (`douyin_bot.db`):**
  - High concurrency read/write operations without table locking.
  - Instant Telegram `file_id` caching (<0.5s re-sharing without re-downloading).
  - In-flight request deduplication (merges concurrent downloads into a single worker).
- **Hardware & Environment Auto-Detection:**
  - Dynamically scales worker concurrency (1 worker on Termux / low-RAM, 2–4 on multi-core VPS).
  - Manages Android CPU wake-locks on Termux automatically.
  - Platform-aware storage paths (`/sdcard/Download`, container `/data`, or `./downloads`).
- **Clean ANSI Terminal UI:**
  - Tagged logs: `[INFO]`, `[QUEUE]`, `[CACHE]`, `[SUCCESS]`, `[ERROR]`, `[FETCH]`, `[DOWNLOAD]`.
  - Non-blocking braille spinner (`⣾⣽⣻...`) with zero emojis.

---

## 1. Linux VPS / Server Setup

```bash
# Clone the repository
git clone <repo-url>
cd douyin

# Run the universal setup
./setup.sh

# Start the bot
./run.sh
```

*(On first launch, enter your Telegram Bot Token when prompted. It is saved automatically to `config.json`).*

---

## 2. Termux on Android Setup (Nokia 6.1 Plus / Any aarch64 Device)

Termux runs **100% browser-free** without heavy Chromium or Playwright packages, preventing Android Out-Of-Memory (`SIGKILL`) crashes:

```bash
# In Termux:
./setup.sh

# Start the bot
./run.sh
```

Termux wake-locks are acquired automatically on startup to prevent Android from putting the CPU to sleep when the screen turns off.

---

## 3. Docker / Cloud Deployment (Railway, Render, Fly.io)

Runs as an unexposed background worker without requiring web ports:

```bash
# Run with Docker Compose
docker-compose up -d --build
```

**Environment Variables:**
- `TELEGRAM_BOT_TOKEN`: Your bot token from @BotFather
- `ADMIN_ID`: Your Telegram numeric user ID
- `DOUYIN_COOKIE`: (Optional) Session cookie string
- `DATA_DIR`: Directory for persistent DB and downloads (default: `/data`)

---

## 4. Standalone CLI Usage

Download videos and photo albums directly in the terminal without starting the Telegram bot:

```bash
./douyin-dl.sh "https://v.douyin.com/gu3EnSpAEm4/"
```

Or invoke the Python module directly:

```bash
python3 -m src.cli "https://v.douyin.com/gu3EnSpAEm4/"
```

---

## 5. Telegram Bot Commands

| Command | Permission | Description |
|---|---|---|
| *(Any Douyin link or share text)* | Public | Downloads and sends video or photo album + audio |
| `/status` | Public | View server status and worker metrics |
| `/help` | Public | Usage instructions |
| `/menu` | Admin | Interactive admin dashboard and control panel |
| `/history` | Admin | Paginated download history with single-video inspector |
| `/clean` | Admin | Purge temporary video files from disk |
| `/setcookie <raw_cookie>` | Admin | Update session cookies dynamically from Telegram |

---

## Project Structure

```
douyin/
├── src/
│   ├── cli.py                    # Standalone CLI downloader
│   ├── bot/                      # Telegram bot subsystem
│   │   ├── app.py                # Bot runner & lifecycle
│   │   ├── handlers.py           # Message & callback routing
│   │   ├── admin.py              # Admin dashboard & controls
│   │   └── keyboards.py          # Inline buttons & menus
│   ├── core/                     # Extraction pipeline
│   │   ├── engine.py             # Multi-tier orchestrator
│   │   ├── extractors/           # Tier 0 (HTTP), Tier 1 (yt-dlp), Tier 2 (browser)
│   │   ├── cookies.py            # Cookie management
│   │   ├── parser.py             # Link & payload parsing
│   │   └── media.py              # FFprobe technical analysis
│   ├── system/                   # Environment adaptation
│   │   ├── env.py                # Hardware & platform detection
│   │   ├── queue.py              # Concurrency worker queue
│   │   └── ui.py                 # ANSI styling & braille spinner
│   └── storage/                  # Data persistence
│       ├── db.py                 # SQLite WAL database
│       └── paths.py              # Platform-aware path resolution
├── tests/                        # Unit tests & fixtures
├── setup.sh                      # Universal environment-aware setup
├── run.sh                        # Universal launcher
├── Dockerfile                    # Container definition
├── docker-compose.yml            # Compose template
├── bot.py                        # Backward-compatibility shim
└── douyin-dl.sh                  # Backward-compatibility CLI wrapper
```
