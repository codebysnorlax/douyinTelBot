"""
Telegram Bot Application Lifecycle & Runner
Initializes database, starts dynamic worker queue, configures wake locks, and manages bot polling.
"""

import os
import sys
import json
import time
import signal
import logging
from pathlib import Path
from telebot import TeleBot, types

from src.storage import db, paths
from src.system import env
from src.system.queue import queue_manager
from src.system.ui import log_info, log_success, log_warning, log_error, CYAN, YELLOW, RESET
from src.bot import handlers

# Disable telebot verbose logging
logging.getLogger("TeleBot").setLevel(logging.CRITICAL)


def load_config() -> dict:
    """Loads configuration from environment variables or config.json."""
    cfg = {
        "bot_token": os.environ.get("TELEGRAM_BOT_TOKEN", ""),
        "keep_local_copy": os.environ.get("KEEP_LOCAL_COPY", "false").lower() in ("true", "1", "yes"),
        "douyin_cookie": os.environ.get("DOUYIN_COOKIE", ""),
        "admin_id": int(os.environ.get("ADMIN_ID", "5442726683")),
    }

    config_path = paths.get_config_path()
    if config_path.exists():
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                saved = json.load(f)
                for k, v in saved.items():
                    if v and not cfg.get(k):
                        cfg[k] = v
        except Exception as e:
            log_warning(f"Failed to read {config_path}: {e}")

    return cfg


def save_config(cfg: dict):
    """Saves updated configuration to config.json."""
    config_path = paths.get_config_path()
    try:
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
    except Exception as e:
        log_error(f"Failed to save {config_path}: {e}")


def setup_bot_menus(bot: TeleBot, admin_id: int):
    """
    Configures Telegram Command Menu button scopes:
    - Default scope (ordinary users): Empty (removes command menu button)
    - Admin chat scope (chat_id = admin_id): Full Admin Control Menu
    """
    try:
        bot.delete_my_commands(scope=types.BotCommandScopeDefault())
        log_info("Cleared command menu for default users.")
    except Exception as e:
        log_warning(f"Default commands cleanup notice: {e}")

    if admin_id > 0:
        try:
            admin_commands = [
                types.BotCommand("menu", "Admin Control Panel & Dashboard"),
                types.BotCommand("history", "Download History & View Media"),
                types.BotCommand("errors", "Server Error Logs & Tracebacks"),
                types.BotCommand("status", "System & Server Stats"),
                types.BotCommand("stats", "Database & User Metrics"),
                types.BotCommand("queue", "Worker & Task Queue Status"),
                types.BotCommand("clean", "Purge Temporary Storage Files"),
                types.BotCommand("help", "Help & System Information"),
            ]
            bot.set_my_commands(admin_commands, scope=types.BotCommandScopeChat(chat_id=admin_id))
            log_success(f"Configured Admin Command Menu strictly for User ID: {admin_id}")
        except Exception as e:
            log_warning(f"Admin menu registration notice: {e}")


def run_bot():
    """Main execution entrypoint for the Telegram bot service."""
    config = load_config()
    token = config.get("bot_token")
    admin_id = int(config.get("admin_id", 0))

    if not token:
        print(f"\n{CYAN}======================================================={RESET}")
        print(f"{YELLOW}[SETUP] Telegram Bot Token is required.{RESET}")
        print("1. Open Telegram and message @BotFather")
        print("2. Send /newbot and copy the HTTP API token")
        print(f"{CYAN}======================================================={RESET}")
        if sys.stdin.isatty():
            try:
                token = input("\nEnter Telegram Bot Token: ").strip()
                if token:
                    config["bot_token"] = token
                    save_config(config)
                    log_success(f"Token saved to {paths.get_config_path()}")
            except (KeyboardInterrupt, EOFError):
                print("\nAborted.")
                sys.exit(1)
        else:
            log_error("No TELEGRAM_BOT_TOKEN found in environment or config.json.")
            sys.exit(1)

    # 1. Initialize SQLite database
    db.init_db()

    # 2. Acquire Termux wake-lock if running on Android
    env.acquire_wake_lock()

    # 3. Initialize bot client and handlers
    bot = TeleBot(token, parse_mode="HTML")
    handlers.register_handlers(bot, config)
    setup_bot_menus(bot, admin_id)

    # 4. Start worker queue
    queue_manager.start()

    # 5. Clean signal exit handling
    def sig_handler(sig, frame):
        log_info("Received termination signal. Shutting down gracefully...")
        queue_manager.stop()
        env.release_wake_lock()
        sys.exit(0)

    signal.signal(signal.SIGINT, sig_handler)
    signal.signal(signal.SIGTERM, sig_handler)

    log_success(f"Douyin Telegram Bot is active on [{env.get_platform_name()}]")
    bot.infinity_polling(timeout=20, long_polling_timeout=20)


if __name__ == "__main__":
    run_bot()
