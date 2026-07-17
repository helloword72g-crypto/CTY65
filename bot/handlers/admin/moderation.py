from datetime import datetime

from aiogram import Router, F, Bot
from aiogram.enums import ButtonStyle
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import select, desc, or_

from bot.config import config
from bot.db.engine import SessionLocal
from bot.db.models import User, SupportTicket, Review
from bot.states.flows import AdminFlow

router = Router(name="admin_moderation")


def is_admin(user: User | None) -> bool:
    return bool(user and (user.is_admin or user.telegram_id in config.ADMIN_IDS))


def ticket_action_kb(ticket_id: int, status: str):
    b = InlineKeyboardBuilder()
    b.button(text="💬 Reply", callback_data=f"admin:ticket:reply:{ticket_id}", style=ButtonStyle.PRIMARY)
    if status == "open":
        b.button(text="✅ Close", callback_data=f"admin:ticket:close:{ticket_id}", style=ButtonStyle.SUCCESS)
    b.adjust(2)
    return b.as_markup()


# ---------- Support tickets ----------

@router.callback_query(F.data == "admin:tickets:open")
async def admin_open_tickets(call: CallbackQuery, db_user: User):
    if not is_admin(db_user):
        await call.answer("Not authorized.", show_alert=True)
        return

    async with SessionLocal() as session:
        result = await session.execute(
            select(SupportTicket).where(SupportTicket.status == "open")
            .order_by(desc(SupportTicket.created_at)).limit(10)
        )
        tickets = result.scalars().all()

    if not tickets:
        await call.answer()
        await call.message.answer("✅ No open support tickets.")
        return

    await call.answer()
    for t in tickets:
        async with SessionLocal() as session:
            buyer = await session.get(User, t.user_id)
        text = (
            f"🎫 <b>Ticket #{t.id}</b> — {t.subject}\n"
            f"👤 {buyer.full_name} (@{buyer.username or '—'}, id {buyer.telegram_id})\n\n"
            f"{t.message}"
        )
        await call.message.answer(text, reply_markup=ticket_action_kb(t.id, t.status))


@router.callback_query(F.data.startswith("admin:ticket:reply:"))
async def admin_ticket_reply_prompt(call: CallbackQuery, db_user: User, state: FSMContext):
    if not is_admin(db_user):
        await call.answer("Not authorized.", show_alert=True)
        return
    ticket_id = int(call.data.split(":")[3])
    await state.set_state(AdminFlow.entering_ticket_reply)
    await state.update_data(ticket_id=ticket_id)
    await call.answer()
    await call.message.answer(f"💬 Type your reply to ticket #{ticket_id}:")


@router.message(AdminFlow.entering_ticket_reply)
async def admin_ticket_reply_send(message: Message, db_user: User, state: FSMContext, bot: Bot):
    if not is_admin(db_user):
        return
    if not message.text:
        await message.answer("⚠️ Please send a text reply.")
        return
    data = await state.get_data()
    ticket_id = data["ticket_id"]

    async with SessionLocal() as session:
        ticket = await session.get(SupportTicket, ticket_id)
        if not ticket:
            await message.answer("Ticket not found.")
            await state.clear()
            return
        ticket.admin_reply = message.text
        ticket.replied_at = datetime.utcnow()
        await session.commit()
        buyer = await session.get(User, ticket.user_id)

    await state.clear()
    await message.answer(f"✅ Reply sent for ticket #{ticket_id}.")
    try:
        await bot.send_message(
            buyer.telegram_id,
            f"💬 <b>Support replied to your ticket #{ticket_id}</b> ({ticket.subject}):\n\n{message.text}",
        )
    except Exception:
        pass


@router.callback_query(F.data.startswith("admin:ticket:close:"))
async def admin_ticket_close(call: CallbackQuery, db_user: User, bot: Bot):
    if not is_admin(db_user):
        await call.answer("Not authorized.", show_alert=True)
        return
    ticket_id = int(call.data.split(":")[3])
    async with SessionLocal() as session:
        ticket = await session.get(SupportTicket, ticket_id)
        if not ticket:
            await call.answer("Not found.", show_alert=True)
            return
        ticket.status = "closed"
        await session.commit()
        buyer = await session.get(User, ticket.user_id)

    await call.answer(f"Ticket #{ticket_id} closed.")
    try:
        await bot.send_message(buyer.telegram_id, f"✅ Your support ticket #{ticket_id} has been closed.")
    except Exception:
        pass


# ---------- User search / ban ----------

def user_card_kb(target: User):
    b = InlineKeyboardBuilder()
    if target.is_banned:
        b.button(text="🔓 Unban User", callback_data=f"admin:user:unban:{target.id}", style=ButtonStyle.SUCCESS)
    else:
        b.button(text="🚫 Ban User", callback_data=f"admin:user:ban:{target.id}", style=ButtonStyle.DANGER)
    b.adjust(1)
    return b.as_markup()


@router.callback_query(F.data == "admin:users:search")
async def admin_user_search_prompt(call: CallbackQuery, db_user: User, state: FSMContext):
    if not is_admin(db_user):
        await call.answer("Not authorized.", show_alert=True)
        return
    await state.set_state(AdminFlow.entering_user_search)
    await call.answer()
    await call.message.answer("🔎 Send the user's Telegram numeric ID or @username:")


@router.message(AdminFlow.entering_user_search)
async def admin_user_search_result(message: Message, db_user: User, state: FSMContext):
    if not is_admin(db_user):
        return
    query = (message.text or "").strip().lstrip("@")
    await state.clear()

    async with SessionLocal() as session:
        conditions = [User.username == query]
        if query.isdigit():
            conditions.append(User.telegram_id == int(query))
        result = await session.execute(select(User).where(or_(*conditions)))
        target = result.scalar_one_or_none()

    if not target:
        await message.answer("⚠️ No user found with that ID/username.")
        return

    text = (
        f"👤 <b>{target.full_name}</b> (@{target.username or '—'})\n"
        f"Telegram ID: <code>{target.telegram_id}</code>\n\n"
        f"👛 Wallet: ₹{target.wallet_balance:g}\n"
        f"⭐ VIP: {'Active' if target.is_vip else 'No'}\n"
        f"📦 Orders: {target.total_orders} | 💸 Spent: ₹{target.total_spent:g}\n"
        f"💎 Points: {target.reward_points}\n"
        f"🚫 Banned: {'Yes' if target.is_banned else 'No'}"
    )
    await message.answer(text, reply_markup=user_card_kb(target))


@router.callback_query(F.data.startswith("admin:user:ban:"))
async def admin_user_ban(call: CallbackQuery, db_user: User, bot: Bot):
    if not is_admin(db_user):
        await call.answer("Not authorized.", show_alert=True)
        return
    target_id = int(call.data.split(":")[3])
    async with SessionLocal() as session:
        target = await session.get(User, target_id)
        if not target:
            await call.answer("Not found.", show_alert=True)
            return
        target.is_banned = True
        await session.commit()
        tg_id = target.telegram_id
        target_snapshot = target

    await call.answer("User banned.")
    await call.message.edit_reply_markup(reply_markup=user_card_kb(target_snapshot))
    try:
        await bot.send_message(tg_id, "🚫 Your account has been restricted. Contact support if you think this is a mistake.")
    except Exception:
        pass


@router.callback_query(F.data.startswith("admin:user:unban:"))
async def admin_user_unban(call: CallbackQuery, db_user: User, bot: Bot):
    if not is_admin(db_user):
        await call.answer("Not authorized.", show_alert=True)
        return
    target_id = int(call.data.split(":")[3])
    async with SessionLocal() as session:
        target = await session.get(User, target_id)
        if not target:
            await call.answer("Not found.", show_alert=True)
            return
        target.is_banned = False
        await session.commit()
        tg_id = target.telegram_id
        target_snapshot = target

    await call.answer("User unbanned.")
    await call.message.edit_reply_markup(reply_markup=user_card_kb(target_snapshot))
    try:
        await bot.send_message(tg_id, "✅ Your account access has been restored.")
    except Exception:
        pass


# ---------- Review approval ----------

def review_approve_kb(review_id: int):
    b = InlineKeyboardBuilder()
    b.button(text="✅ Approve", callback_data=f"admin:review:approve:{review_id}", style=ButtonStyle.SUCCESS)
    b.button(text="🗑 Delete", callback_data=f"admin:review:delete:{review_id}", style=ButtonStyle.DANGER)
    b.adjust(2)
    return b.as_markup()


@router.callback_query(F.data == "admin:reviews:pending")
async def admin_pending_reviews(call: CallbackQuery, db_user: User):
    if not is_admin(db_user):
        await call.answer("Not authorized.", show_alert=True)
        return

    async with SessionLocal() as session:
        result = await session.execute(
            select(Review).where(Review.is_approved == False).order_by(desc(Review.created_at)).limit(10)
        )
        reviews = result.scalars().all()

    if not reviews:
        await call.answer()
        await call.message.answer("✅ No reviews awaiting approval.")
        return

    await call.answer()
    for r in reviews:
        caption = f"{'⭐' * r.rating}" + (f" — {r.text}" if r.text else "")
        if r.photo_file_id:
            await call.message.answer_photo(r.photo_file_id, caption=caption, reply_markup=review_approve_kb(r.id))
        elif r.video_file_id:
            await call.message.answer_video(r.video_file_id, caption=caption, reply_markup=review_approve_kb(r.id))
        else:
            await call.message.answer(caption or "(no comment)", reply_markup=review_approve_kb(r.id))


@router.callback_query(F.data.startswith("admin:review:approve:"))
async def admin_review_approve(call: CallbackQuery, db_user: User):
    if not is_admin(db_user):
        await call.answer("Not authorized.", show_alert=True)
        return
    review_id = int(call.data.split(":")[3])
    async with SessionLocal() as session:
        review = await session.get(Review, review_id)
        if not review:
            await call.answer("Not found.", show_alert=True)
            return
        review.is_approved = True
        await session.commit()
    await call.answer("Review approved.")


@router.callback_query(F.data.startswith("admin:review:delete:"))
async def admin_review_delete(call: CallbackQuery, db_user: User):
    if not is_admin(db_user):
        await call.answer("Not authorized.", show_alert=True)
        return
    review_id = int(call.data.split(":")[3])
    async with SessionLocal() as session:
        review = await session.get(Review, review_id)
        if review:
            await session.delete(review)
            await session.commit()
    await call.answer("Review deleted.")
