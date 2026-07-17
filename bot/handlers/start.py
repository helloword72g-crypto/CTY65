from aiogram import Router, F
from aiogram.filters import CommandStart
from aiogram.types import Message, CallbackQuery
from sqlalchemy import select, desc

from bot.config import config
from bot.db.engine import SessionLocal, get_or_create_user
from bot.db.models import Order, User
from bot.keyboards.reply import main_reply_keyboard
from bot.keyboards.inline import home_menu, profile_menu, orders_list_keyboard, home_button
from bot.utils.messaging import render
from bot.utils.settings_store import get_setting, get_welcome_media
from bot.utils.loyalty import is_vip_active
from bot.utils.flash_sale import get_active_flash_sale, time_left_str

router = Router(name="start")


async def home_text(user: User) -> str:
    base = await get_setting("welcome_text")
    sale = await get_active_flash_sale()
    sale_line = f"\n\n⚡ <b>{sale.title} — {sale.discount_percent:g}% OFF!</b> ⏱ {time_left_str(sale.ends_at)}" if sale else ""
    return (
        f"{base}{sale_line}\n\n"
        f"👛 Wallet: ₹{user.wallet_balance:g}  |  💎 Points: {user.reward_points}"
    )


async def show_home(event: Message | CallbackQuery, db_user: User) -> None:
    """
    Renders the home screen. If the admin has set a welcome video/photo via the
    Content Manager, we send it as a fresh media message (can't edit a text
    message into a media one); otherwise we use the normal edit-in-place text
    screen like every other nav action.
    """
    text = await home_text(db_user)
    kb = home_menu()
    media = await get_welcome_media()

    if isinstance(event, CallbackQuery):
        await event.answer()
        chat_send = event.message.answer_photo if media and media[0] == "photo" else event.message.answer_video
    else:
        chat_send = event.answer_photo if media and media[0] == "photo" else event.answer_video

    if media:
        _, file_id = media
        await chat_send(file_id, caption=text, reply_markup=kb)
    else:
        await render(event, text, kb)


@router.message(CommandStart())
async def cmd_start(message: Message):
    referral_code = None
    parts = message.text.split(maxsplit=1)
    if len(parts) > 1 and parts[1].startswith("ref_"):
        referral_code = parts[1].removeprefix("ref_")

    user = await get_or_create_user(
        telegram_id=message.from_user.id,
        username=message.from_user.username,
        full_name=message.from_user.full_name,
        referred_by_code=referral_code,
    )
    await message.answer(
        f"✅ Account ready. Use the menu below to navigate {config.BRAND_NAME}.",
        reply_markup=main_reply_keyboard(),
    )
    await show_home(message, user)


@router.message(F.text == "🏠 Home")
async def home_via_reply(message: Message, db_user: User):
    await show_home(message, db_user)


@router.callback_query(F.data == "nav:home")
async def home_via_callback(call: CallbackQuery, db_user: User):
    await show_home(call, db_user)


@router.message(F.text == "👤 Profile")
@router.callback_query(F.data == "nav:profile")
async def profile_screen(event, db_user: User):
    vip_badge = " ⭐👑" if is_vip_active(db_user) else ""
    vip_line = (
        f"Active until {db_user.vip_expires_at:%d %b %Y}" if is_vip_active(db_user) and db_user.vip_expires_at
        else "Not a member"
    )
    text = (
        f"👤 <b>Your Profile{vip_badge}</b>\n\n"
        f"Name: {db_user.full_name}\n"
        f"Username: @{db_user.username or '—'}\n"
        f"Telegram ID: <code>{db_user.telegram_id}</code>\n\n"
        f"👛 Wallet Balance: ₹{db_user.wallet_balance:g}\n"
        f"⭐ VIP Status: {vip_line}\n"
        f"📦 Total Orders: {db_user.total_orders}\n"
        f"💸 Total Spent: ₹{db_user.total_spent:g}\n"
        f"💎 Reward Points: {db_user.reward_points}\n"
        f"🔗 Referral Code: <code>{db_user.referral_code}</code>"
    )
    await render(event, text, profile_menu())


@router.message(F.text == "📦 My Orders")
@router.callback_query(F.data == "nav:orders")
async def my_orders(event, db_user: User):
    async with SessionLocal() as session:
        result = await session.execute(
            select(Order).where(Order.user_id == db_user.id).order_by(desc(Order.created_at)).limit(15)
        )
        orders = result.scalars().all()

    if not orders:
        await render(event, "📦 You have no orders yet. Tap Buy Now to place your first order!", home_button())
        return

    await render(event, "📦 <b>Your Recent Orders</b>\n\nTap an order to view live tracking.", orders_list_keyboard(orders))
