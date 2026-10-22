#!/data/data/com.termux/files/usr/bin/bash
# If run outside Termux, fallback to system bash
if [ ! -f /data/data/com.termux/files/usr/bin/bash ]; then
    #!/usr/bin/env bash
fi

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
RED='\033[0;31m'
NC='\033[0m'

echo -e "${CYAN}===========================================${NC}"
echo -e "${GREEN}      Douyin Telegram Bot (Termux)         ${NC}"
echo -e "${CYAN}===========================================${NC}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# 1. Acquire Android Wake-Lock if on Termux
if command -v termux-wake-lock >/dev/null 2>&1; then
    echo -e "${YELLOW}Acquiring Termux wake-lock (prevents sleep)...${NC}"
    termux-wake-lock
fi

# 2. Check Python
if ! command -v python3 >/dev/null 2>&1; then
    echo -e "${YELLOW}Installing Python in Termux...${NC}"
    pkg update -y && pkg install python ffmpeg -y
fi

# 3. Setup Virtual Environment
if [ ! -d "venv" ]; then
    echo -e "${YELLOW}Creating virtual environment...${NC}"
    python3 -m venv venv
fi

source venv/bin/activate

# 4. Install dependencies
echo -e "${YELLOW}Verifying dependencies...${NC}"
pip install -r requirements.txt >/dev/null 2>&1

# 5. Trap exit to release wake-lock
cleanup() {
    echo -e "\n${YELLOW}Stopping bot and releasing wake-lock...${NC}"
    if command -v termux-wake-unlock >/dev/null 2>&1; then
        termux-wake-unlock
    fi
    exit 0
}
trap cleanup SIGINT SIGTERM EXIT

# 6. Run the bot
echo -e "${GREEN}Starting Telegram Bot...${NC}"
python3 bot.py
