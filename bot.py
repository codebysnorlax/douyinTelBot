#!/usr/bin/env python3
"""
Douyin Telegram Bot (Backward-Compatibility Shim)
Forwards execution to the modular package runner in src.bot.app.
"""

import sys
from pathlib import Path

# Ensure project root is in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.bot.app import run_bot

if __name__ == "__main__":
    run_bot()
