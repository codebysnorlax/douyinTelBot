#!/bin/bash
# Universal Launcher Script for Douyin Bot (Termux & Linux)
set -e

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"

# Prevent Android CPU sleep on Termux
if command -v termux-wake-lock >/dev/null 2>&1; then
    termux-wake-lock 2>/dev/null || true
fi

cleanup() {
    if command -v termux-wake-unlock >/dev/null 2>&1; then
        termux-wake-unlock 2>/dev/null || true
    fi
}
trap cleanup SIGINT SIGTERM EXIT

# Activate virtual environment if present
if [ -d "venv" ] && [ -f "venv/bin/activate" ]; then
    source venv/bin/activate
fi

# Locate Python binary
PYTHON_BIN="python3"
if [ -f "$DIR/venv/bin/python" ]; then
    PYTHON_BIN="$DIR/venv/bin/python"
elif ! command -v python3 >/dev/null 2>&1 && command -v python >/dev/null 2>&1; then
    PYTHON_BIN="python"
fi

# Run the bot module
exec "$PYTHON_BIN" -m src.bot.app "$@"
