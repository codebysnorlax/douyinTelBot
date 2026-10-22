# Douyin Bot for Android Termux (Nokia 6.1 Plus / aarch64)

Engineered specifically for low-resource mobile servers running in Termux on Android 10+.

---

## Zero-Browser Architecture (OOM-Safe)

Previous versions required running Chromium and Playwright in Termux, which frequently crashed due to Android's Low-Memory Killer (OOM).

This refactored engine runs **100% browser-free** on Termux:
- **Tier 0:** Fast Mobile API & SSR parser (sub-second, lightweight HTTP).
- **Tier 1:** Native `yt-dlp` stream extraction (~50MB RAM).
- Chromium and Playwright packages are **never needed or launched**.

---

## Termux Setup (Fast & Simple)

### 1. Install System Packages
Open Termux on your phone and run:
```bash
pkg update && pkg upgrade -y
pkg install -y python ffmpeg sqlite termux-api
termux-setup-storage
```

### 2. Setup & Install Bot
In your bot directory:
```bash
./setup.sh
```

### 3. Start the Bot
```bash
./run.sh
```

*(On the first launch, paste your Telegram Bot Token from @BotFather when prompted. It is saved automatically).*

### Wake-Lock Management
`./run.sh` automatically calls `termux-wake-lock` on startup to keep the phone's CPU awake with the screen turned off, and releases it cleanly when the bot stops.

---

## Standalone Terminal Downloads
To download videos without running the Telegram bot:
```bash
./douyin-dl.sh "https://v.douyin.com/gu3EnSpAEm4/"
```
Media is automatically saved directly to `/sdcard/Download` or `~/storage/downloads`.
