from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def lang_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🇷🇺 Русский", callback_data="lang_ru")],
            [InlineKeyboardButton(text="🇺🇦 Українська", callback_data="lang_uk")],
            [InlineKeyboardButton(text="🇬🇧 English", callback_data="lang_en")],
        ]
    )


def looking_kb(lang: str) -> InlineKeyboardMarkup:
    from .texts import looking_label

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=looking_label(lang, "male"), callback_data="look_male")],
            [InlineKeyboardButton(text=looking_label(lang, "female"), callback_data="look_female")],
            [InlineKeyboardButton(text=looking_label(lang, "any"), callback_data="look_any")],
        ]
    )


def main_menu(lang: str) -> InlineKeyboardMarkup:
    labels = {
        "ru": ("❤️ Смотреть анкеты", "💬 Мои чаты", "👤 Моя анкета"),
        "uk": ("❤️ Дивитися анкети", "💬 Мої чати", "👤 Моя анкета"),
        "en": ("❤️ Browse", "💬 My Chats", "👤 My Profile"),
    }
    browse, chats, profile = labels.get(lang, labels["ru"])
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=browse, callback_data="browse")],
            [InlineKeyboardButton(text=chats, callback_data="my_chats")],
            [InlineKeyboardButton(text=profile, callback_data="my_profile")],
        ]
    )


def like_kb(user_id: int, lang: str) -> InlineKeyboardMarkup:
    report = "⚠️ Пожаловаться" if lang != "en" else "⚠️ Report"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="❤️ Like", callback_data=f"like_{user_id}"),
                InlineKeyboardButton(text="👎 Skip", callback_data=f"dislike_{user_id}"),
            ],
            [InlineKeyboardButton(text=report, callback_data=f"complain_{user_id}")],
        ]
    )


def admin_complaint_kb(complaint_id: int, target_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📥 Запросить материалы", callback_data=f"adm_req_{complaint_id}")],
            [InlineKeyboardButton(text="🚫 Забанить нарушителя", callback_data=f"adm_ban_{target_id}")],
        ]
    )
