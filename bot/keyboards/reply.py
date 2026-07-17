from aiogram.enums import ButtonStyle
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton


def main_reply_keyboard() -> ReplyKeyboardMarkup:
    rows = [
        [
            KeyboardButton(text="🏠 Home", style=ButtonStyle.PRIMARY),
            KeyboardButton(text="🛒 Buy UC & Diamond", style=ButtonStyle.PRIMARY),
        ],
        [
            KeyboardButton(text="📦 My Orders", style=ButtonStyle.SUCCESS),
            KeyboardButton(text="💰 Wallet", style=ButtonStyle.SUCCESS),
        ],
        [
            KeyboardButton(text="👤 Profile", style=ButtonStyle.DANGER),
            KeyboardButton(text="📞 Support", style=ButtonStyle.DANGER),
        ],
    ]
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True, is_persistent=True)
