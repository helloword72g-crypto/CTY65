from datetime import datetime

from aiogram import Router, F, Bot
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery
from aiogram.enums import ButtonStyle
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import select, func, desc

from bot.config import config
from bot.db.engine import SessionLocal
from bot.db.models import (
    User, Order, OrderStatus, Product, WalletTopup, TopupStatus, Coupon, TxnType, GameType,
)
from bot.keyboards.inline import review_prompt_kb, admin_topup_review_kb, admin_product_row_kb
from bot.states.flows import AdminFlow
from bot.utils.messaging import render
from bot.utils.wallet import credit_wallet
from bot.utils.loyalty import award_completion_rewards, is_vip_active

router = Router(name="admin")


def is_admin(user: User | None) -> bool:
    return bool(user and (user.is_admin or user.telegram_id in config.ADMIN_IDS))


def admin_menu():
    b = InlineKeyboardBuilder()
    b.button(text="📊 Dashboard", callback_data="admin:dashboard")
    b.button(text="🏆 Top Customers", callback_data="admin:top_customers")
    b.button(text="🧾 Pending Orders", callback_data="admin:orders:pending")
    b.button(text="💰 Pending Top-ups", callback_data="admin:topups:pending")
    b.button(text="🎫 Support Tickets", callback_data="admin:tickets:open")
    b.button(text="🌟 Pending Reviews", callback_data="admin:reviews:pending")
    b.button(text="🔎 Find User", callback_data="admin:users:search")
    b.button(text="📦 Products", callback_data="admin:products")
    b.button(text="🏷️ Create Coupon", callback_data="admin:coupon:new")
    b.button(text="⚡ Flash Sale", callback_data="admin:flashsale")
    b.button(text="🔧 Maintenance Mode", callback_data="admin:maintenance")
    b.button(text="🎨 Content Manager", callback_data="admin:content")
    b.button(text="📢 Broadcast", callback_data="admin:broadcast")
    b.adjust(2)
    return b.as_markup()


def order_review_kb(order_id: int):
    b = InlineKeyboardBuilder()
    b.button(text="✅ Approve & Process", callback_data=f"admin:order:approve:{order_id}", style=ButtonStyle.PRIMARY)
    b.button(text="⚙️ Mark Completed", callback_data=f"admin:order:complete:{order_id}", style=ButtonStyle.SUCCESS)
    b.button(text="❌ Reject / Cancel", callback_data=f"admin:order:reject:{order_id}", style=ButtonStyle.DANGER)
    b.adjust(1)
    return b.as_markup()


@router.message(Command("admin"))
async def admin_home(message: Message, db_user: User):
    if not is_admin(db_user):
        await message.answer("🚫 You don't have admin access.")
        return
    await render(message, "🛠 <b>Admin Panel</b>", admin_menu())


@router.callback_query(F.data == "admin:dashboard")
async def admin_dashboard(call: CallbackQuery, db_user: User):
    if not is_admin(db_user):
        await call.answer("Not authorized.", show_alert=True)
        return

    now = datetime.utcnow()
    today_start = datetime(now.year, now.month, now.day)
    month_start = datetime(now.year, now.month, 1)

    async with SessionLocal() as session:
        total_users = (await session.execute(select(func.count(User.id)))).scalar_one()
        total_orders = (await session.execute(select(func.count(Order.id)))).scalar_one()
        completed_orders = (await session.execute(
            select(func.count(Order.id)).where(Order.status == OrderStatus.COMPLETED)
        )).scalar_one()
        revenue = (await session.execute(
            select(func.coalesce(func.sum(Order.final_price), 0.0)).where(Order.status == OrderStatus.COMPLETED)
        )).scalar_one()
        pending = (await session.execute(
            select(func.count(Order.id)).where(Order.status == OrderStatus.PAYMENT_VERIFICATION)
        )).scalar_one()
        pending_topups = (await session.execute(
            select(func.count(WalletTopup.id)).where(WalletTopup.status == TopupStatus.PENDING)
        )).scalar_one()
        vip_users = (await session.execute(
            select(func.count(User.id)).where(User.is_vip == True)
        )).scalar_one()

        orders_today = (await session.execute(
            select(func.count(Order.id)).where(Order.created_at >= today_start)
        )).scalar_one()
        revenue_today = (await session.execute(
            select(func.coalesce(func.sum(Order.final_price), 0.0))
            .where(Order.status == OrderStatus.COMPLETED, Order.created_at >= today_start)
        )).scalar_one()
        orders_month = (await session.execute(
            select(func.count(Order.id)).where(Order.created_at >= month_start)
        )).scalar_one()
        revenue_month = (await session.execute(
            select(func.coalesce(func.sum(Order.final_price), 0.0))
            .where(Order.status == OrderStatus.COMPLETED, Order.created_at >= month_start)
        )).scalar_one()
        new_users_today = (await session.execute(
            select(func.count(User.id)).where(User.created_at >= today_start)
        )).scalar_one()

    avg_order_value = round(revenue / completed_orders, 2) if completed_orders else 0
    conversion_rate = round((completed_orders / total_users) * 100, 1) if total_users else 0

    text = (
        f"📊 <b>Dashboard</b>\n\n"
        f"👥 Total Users: {total_users} (🆕 {new_users_today} today)\n"
        f"⭐ VIP Users: {vip_users}\n"
        f"📦 Total Orders: {total_orders} ({completed_orders} completed)\n"
        f"💰 Total Revenue: ₹{revenue:g}\n\n"
        f"<b>Today:</b> {orders_today} orders, ₹{revenue_today:g} revenue\n"
        f"<b>This Month:</b> {orders_month} orders, ₹{revenue_month:g} revenue\n\n"
        f"📈 Avg Order Value: ₹{avg_order_value:g}\n"
        f"📈 Conversion Rate: {conversion_rate:g}% (completed orders ÷ total users)\n\n"
        f"🧾 Pending Verification: {pending}\n"
        f"💳 Pending Top-ups: {pending_topups}"
    )
    await render(call, text, admin_menu())


@router.callback_query(F.data == "admin:top_customers")
async def admin_top_customers(call: CallbackQuery, db_user: User):
    if not is_admin(db_user):
        await call.answer("Not authorized.", show_alert=True)
        return
    async with SessionLocal() as session:
        result = await session.execute(
            select(User).where(User.total_spent > 0).order_by(desc(User.total_spent)).limit(10)
        )
        top_users = result.scalars().all()

    if not top_users:
        await render(call, "🏆 No customer spending data yet.", admin_menu())
        return

    lines = ["🏆 <b>Top Customers</b>\n"]
    for i, u in enumerate(top_users, 1):
        lines.append(f"{i}. {u.full_name} (@{u.username or '—'}) — ₹{u.total_spent:g} ({u.total_orders} orders)")
    await render(call, "\n".join(lines), admin_menu())


# ---------- Orders queue ----------

@router.callback_query(F.data == "admin:orders:pending")
async def admin_pending_orders(call: CallbackQuery, db_user: User):
    if not is_admin(db_user):
        await call.answer("Not authorized.", show_alert=True)
        return

    async with SessionLocal() as session:
        result = await session.execute(
            select(Order).where(Order.status == OrderStatus.PAYMENT_VERIFICATION)
            .order_by(desc(Order.created_at)).limit(10)
        )
        orders = result.scalars().all()

    if not orders:
        await render(call, "✅ No orders pending verification.", admin_menu())
        return

    await call.answer()
    for o in orders:
        async with SessionLocal() as session:
            buyer = await session.get(User, o.user_id)
        vip_tag = " ⭐VIP" if is_vip_active(buyer) else ""
        text = (
            f"🧾 <b>Order #{o.id}</b>{vip_tag}\n"
            f"👤 {buyer.full_name} (@{buyer.username or '—'})\n"
            f"📦 {o.package_name} — ₹{o.final_price:g}\n"
            f"🆔 Player ID: <code>{o.player_id}</code>\n"
            f"💳 Method: {o.payment_method} | UTR: {o.utr_number or '—'}"
        )
        if o.screenshot_file_id:
            await call.message.answer_photo(o.screenshot_file_id, caption=text, reply_markup=order_review_kb(o.id))
        else:
            await call.message.answer(text, reply_markup=order_review_kb(o.id))


@router.callback_query(F.data.startswith("admin:order:"))
async def admin_order_action(call: CallbackQuery, db_user: User, bot: Bot):
    if not is_admin(db_user):
        await call.answer("Not authorized.", show_alert=True)
        return

    _, _, action, order_id_str = call.data.split(":")
    order_id = int(order_id_str)

    status_map = {
        "approve": OrderStatus.PROCESSING,
        "complete": OrderStatus.COMPLETED,
        "reject": OrderStatus.CANCELLED,
    }
    new_status = status_map[action]

    async with SessionLocal() as session:
        order = await session.get(Order, order_id)
        if not order:
            await call.answer("Order not found.", show_alert=True)
            return
        order.status = new_status
        if new_status == OrderStatus.COMPLETED:
            user_row = await session.get(User, order.user_id)
            user_row.total_spent += order.final_price
        await session.commit()
        buyer = await session.get(User, order.user_id)

    await call.answer(f"Order #{order_id} → {new_status.value}")

    try:
        await bot.send_message(
            buyer.telegram_id,
            f"📦 Your order #{order_id} status updated: <b>{new_status.value.replace('_', ' ').title()}</b>",
        )
    except Exception:
        pass  # user may have blocked the bot

    if new_status == OrderStatus.COMPLETED:
        # credit reward points + first-order referral cashback (idempotent)
        await award_completion_rewards(order_id)
        try:
            await bot.send_message(
                buyer.telegram_id,
                "🌟 How was your order? Rate it:",
                reply_markup=review_prompt_kb(order_id),
            )
        except Exception:
            pass


# ---------- Wallet top-up queue ----------

@router.callback_query(F.data == "admin:topups:pending")
async def admin_pending_topups(call: CallbackQuery, db_user: User):
    if not is_admin(db_user):
        await call.answer("Not authorized.", show_alert=True)
        return

    async with SessionLocal() as session:
        result = await session.execute(
            select(WalletTopup).where(WalletTopup.status == TopupStatus.PENDING)
            .order_by(desc(WalletTopup.created_at)).limit(10)
        )
        topups = result.scalars().all()

    if not topups:
        await render(call, "✅ No pending top-up requests.", admin_menu())
        return

    await call.answer()
    for t in topups:
        buyer = None
        async with SessionLocal() as session:
            buyer = await session.get(User, t.user_id)
        text = (
            f"💰 <b>Top-up #{t.id}</b>\n"
            f"👤 {buyer.full_name} (@{buyer.username or '—'})\n"
            f"Amount: ₹{t.amount:g}\n"
            f"UTR: {t.utr_number or '—'}"
        )
        if t.screenshot_file_id:
            await call.message.answer_photo(t.screenshot_file_id, caption=text, reply_markup=admin_topup_review_kb(t.id))
        else:
            await call.message.answer(text, reply_markup=admin_topup_review_kb(t.id))


@router.callback_query(F.data.startswith("admin:topup:"))
async def admin_topup_action(call: CallbackQuery, db_user: User, bot: Bot):
    if not is_admin(db_user):
        await call.answer("Not authorized.", show_alert=True)
        return

    _, _, action, topup_id_str = call.data.split(":")
    topup_id = int(topup_id_str)

    async with SessionLocal() as session:
        topup = await session.get(WalletTopup, topup_id)
        if not topup or topup.status != TopupStatus.PENDING:
            await call.answer("Already processed or not found.", show_alert=True)
            return
        buyer = await session.get(User, topup.user_id)
        topup.status = TopupStatus.APPROVED if action == "approve" else TopupStatus.REJECTED
        await session.commit()
        buyer_id, amount = buyer.id, topup.amount
        buyer_tg_id = buyer.telegram_id

    if action == "approve":
        await credit_wallet(buyer_id, amount, TxnType.ADD_MONEY, f"Wallet top-up #{topup_id} approved")
        msg = f"✅ Your wallet top-up of ₹{amount:g} has been approved and credited!"
    else:
        msg = f"❌ Your wallet top-up request of ₹{amount:g} was rejected. Contact support if this seems wrong."

    await call.answer(f"Top-up #{topup_id} {action}d")
    try:
        await bot.send_message(buyer_tg_id, msg)
    except Exception:
        pass


# ---------- Coupons ----------

@router.callback_query(F.data == "admin:coupon:new")
async def admin_coupon_new(call: CallbackQuery, db_user: User, state: FSMContext):
    if not is_admin(db_user):
        await call.answer("Not authorized.", show_alert=True)
        return
    await state.set_state(AdminFlow.entering_coupon)
    await render(
        call,
        "🏷️ <b>Create Coupon</b>\n\nSend as: <code>CODE PERCENT FLAT MAX_USES</code>\n"
        "Example: <code>WELCOME10 10 0 100</code> (10% off, no flat discount, 100 uses)",
        admin_menu(),
    )


@router.message(AdminFlow.entering_coupon)
async def admin_coupon_create(message: Message, db_user: User, state: FSMContext):
    if not is_admin(db_user):
        return
    parts = (message.text or "").split()
    if len(parts) != 4:
        await message.answer("⚠️ Format: CODE PERCENT FLAT MAX_USES — e.g. WELCOME10 10 0 100")
        return
    code, percent_s, flat_s, max_uses_s = parts
    try:
        percent, flat, max_uses = float(percent_s), float(flat_s), int(max_uses_s)
    except ValueError:
        await message.answer("⚠️ Percent/flat must be numbers, max uses must be an integer.")
        return

    async with SessionLocal() as session:
        existing = (await session.execute(select(Coupon).where(Coupon.code == code.upper()))).scalar_one_or_none()
        if existing:
            await message.answer("⚠️ A coupon with this code already exists.")
            return
        session.add(Coupon(
            code=code.upper(), discount_percent=percent, discount_flat=flat,
            max_uses=max_uses, is_active=True,
        ))
        await session.commit()

    await state.clear()
    await message.answer(f"✅ Coupon <b>{code.upper()}</b> created ({percent:g}% + ₹{flat:g} off, {max_uses} uses).")


# ---------- Products ----------

@router.callback_query(F.data == "admin:products")
async def admin_products(call: CallbackQuery, db_user: User):
    if not is_admin(db_user):
        await call.answer("Not authorized.", show_alert=True)
        return
    async with SessionLocal() as session:
        result = await session.execute(select(Product).order_by(Product.game, Product.sort_order))
        products = result.scalars().all()

    if not products:
        await render(call, "📦 No products yet.", admin_menu())
        return

    await call.answer()
    for p in products:
        flag = "🟢 Active" if p.is_active else "🔴 Inactive"
        text = f"#{p.id} <b>{p.name}</b> — ₹{p.price:g} ({p.game.value}) — {flag}"
        await call.message.answer(text, reply_markup=admin_product_row_kb(p))
    await call.message.answer("Tap a product's button to toggle it, or add a new one:",
                               reply_markup=_add_product_kb())


def _add_product_kb():
    b = InlineKeyboardBuilder()
    b.button(text="➕ Add Product", callback_data="admin:product:add", style=ButtonStyle.SUCCESS)
    b.adjust(1)
    return b.as_markup()


@router.callback_query(F.data.startswith("admin:product:toggle:"))
async def admin_product_toggle(call: CallbackQuery, db_user: User):
    if not is_admin(db_user):
        await call.answer("Not authorized.", show_alert=True)
        return
    product_id = int(call.data.split(":")[3])
    async with SessionLocal() as session:
        product = await session.get(Product, product_id)
        if not product:
            await call.answer("Not found.", show_alert=True)
            return
        product.is_active = not product.is_active
        new_state = product.is_active
        await session.commit()
    await call.answer(f"{'Activated' if new_state else 'Deactivated'} #{product_id}")


@router.callback_query(F.data == "admin:product:add")
async def admin_product_add_prompt(call: CallbackQuery, db_user: User, state: FSMContext):
    if not is_admin(db_user):
        await call.answer("Not authorized.", show_alert=True)
        return
    await state.set_state(AdminFlow.entering_new_product)
    await render(
        call,
        "📦 <b>Add Product</b>\n\nSend as: <code>GAME NAME AMOUNT PRICE</code>\n"
        "GAME is <code>bgmi</code> or <code>ff</code>. Example: <code>bgmi 120 UC 149</code>\n"
        "(use underscores instead of spaces in NAME, e.g. <code>bgmi 120_UC 120 149</code>)",
        admin_menu(),
    )


@router.message(AdminFlow.entering_new_product)
async def admin_product_add_create(message: Message, db_user: User, state: FSMContext):
    if not is_admin(db_user):
        return
    parts = (message.text or "").split()
    if len(parts) != 4:
        await message.answer("⚠️ Format: GAME NAME AMOUNT PRICE — e.g. bgmi 120_UC 120 149")
        return
    game_s, name_raw, amount_s, price_s = parts
    game_map = {"bgmi": GameType.BGMI, "ff": GameType.FREEFIRE, "gift": GameType.GIFTCARD}
    if game_s not in game_map:
        await message.answer("⚠️ GAME must be one of: bgmi, ff, gift")
        return
    try:
        amount, price = int(amount_s), float(price_s)
    except ValueError:
        await message.answer("⚠️ AMOUNT must be an integer and PRICE a number.")
        return

    name = name_raw.replace("_", " ")
    async with SessionLocal() as session:
        session.add(Product(game=game_map[game_s], name=name, amount=amount, price=price, is_active=True))
        await session.commit()

    await state.clear()
    await message.answer(f"✅ Product <b>{name}</b> added at ₹{price:g}.")


# ---------- Broadcast ----------

@router.callback_query(F.data == "admin:broadcast")
async def admin_broadcast_prompt(call: CallbackQuery, db_user: User, state: FSMContext):
    if not is_admin(db_user):
        await call.answer("Not authorized.", show_alert=True)
        return
    await state.set_state(AdminFlow.entering_broadcast)
    await render(call, "📢 Send the message you want to broadcast to all users:", admin_menu())


@router.message(AdminFlow.entering_broadcast)
async def admin_broadcast_send(message: Message, db_user: User, state: FSMContext, bot: Bot):
    if not is_admin(db_user):
        return
    if not message.text:
        await message.answer("⚠️ Please send a text message to broadcast.")
        return
    await state.clear()
    async with SessionLocal() as session:
        result = await session.execute(select(User.telegram_id).where(User.is_banned == False))
        ids = [row[0] for row in result.all()]

    sent, failed = 0, 0
    for tg_id in ids:
        try:
            await bot.send_message(tg_id, message.text)
            sent += 1
        except Exception:
            failed += 1
    await message.answer(f"📢 Broadcast complete. Sent: {sent}, Failed: {failed}")
