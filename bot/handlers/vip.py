import datetime as dt

from aiogram import Router, F
from aiogram.types import CallbackQuery

from bot.config import config
from bot.db.engine import SessionLocal
from bot.db.models import User, TxnType
from bot.keyboards.inline import vip_menu, home_button
from bot.utils.messaging import render
from bot.utils.wallet import deduct_wallet
from bot.utils.loyalty import is_vip_active

router = Router(name="vip")


@router.callback_query(F.data == "nav:vip")
async def vip_info(call: CallbackQuery, db_user: User):
    active = is_vip_active(db_user)
    expiry_line = (
        f"Active until: {db_user.vip_expires_at:%d %b %Y}" if active and db_user.vip_expires_at
        else "Not currently active"
    )
    text = (
        f"⭐ <b>VIP Membership</b>\n\n"
        f"• {config.VIP_DISCOUNT_PERCENT:g}% off every order\n"
        f"• Priority delivery queue\n"
        f"• Exclusive VIP-only offers\n"
        f"• Priority support\n\n"
        f"Price: ₹{config.VIP_PRICE:g} / 30 days\n"
        f"Status: {expiry_line}"
    )
    await render(call, text, vip_menu(active))


@router.callback_query(F.data == "vip:buy")
async def vip_buy(call: CallbackQuery, db_user: User):
    if db_user.wallet_balance < config.VIP_PRICE:
        await call.answer(
            f"Insufficient wallet balance. Add ₹{config.VIP_PRICE - db_user.wallet_balance:g} more to your wallet first.",
            show_alert=True,
        )
        return

    await deduct_wallet(db_user.id, config.VIP_PRICE, TxnType.VIP_PURCHASE, "VIP membership (30 days)")

    async with SessionLocal() as session:
        user_row = await session.get(User, db_user.id)
        base = user_row.vip_expires_at if (user_row.vip_expires_at and user_row.vip_expires_at > dt.datetime.utcnow()) else dt.datetime.utcnow()
        user_row.vip_expires_at = base + dt.timedelta(days=30)
        user_row.is_vip = True
        new_expiry = user_row.vip_expires_at
        await session.commit()

    await render(
        call,
        f"⭐ <b>VIP activated!</b>\n\nValid until {new_expiry:%d %b %Y}. Enjoy {config.VIP_DISCOUNT_PERCENT:g}% off on every order.",
        home_button(),
    )
