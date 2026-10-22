"""
Telegram Bot Keyboards & Inline Markup Module
Generates structured menus, callback buttons, and pagination controls for user and admin panels.
"""

from telebot import types


def make_admin_main_keyboard() -> types.InlineKeyboardMarkup:
    """Builds the main admin control panel keyboard."""
    markup = types.InlineKeyboardMarkup()
    markup.row(
        types.InlineKeyboardButton("Server & Health", callback_data="adm:server"),
        types.InlineKeyboardButton("Database & Users", callback_data="adm:db")
    )
    markup.row(
        types.InlineKeyboardButton("Queue & Workers", callback_data="adm:queue"),
        types.InlineKeyboardButton("Download History", callback_data="adm:hist:1")
    )
    markup.row(
        types.InlineKeyboardButton("Purge Temp Storage", callback_data="adm:clean"),
        types.InlineKeyboardButton("Refresh Dashboard", callback_data="adm:menu")
    )
    return markup


def make_back_to_menu_keyboard(refresh_callback: str | None = None) -> types.InlineKeyboardMarkup:
    """Builds a back-button keyboard with optional section refresh button."""
    markup = types.InlineKeyboardMarkup()
    buttons = []
    if refresh_callback:
        buttons.append(types.InlineKeyboardButton("Refresh", callback_data=refresh_callback))
    buttons.append(types.InlineKeyboardButton("« Back to Menu", callback_data="adm:menu"))
    markup.row(*buttons)
    return markup


def make_history_pagination_keyboard(current_page: int, total_pages: int, page_videos: list[dict]) -> types.InlineKeyboardMarkup:
    """Builds media history inspect buttons and pagination controls."""
    markup = types.InlineKeyboardMarkup()

    # Video action buttons
    for v in page_videos:
        vid = v["video_id"]
        v_title = v.get("title") or f"Post {vid}"
        btn_label = f"Inspect #{vid[-6:]}: {v_title[:24]}"
        markup.row(types.InlineKeyboardButton(btn_label, callback_data=f"adm:vshow:{vid}:{current_page}"))

    # Pagination navigation row
    nav_buttons = []
    if current_page > 1:
        nav_buttons.append(types.InlineKeyboardButton("« Prev", callback_data=f"adm:hist:{current_page - 1}"))
    nav_buttons.append(types.InlineKeyboardButton(f"Page {current_page}/{total_pages}", callback_data="adm:noop"))
    if current_page < total_pages:
        nav_buttons.append(types.InlineKeyboardButton("Next »", callback_data=f"adm:hist:{current_page + 1}"))

    markup.row(*nav_buttons)
    markup.row(types.InlineKeyboardButton("« Back to Menu", callback_data="adm:menu"))
    return markup


def make_single_video_action_keyboard(video_id: str, return_page: int = 1) -> types.InlineKeyboardMarkup:
    """Builds action buttons for a single cached video item."""
    markup = types.InlineKeyboardMarkup()
    markup.row(
        types.InlineKeyboardButton("Resend Video File", callback_data=f"adm:resend:{video_id}"),
        types.InlineKeyboardButton(f"« Back to Page {return_page}", callback_data=f"adm:hist:{return_page}")
    )
    return markup


def make_clean_storage_keyboard() -> types.InlineKeyboardMarkup:
    """Builds cleanup confirmation keyboard."""
    markup = types.InlineKeyboardMarkup()
    markup.row(
        types.InlineKeyboardButton("Execute Storage Purge", callback_data="adm:do_clean"),
        types.InlineKeyboardButton("« Back to Menu", callback_data="adm:menu")
    )
    return markup
