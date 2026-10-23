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
        types.InlineKeyboardButton("Server Errors", callback_data="adm:errs:1"),
        types.InlineKeyboardButton("Purge Temp Storage", callback_data="adm:clean")
    )
    markup.row(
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


def make_history_pagination_keyboard(
    current_page: int,
    total_pages: int,
    page_items: list[dict],
    start_idx: int = 1
) -> types.InlineKeyboardMarkup:
    """Builds media history inspect buttons, pagination controls, and export options."""
    markup = types.InlineKeyboardMarkup()

    # Video action buttons: Show #{idx} and Specs
    for offset_idx, r in enumerate(page_items, start=start_idx):
        vid = r.get("video_id", "unknown")
        fmt = r.get("format") or "Media"
        media_type = "Album" if "Album" in fmt else "Video"
        markup.row(
            types.InlineKeyboardButton(f"Show #{offset_idx} ({media_type})", callback_data=f"adm:show:{vid}"),
            types.InlineKeyboardButton(f"Specs {vid[:8]}", callback_data=f"status:{vid}")
        )

    # Pagination navigation row
    nav_buttons = []
    if current_page > 1:
        nav_buttons.append(types.InlineKeyboardButton("« Prev", callback_data=f"adm:hist:{current_page - 1}"))
    nav_buttons.append(types.InlineKeyboardButton(f"Page {current_page}/{total_pages}", callback_data="adm:noop"))
    if current_page < total_pages:
        nav_buttons.append(types.InlineKeyboardButton("Next »", callback_data=f"adm:hist:{current_page + 1}"))

    if nav_buttons:
        markup.row(*nav_buttons)

    # Action row: Export audit file and refresh
    markup.row(
        types.InlineKeyboardButton("Export Full History (TXT)", callback_data="adm:export_hist"),
        types.InlineKeyboardButton("Refresh", callback_data=f"adm:hist:{current_page}")
    )
    markup.row(types.InlineKeyboardButton("« Back to Menu", callback_data="adm:menu"))
    return markup


def make_video_keyboard(vid: str, stream_url: str = "") -> types.InlineKeyboardMarkup:
    """Creates the 4 interactive inline buttons shown under downloaded videos."""
    markup = types.InlineKeyboardMarkup()

    # Row 1: Audio button
    btn_audio = types.InlineKeyboardButton(text="Audio", callback_data=f"audio:{vid}")

    # Row 2: Check duplicate & banned status button
    btn_status = types.InlineKeyboardButton(
        text="Check duplicate & banned status",
        callback_data=f"status:{vid}"
    )

    # Row 3: HD Download and Origin URL
    origin_url = f"https://www.douyin.com/video/{vid}"
    hd_url = stream_url if (stream_url and stream_url.startswith("http")) else origin_url
    btn_hd = types.InlineKeyboardButton(text="HD Download", url=hd_url)
    btn_origin = types.InlineKeyboardButton(text="Origin URL", url=origin_url)

    markup.row(btn_audio)
    markup.row(btn_status)
    markup.row(btn_hd, btn_origin)
    return markup


def make_album_keyboard(vid: str) -> types.InlineKeyboardMarkup:
    """Creates the interactive inline buttons for photo albums."""
    markup = types.InlineKeyboardMarkup()
    btn_slideshow = types.InlineKeyboardButton(
        text="Video Slideshow",
        callback_data=f"slideshow:{vid}"
    )
    btn_status = types.InlineKeyboardButton(
        text="Check duplicate & banned status",
        callback_data=f"status:{vid}"
    )
    origin_url = f"https://www.douyin.com/note/{vid}"
    btn_origin = types.InlineKeyboardButton(text="Origin URL", url=origin_url)

    markup.row(btn_slideshow)
    markup.row(btn_status)
    markup.row(btn_origin)
    return markup


def make_multi_video_keyboard(vid: str) -> types.InlineKeyboardMarkup:
    """Creates the interactive inline buttons for multi-video / live photo posts."""
    markup = types.InlineKeyboardMarkup()
    btn_status = types.InlineKeyboardButton(
        text="Check duplicate & banned status",
        callback_data=f"status:{vid}"
    )
    origin_url = f"https://www.douyin.com/video/{vid}"
    btn_origin = types.InlineKeyboardButton(text="Origin URL", url=origin_url)

    markup.row(btn_status)
    markup.row(btn_origin)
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


def make_errors_pagination_keyboard(
    current_page: int,
    total_pages: int,
    errors: list[dict],
    start_idx: int = 1
) -> types.InlineKeyboardMarkup:
    """Builds error logs inspect buttons, pagination controls, and clear actions."""
    markup = types.InlineKeyboardMarkup()

    # Individual error inspection buttons
    for offset_idx, err in enumerate(errors, start=start_idx):
        err_id = err["id"]
        err_type = err.get("error_type", "Error")[:16]
        mod = err.get("module") or "sys"
        btn_text = f"Detail #{offset_idx} [{err_type}] ({mod})"
        markup.row(types.InlineKeyboardButton(btn_text, callback_data=f"adm:err_show:{err_id}:{current_page}"))

    # Navigation controls: Prev, Page indicator, Next
    nav_buttons = []
    if current_page > 1:
        nav_buttons.append(types.InlineKeyboardButton("« Prev", callback_data=f"adm:errs:{current_page - 1}"))
    nav_buttons.append(types.InlineKeyboardButton(f"Page {current_page}/{total_pages}", callback_data="adm:noop"))
    if current_page < total_pages:
        nav_buttons.append(types.InlineKeyboardButton("Next »", callback_data=f"adm:errs:{current_page + 1}"))

    if nav_buttons:
        markup.row(*nav_buttons)

    # Action row: Clear Error Logs and Refresh
    markup.row(
        types.InlineKeyboardButton("Clear Error Logs", callback_data="adm:err_clear"),
        types.InlineKeyboardButton("Refresh", callback_data=f"adm:errs:{current_page}")
    )
    markup.row(types.InlineKeyboardButton("« Back to Menu", callback_data="adm:menu"))
    return markup


def make_single_error_keyboard(return_page: int = 1) -> types.InlineKeyboardMarkup:
    """Builds navigation keyboard for error detail view."""
    markup = types.InlineKeyboardMarkup()
    markup.row(
        types.InlineKeyboardButton(f"« Back to Page {return_page}", callback_data=f"adm:errs:{return_page}"),
        types.InlineKeyboardButton("« Back to Menu", callback_data="adm:menu")
    )
    return markup
