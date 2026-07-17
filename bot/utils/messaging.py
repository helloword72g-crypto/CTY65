from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup
from aiogram.exceptions import TelegramBadRequest


async def render(
    target: Message | CallbackQuery,
    text: str,
    keyboard: InlineKeyboardMarkup | None = None,
) -> Message | None:
    """
    Single entrypoint for showing a screen.
    - If called from a CallbackQuery, edits the existing message (no spam).
    - If called from a fresh Message (e.g. /start or reply-keyboard tap),
      sends a new message since there's nothing to edit.
    Always answers the callback query to clear the loading spinner.
    """
    if isinstance(target, CallbackQuery):
        await target.answer()
        try:
            return await target.message.edit_text(text, reply_markup=keyboard, disable_web_page_preview=True)
        except TelegramBadRequest as e:
            # message not modified / can't be edited (e.g. was a photo) -> fall back to a new message
            if "message is not modified" in str(e):
                return target.message
            return await target.message.answer(text, reply_markup=keyboard, disable_web_page_preview=True)
    else:
        return await target.answer(text, reply_markup=keyboard, disable_web_page_preview=True)
