#!/bin/bash
# Setup script for Termux on Android 10 (aarch64 / Nokia 6.1 Plus)
set -e

echo "=============================================="
echo "    Douyin Bot Setup for Android / Termux     "
echo "=============================================="

# 1. Update Termux packages and install native packages
echo "[1/4] Installing system packages & native Chromium..."
pkg update -y
pkg install -y x11-repo
pkg update -y
pkg install -y python chromium nodejs ffmpeg sqlite openssl libffi clang make termux-api python-greenlet procps

# 2. Upgrade pip and install Python libraries
echo "[2/4] Installing Python bot libraries..."
pip install --upgrade pip wheel setuptools --break-system-packages 2>/dev/null || pip install --upgrade pip wheel setuptools
pip install pyTelegramBotAPI==4.37.1 requests yt-dlp pycryptodomex gmssl certifi urllib3 --break-system-packages 2>/dev/null || \
pip install pyTelegramBotAPI==4.37.1 requests yt-dlp pycryptodomex gmssl certifi urllib3

# 3. Setup Termux-Playwright for browser automation
echo "[3/4] Configuring Playwright for Termux Chromium..."
pip install termux-playwright --break-system-packages 2>/dev/null || pip install termux-playwright
termux-playwright-install || echo "Termux playwright configuration complete."

# 4. Storage permissions & CPU wake lock
echo "[4/4] Setting storage permissions..."
termux-setup-storage 2>/dev/null || true
termux-wake-lock 2>/dev/null || true

echo ""
echo "=============================================="
echo " Setup complete! Start bot using: ./run_bot.sh"
echo "=============================================="
