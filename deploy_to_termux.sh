#!/bin/bash
# Sync files to Termux on Nokia 6.1 Plus (192.168.29.243:8022)
TARGET_HOST="192.168.29.243"
TARGET_PORT="8022"
TARGET_USER="u0_a197"
TARGET_DIR="/data/data/com.termux/files/home/bots/douyin-dl-bot"

echo "Syncing Douyin Bot to Termux directory: $TARGET_DIR"

# Ensure remote directory exists
ssh -p "$TARGET_PORT" "$TARGET_USER@$TARGET_HOST" "mkdir -p $TARGET_DIR" 2>/dev/null || true

# Synchronize project files (excluding architecture-dependent venv and caches)
rsync -avz --progress \
  --exclude 'venv' \
  --exclude '__pycache__' \
  --exclude '*.pyc' \
  --exclude '.git' \
  --exclude 'downloads/*' \
  -e "ssh -p $TARGET_PORT" \
  ./ "$TARGET_USER@$TARGET_HOST:$TARGET_DIR"

echo "Sync finished. SSH into Termux to start:"
echo "  ssh -p $TARGET_PORT $TARGET_USER@$TARGET_HOST"
echo "  cd $TARGET_DIR"
echo "  ./setup_termux.sh"
echo "  ./run_bot.sh"
