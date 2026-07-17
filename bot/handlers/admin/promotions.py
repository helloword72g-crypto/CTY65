import datetime as dt

from aiogram import Router, F
from aiogram.enums import ButtonStyle
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import update

from bot.config import config
from bot.db.engine import SessionLocal
from bot.db.models import User, FlashSale
from bot.states.flows import AdminFlow
from bot.utils.messaging import render
from bot.utils.flash_sale import get_active_flash_sale, time_left_str
from bot.utils.settings_store import get_setting, set_setting

router = Router(name="admin_promotions")


def is_admin(user: User | None) -> bool:
    return bool(user and (user.is_admin or user.telegram_id in config.ADMIN_IDS))


def flash_sale_kb(active: bool):
    b = InlineKeyboardBuilder()
    if active:
        b.button(text="🛑 Stop Flash Sale", callback_data="admin:flashsale:stop", style=ButtonStyle.DANGER)
    else:
        b.button(text="⚡ Start Flash Sale", callback_data="admin:flashsale:start", style=ButtonStyle.SUCCESS)
    b.button(text="⬅️ Back", callback_data="admin:dashboard")
    b.adjust(1)
    return b.as_markup()


@router.callback_query(F.data == "admin:flashsale")
async def flash_sale_screen(call: CallbackQuery, db_user: User):
    if not is_admin(db_user):
        await call.answer("Not authorized.", show_alert=True)
        return
    sale = await get_active_flash_sale()
    if sale:
        text = (
            f"⚡ <b>Flash Sale Active</b>\n\n"
            f"{sale.title}\n"
            f"Discount: {sale.discount_percent:g}% off every order\n"
            f"⏱ {time_left_str(sale.ends_at)}"
        )
    else:
        text = "⚡ <b>Flash Sale</b>\n\nNo active flash sale right now."
    await render(call, text, flash_sale_kb(bool(sale)))


@router.callback_query(F.data == "admin:flashsale:start")
async def flash_sale_start_prompt(call: CallbackQuery, db_user: User, state: FSMContext):
    if not is_admin(db_user):
        await call.answer("Not authorized.", show_alert=True)
        return
    await state.set_state(AdminFlow.entering_flash_sale)
    await call.answer()
    await call.message.answer(
        "⚡ <b>Start Flash Sale</b>\n\nSend as: <code>PERCENT HOURS</code>\n"
        "Example: <code>20 6</code> = 20% off for the next 6 hours"
    )


@router.message(AdminFlow.entering_flash_sale)
async def flash_sale_create(message: Message, db_user: User, state: FSMContext):
    if not is_admin(db_user):
        return
    parts = (message.text or "").split()
    if len(parts) != 2:
        await message.answer("⚠️ Format: PERCENT HOURS — e.g. 20 6")
        return
    try:
        percent, hours = float(parts[0]), float(parts[1])
    except ValueError:
        await message.answer("⚠️ Both values must be numbers.")
        return
    if not (0 < percent <= 90) or hours <= 0:
        await message.answer("⚠️ Percent must be 1-90 and hours must be positive.")
        return

    async with SessionLocal() as session:
        await session.execute(update(FlashSale).values(is_active=False))
        session.add(FlashSale(
            title=f"{percent:g}% OFF Flash Sale",
            discount_percent=percent,
            ends_at=dt.datetime.utcnow() + dt.timedelta(hours=hours),
            is_active=True,
        ))
        await session.commit()

    await state.clear()
    await message.answer(f"⚡ Flash sale started: {percent:g}% off for {hours:g} hours!")


@router.callback_query(F.data == "admin:flashsale:stop")
async def flash_sale_stop(call: CallbackQuery, db_user: User):
    if not is_admin(db_user):
        await call.answer("Not authorized.", show_alert=True)
        return
    async with SessionLocal() as session:
        await session.execute(update(FlashSale).values(is_active=False))
        await session.commit()
    await call.answer("Flash sale stopped.")
    await flash_sale_screen(call, db_user)


# ---------- Maintenance mode ----------

def maintenance_kb(is_on: bool):
    b = InlineKeyboardBuilder()
    if is_on:
        b.button(text="✅ Turn OFF Maintenance Mode", callback_data="admin:maintenance:toggle", style=ButtonStyle.SUCCESS)
    else:
        b.button(text="🔧 Turn ON Maintenance Mode", callback_data="admin:maintenance:toggle", style=ButtonStyle.DANGER)
    b.button(text="⬅️ Back", callback_data="admin:dashboard")
    b.adjust(1)
    return b.as_markup()


@router.callback_query(F.data == "admin:maintenance")
async def maintenance_screen(call: CallbackQuery, db_user: User):
    if not is_admin(db_user):
        await call.answer("Not authorized.", show_alert=True)
        return
    is_on = (await get_setting("maintenance_mode")) == "on"
    text = (
        f"🔧 <b>Maintenance Mode</b>\n\n"
        f"Status: {'🔴 ON — buying is paused for users' if is_on else '🟢 OFF — store is open'}\n\n"
        f"When ON, regular users see a maintenance message instead of the buy flow. "
        f"Admins can still test everything normally."
    )
    await render(call, text, maintenance_kb(is_on))


@router.callback_query(F.data == "admin:maintenance:toggle")
async def maintenance_toggle(call: CallbackQuery, db_user: User):
    if not is_admin(db_user):
        await call.answer("Not authorized.", show_alert=True)
        return
    is_on = (await get_setting("maintenance_mode")) == "on"
    await set_setting("maintenance_mode", "off" if is_on else "on")
    await call.answer("Maintenance mode " + ("disabled" if is_on else "enabled"))
    await maintenance_screen(call, db_user)
