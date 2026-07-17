from aiogram import Router, F
from aiogram.enums import ButtonStyle
from aiogram.types import CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import select

from bot.db.engine import SessionLocal
from bot.db.models import Product, GameType
from bot.keyboards.inline import more_menu, home_button, nav_row
from bot.utils.messaging import render
from bot.utils.settings_store import get_setting

router = Router(name="info")

GAME_LABELS = {
    GameType.BGMI: "🔫 BGMI UC",
    GameType.FREEFIRE: "🔥 Free Fire Diamond",
    GameType.GIFTCARD: "🎁 Gift Card",
}


@router.callback_query(F.data == "nav:more")
async def more_screen(call: CallbackQuery):
    await render(call, "☰ <b>More</b>\n\nEverything else you might need:", more_menu())


@router.callback_query(F.data == "nav:pricelist")
async def price_list(call: CallbackQuery):
    async with SessionLocal() as session:
        result = await session.execute(
            select(Product).where(Product.is_active == True).order_by(Product.game, Product.sort_order, Product.amount)
        )
        products = result.scalars().all()

    if not products:
        await render(call, "📋 No packages available right now.", home_button())
        return

    lines = ["📋 <b>Price List</b>\n"]
    current_game = None
    for p in products:
        if p.game != current_game:
            current_game = p.game
            lines.append(f"\n{GAME_LABELS.get(p.game, p.game.value)}")
        flag = " 🔥" if p.is_popular else ""
        lines.append(f"  {p.name} — ₹{p.price:g}{flag}")

    await render(call, "\n".join(lines), home_button())


@router.callback_query(F.data == "nav:terms")
async def terms_screen(call: CallbackQuery):
    text = await get_setting("terms_text")
    await render(call, text, home_button())


@router.callback_query(F.data == "nav:privacy")
async def privacy_screen(call: CallbackQuery):
    text = await get_setting("privacy_text")
    await render(call, text, home_button())


@router.callback_query(F.data == "nav:about")
async def about_screen(call: CallbackQuery):
    text = await get_setting("about_text")
    await render(call, text, home_button())


@router.callback_query(F.data == "nav:channel")
async def channel_screen(call: CallbackQuery):
    url = await get_setting("announcement_channel_url")
    b = InlineKeyboardBuilder()
    b.button(text="📢 Open Channel", url=url, style=ButtonStyle.PRIMARY)
    b.row(*nav_row())
    await render(
        call,
        "📢 <b>Join our Announcement Channel</b>\n\nGet notified about offers, flash sales, and updates first.",
        b.as_markup(),
    )
