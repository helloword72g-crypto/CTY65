from typing import Callable, Awaitable, Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, Message, CallbackQuery
from sqlalchemy import select

from bot.db.engine import SessionLocal
from bot.db.models import User


class UserLoaderMiddleware(BaseMiddleware):
    """Ensures every incoming update has a bot.db.models.User attached as data['db_user']."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        tg_user = None
        if isinstance(event, (Message, CallbackQuery)):
            tg_user = event.from_user

        if tg_user:
            async with SessionLocal() as session:
                result = await session.execute(select(User).where(User.telegram_id == tg_user.id))
                db_user = result.scalar_one_or_none()
                data["db_user"] = db_user

        return await handler(event, data)
