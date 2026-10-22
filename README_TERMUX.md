# Douyin Downloader & Telegram Bot (Termux & Linux)

A high-performance Douyin video downloader and Telegram bot engineered specifically for mobile servers (**Termux on Android**) and standard Linux servers.

---

## Key Features

- **SQLite Database (`douyin_bot.db`):**
  - Tracks user activity, download logs, and video metadata.
  - WAL (Write-Ahead Logging) mode enabled for high-concurrency read/write operations without table locking.
- **Deduplication Engine:**
  - **Local Deduplication:** Checks SQLite for existing downloads before starting browser automation.
  - **Telegram File ID Caching:** When a video is uploaded once to Telegram, its unique `file_id` is cached in SQLite. Future requests for the same video by any user are delivered instantly in under 0.5s without re-downloading or re-uploading, saving mobile bandwidth and battery.
  - **In-Flight Task Merging:** If multiple users request the exact same video concurrently, the downloader merges the requests into a single worker process instead of launching duplicate browsers.
- **Worker Queue & Memory Management (Termux OOM Protection):**
  - Mobile devices have constrained RAM and no `/dev/shm`. The worker queue processes tasks in a controlled pool (default 1 worker on Termux, 2 on desktop) to prevent Android from killing the app due to Out-Of-Memory (OOM).
- **Clean Terminal UI (Strictly No Emojis):**
  - ANSI color-coded tags: `[INFO]`, `[QUEUE]`, `[CACHE]`, `[SUCCESS]`, `[ERROR]`.
  - Smooth terminal spinner animation running on a daemon thread to monitor progress.
- **Automated Mobile Storage Cleanup:**
  - Temporary video files are automatically deleted after successful delivery to preserve limited phone storage.

---

## Termux (Android) Setup

### 1. Install System Packages
Open Termux on Android and run:
```bash
pkg update && pkg upgrade -y
pkg install python git ffmpeg -y
termux-setup-storage
```

### 2. Install Python Dependencies
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 3. Telegram Bot Token Setup
1. Message [@BotFather](https://t.me/BotFather) on Telegram and create a new bot with `/newbot`.
2. Copy your HTTP API token.
3. Start the bot:
```bash
./start-bot-termux.sh
```
*(On the first launch, the bot will prompt you for the token in the terminal and save it automatically to `config.json`).*

---

## Telegram Commands

| Command | Action |
|---|---|
| *(Any Douyin link or share text)* | Downloads/retrieves and sends the video file |
| `/status` | View server uptime, free storage, user count, and SQLite cache stats |
| `/setcookie <cookie_string>` | Update Douyin session cookies directly from Telegram |
| `/help` | View usage details and instructions |

---

## Terminal CLI Usage

Run standalone video downloads directly in the terminal:

```bash
./douyin-dl.sh "0.79 复制打开抖音... https://v.douyin.com/gu3EnSpAEm4/"
```

### Output Example:
```
=======================================================
             Smart Douyin Downloader                   
=======================================================
[INFO] Target URL: https://v.douyin.com/gu3EnSpAEm4/
[ - ] Processing Douyin video... [DOWNLOADING] Downloading video stream...
[SUCCESS] Download complete: 时间是来不及细算的 直到冷空气夹着回忆袭来 才发觉又是一年.
File:     /home/snorlax/Downloads/douyin/downloads/douyin_7697251662818497131.mp4
Size:     17.14 MB
Video ID: 7697251662818497131
```
