#!/bin/bash
# Launcher script for Douyin Bot on Termux / Android
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"

# Prevent Android CPU sleep while running
termux-wake-lock 2>/dev/null || true

# Activate virtual environment if present
if [ -d "venv" ]; then
    source venv/bin/activate
fi

PYTHON_BIN="python3"
if ! command -v python3 &>/dev/null && command -v python &>/dev/null; then
    PYTHON_BIN="python"
fi

# Auto-install basic bot dependencies if telebot is missing
if ! "$PYTHON_BIN" -c "import telebot" &>/dev/null; then
    echo "[!] Missing bot libraries. Installing now..."
    pip install pyTelegramBotAPI==4.37.1 requests yt-dlp pycryptodomex gmssl certifi urllib3 --break-system-packages 2>/dev/null || \
    pip install pyTelegramBotAPI==4.37.1 requests yt-dlp pycryptodomex gmssl certifi urllib3
fi

# Verify cookies.txt for fast-path HTTP engine
if [ ! -f "cookies.txt" ]; then
    echo "[!] Note: cookies.txt not detected in bot directory. Direct HTTP extraction requires valid session cookies."
fi

# Run the bot
exec "$PYTHON_BIN" bot.py
