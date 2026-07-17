from aiogram import Router, F
from aiogram.types import CallbackQuery

from bot.db.engine import SessionLocal
from bot.db.models import User
from bot.keyboards.inline import settings_menu, offers_menu
from bot.utils.settings_store import get_setting
from bot.utils.flash_sale import get_active_flash_sale, time_left_str
from bot.utils.messaging import render

router = Router(name="settings")


@router.callback_query(F.data == "nav:settings")
async def settings_home(call: CallbackQuery, db_user: User):
    text = (
        f"⚙️ <b>Settings</b>\n\n"
        f"Language: {'English' if db_user.language == 'en' else 'हिन्दी'}\n"
        f"Notifications: {'On' if db_user.notifications_enabled else 'Off'}"
    )
    await render(call, text, settings_menu(db_user))


@router.callback_query(F.data == "settings:toggle_lang")
async def toggle_lang(call: CallbackQuery, db_user: User):
    async with SessionLocal() as session:
        user_row = await session.get(User, db_user.id)
        user_row.language = "hi" if user_row.language == "en" else "en"
        new_lang = user_row.language
        await session.commit()
        await session.refresh(user_row)
        fresh_user = user_row
    await call.answer("✅ Language updated" if new_lang == "en" else "✅ भाषा अपडेट हो गई")
    await settings_home(call, fresh_user)


@router.callback_query(F.data == "settings:toggle_notif")
async def toggle_notif(call: CallbackQuery, db_user: User):
    async with SessionLocal() as session:
        user_row = await session.get(User, db_user.id)
        user_row.notifications_enabled = not user_row.notifications_enabled
        await session.commit()
        await session.refresh(user_row)
        fresh_user = user_row
    await call.answer("Preference updated")
    await settings_home(call, fresh_user)


@router.callback_query(F.data == "nav:offers")
async def offers_screen(call: CallbackQuery):
    text = await get_setting("offers_text")
    sale = await get_active_flash_sale()
    if sale:
        text = f"⚡ <b>{sale.title}</b> — {sale.discount_percent:g}% OFF! ⏱ {time_left_str(sale.ends_at)}\n\n{text}"
    await render(call, text, offers_menu())
