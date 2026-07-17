import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand

from bot.config import config
from bot.db.engine import init_db
from bot.utils.middlewares import ThrottlingMiddleware, BannedUserMiddleware
from bot.utils.user_loader import UserLoaderMiddleware

from bot.handlers import start, buy, wallet, support, vip, settings, reviews, info, gamification
from bot.handlers.admin import panel as admin_panel
from bot.handlers.admin import content as admin_content
from bot.handlers.admin import moderation as admin_moderation
from bot.handlers.admin import promotions as admin_promotions

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
logger = logging.getLogger(__name__)


async def set_bot_commands(bot: Bot) -> None:
    await bot.set_my_commands([
        BotCommand(command="start", description="🏠 Home"),
        BotCommand(command="admin", description="🛠 Admin Panel (admins only)"),
    ])


async def main() -> None:
    if not config.BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN env var is not set.")

    await init_db()

    bot = Bot(token=config.BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher(storage=MemoryStorage())

    # Order matters: load user -> throttle -> block if banned -> handlers.
    # Registered per-observer (not on dp.update) since outer middleware on dp.update
    # receives the raw Update wrapper, not the unwrapped Message/CallbackQuery.
    for observer in (dp.message, dp.callback_query):
        observer.middleware(UserLoaderMiddleware())
        observer.middleware(ThrottlingMiddleware())
        observer.middleware(BannedUserMiddleware())

    dp.include_router(admin_content.router)
    dp.include_router(admin_moderation.router)
    dp.include_router(admin_promotions.router)
    dp.include_router(admin_panel.router)
    dp.include_router(start.router)
    dp.include_router(buy.router)
    dp.include_router(wallet.router)
    dp.include_router(support.router)
    dp.include_router(vip.router)
    dp.include_router(settings.router)
    dp.include_router(reviews.router)
    dp.include_router(info.router)
    dp.include_router(gamification.router)

    logger.info("Bot starting...")
    await bot.delete_webhook(drop_pending_updates=True)
    await set_bot_commands(bot)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
