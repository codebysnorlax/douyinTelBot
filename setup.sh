#!/bin/bash
# Universal Environment-Aware Setup Script for Douyin Bot
# Supports Termux (Android 10+), Cloud VPS, and Linux Servers
set -e

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
RED='\033[0;31m'
NC='\033[0m'

echo -e "${CYAN}=============================================="
echo -e "       Douyin Bot Universal Setup Script      "
echo -e "==============================================${NC}"

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"

IS_TERMUX=false
if [ -n "$TERMUX_VERSION" ] || [ -d "/data/data/com.termux" ]; then
    IS_TERMUX=true
fi

if [ "$IS_TERMUX" = true ]; then
    echo -e "${GREEN}[1/3] Termux on Android environment detected.${NC}"
    echo -e "${YELLOW}Installing lightweight packages (zero Chromium / zero Playwright overhead)...${NC}"
    pkg update -y
    pkg install -y python ffmpeg sqlite termux-api

    echo -e "${GREEN}[2/3] Setting up Python dependencies...${NC}"
    if [ ! -d "venv" ]; then
        python3 -m venv venv || python -m venv venv || true
    fi

    if [ -f "venv/bin/activate" ]; then
        source venv/bin/activate
        pip install --upgrade pip
        pip install -r requirements.txt
    else
        pip install --upgrade pip --break-system-packages 2>/dev/null || pip install --upgrade pip
        pip install -r requirements.txt --break-system-packages 2>/dev/null || pip install -r requirements.txt
    fi

    echo -e "${GREEN}[3/3] Setting up storage permissions & wake lock...${NC}"
    termux-setup-storage 2>/dev/null || true
    termux-wake-lock 2>/dev/null || true

else
    echo -e "${GREEN}[1/3] Standard Linux VPS / Server detected.${NC}"

    # Package manager check for ffmpeg
    if ! command -v ffmpeg >/dev/null 2>&1; then
        echo -e "${YELLOW}ffmpeg not found. Attempting package installation...${NC}"
        if command -v apt-get >/dev/null 2>&1; then
            sudo apt-get update -y && sudo apt-get install -y ffmpeg python3-venv python3-pip sqlite3 || true
        fi
    fi

    echo -e "${GREEN}[2/3] Initializing Python virtual environment...${NC}"
    if [ ! -d "venv" ]; then
        python3 -m venv venv
    fi
    source venv/bin/activate
    pip install --upgrade pip
    pip install -r requirements.txt

    echo -e "${GREEN}[3/3] System environment ready.${NC}"
    echo -e "${YELLOW}Note: To install optional Playwright browser fallback on Linux VPS, run:${NC}"
    echo "  pip install -r requirements-browser.txt && playwright install chromium"
fi

echo ""
echo -e "${CYAN}=============================================="
echo -e "${GREEN} Setup complete! Start bot using: ./run.sh    "
echo -e "${CYAN}==============================================${NC}"
