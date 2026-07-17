import time
from typing import Callable, Awaitable, Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, Message, CallbackQuery

from bot.config import config


class ThrottlingMiddleware(BaseMiddleware):
    """Simple per-user rate limiter to prevent spam-tapping buttons / flooding commands."""

    def __init__(self, rate: float = config.RATE_LIMIT_SECONDS):
        self.rate = rate
        self._last_seen: dict[int, float] = {}

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user = None
        if isinstance(event, (Message, CallbackQuery)):
            user = event.from_user

        if user:
            now = time.monotonic()
            last = self._last_seen.get(user.id, 0)
            if now - last < self.rate:
                if isinstance(event, CallbackQuery):
                    await event.answer("⏳ Slow down a little...", show_alert=False)
                return
            self._last_seen[user.id] = now

        return await handler(event, data)


class BannedUserMiddleware(BaseMiddleware):
    """Blocks banned users from using the bot."""

    async def __call__(self, handler, event: TelegramObject, data: dict[str, Any]) -> Any:
        user_row = data.get("db_user")
        if user_row is not None and user_row.is_banned:
            if isinstance(event, CallbackQuery):
                await event.answer("🚫 Your account has been restricted. Contact support.", show_alert=True)
            elif isinstance(event, Message):
                await event.answer("🚫 Your account has been restricted. Contact support.")
            return
        return await handler(event, data)
