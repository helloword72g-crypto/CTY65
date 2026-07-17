from aiogram import Router, F
from aiogram.enums import ButtonStyle
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import select

from bot.config import config
from bot.db.engine import SessionLocal
from bot.db.models import Product, GameType, Order, OrderStatus, User, TxnType
from bot.keyboards.inline import (
    choose_game, choose_package, order_summary_actions, payment_methods,
    payment_proof_choice, order_tracking_actions, home_button, nav_row,
)
from bot.states.flows import BuyFlow
from bot.utils.messaging import render
from bot.utils.wallet import deduct_wallet
from bot.utils.coupons import validate_coupon, calculate_discount, mark_coupon_used, CouponError
from bot.utils.loyalty import vip_discount_amount
from bot.utils.fraud import is_utr_already_used
from bot.utils.flash_sale import get_active_flash_sale, flash_sale_discount
from bot.utils.settings_store import get_setting

router = Router(name="buy")

GAME_LABELS = {
    GameType.BGMI: "🔫 BGMI UC",
    GameType.FREEFIRE: "🔥 Free Fire Diamond",
    GameType.GIFTCARD: "🎁 Gift Card",
}

STATUS_LABELS = {
    OrderStatus.PENDING: "🟡 Pending",
    OrderStatus.PAYMENT_VERIFICATION: "🔎 Payment Verification",
    OrderStatus.PROCESSING: "⚙️ Processing",
    OrderStatus.COMPLETED: "✅ Completed",
    OrderStatus.CANCELLED: "❌ Cancelled",
}


def validate_player_id(game: GameType, player_id: str) -> bool:
    player_id = player_id.strip()
    if not player_id.isdigit():
        return False
    if game == GameType.BGMI:
        return 8 <= len(player_id) <= 12
    if game == GameType.FREEFIRE:
        return 7 <= len(player_id) <= 12
    return True


# ---------- Step 1: choose game ----------

@router.message(F.text == "🛒 Buy UC & Diamond")
@router.callback_query(F.data == "buy:start")
async def buy_start(event, state: FSMContext, db_user: User):
    is_admin_user = db_user.is_admin or db_user.telegram_id in config.ADMIN_IDS
    if not is_admin_user and (await get_setting("maintenance_mode")) == "on":
        await render(
            event,
            "🔧 <b>We're temporarily under maintenance.</b>\n\nPurchases are paused right now — please check back shortly. Sorry for the inconvenience!",
            home_button(),
        )
        return
    await state.clear()
    await state.set_state(BuyFlow.choosing_game)
    await render(event, "🛒 <b>Choose your game</b>\n\nSelect what you'd like to top up:", choose_game())


# ---------- Step 2: choose package ----------

@router.callback_query(F.data.startswith("buy:game:"))
async def buy_choose_game(call: CallbackQuery, state: FSMContext):
    game = GameType(call.data.split(":")[2])
    await state.update_data(game=game.value)
    await state.set_state(BuyFlow.choosing_package)

    async with SessionLocal() as session:
        result = await session.execute(
            select(Product).where(Product.game == game, Product.is_active == True).order_by(Product.sort_order, Product.amount)
        )
        products = result.scalars().all()

    if not products:
        await render(call, "😕 No packages available for this game right now. Please check back soon.", home_button())
        return

    await render(
        call,
        f"{GAME_LABELS[game]}\n\n📦 <b>Choose a package:</b>",
        choose_package(products),
    )


def saved_id_for(db_user: User, game: GameType) -> str | None:
    if game == GameType.BGMI:
        return db_user.last_bgmi_id
    if game == GameType.FREEFIRE:
        return db_user.last_ff_id
    return None


def player_id_prompt_kb(saved_id: str | None):
    b = InlineKeyboardBuilder()
    if saved_id:
        b.button(text=f"🔁 Use last ID: {saved_id}", callback_data="buy:use_saved_id", style=ButtonStyle.SUCCESS)
    b.row(*nav_row())
    return b.as_markup()


@router.callback_query(F.data == "buy:custom")
async def buy_custom_amount(call: CallbackQuery, state: FSMContext):
    await state.set_state(BuyFlow.entering_custom_amount)
    await render(call, "✏️ Enter the custom amount you'd like (numbers only), e.g. <code>250</code>:", home_button())


@router.message(BuyFlow.entering_custom_amount)
async def buy_custom_amount_input(message: Message, state: FSMContext, db_user: User):
    if not message.text or not message.text.strip().isdigit():
        await message.answer("⚠️ Please enter a valid number.")
        return
    amount = int(message.text.strip())
    data = await state.get_data()
    game = GameType(data["game"])
    # Simple custom pricing: BGMI ~1.2/UC, Free Fire ~0.75/Diamond — replace with your real rate card.
    rate = 1.2 if game == GameType.BGMI else 0.75
    price = round(amount * rate, 2)
    await state.update_data(
        package_name=f"{amount} {'UC' if game == GameType.BGMI else 'Diamonds'} (Custom)",
        price=price, product_id=None, coupon_code=None, coupon_discount=0.0, points_redeemed=0,
    )
    await state.set_state(BuyFlow.entering_player_id)
    saved_id = saved_id_for(db_user, game)
    await message.answer(
        f"✅ Custom package: <b>{amount} {'UC' if game == GameType.BGMI else 'Diamonds'}</b> for ₹{price:g}\n\n"
        f"🆔 Now enter your <b>Player ID</b>:",
        reply_markup=player_id_prompt_kb(saved_id),
    )


@router.callback_query(F.data.startswith("buy:pkg:"))
async def buy_choose_package(call: CallbackQuery, state: FSMContext, db_user: User):
    product_id = int(call.data.split(":")[2])
    async with SessionLocal() as session:
        product = await session.get(Product, product_id)

    if not product:
        await call.answer("Package not found.", show_alert=True)
        return

    await state.update_data(
        product_id=product.id, package_name=product.name, price=product.price,
        coupon_code=None, coupon_discount=0.0, points_redeemed=0,
    )
    await state.set_state(BuyFlow.entering_player_id)
    saved_id = saved_id_for(db_user, product.game)
    await render(
        call,
        f"✅ Selected: <b>{product.name}</b> — ₹{product.price:g}\n\n"
        f"🆔 Now enter your <b>Player ID</b>:\n"
        f"<i>(Make sure it's correct — orders can't be redirected after delivery)</i>",
        player_id_prompt_kb(saved_id),
    )


# ---------- Step 3: player ID ----------

@router.message(BuyFlow.entering_player_id)
async def buy_enter_player_id(message: Message, state: FSMContext, db_user: User):
    data = await state.get_data()
    game = GameType(data["game"])
    player_id = message.text.strip() if message.text else ""

    if not validate_player_id(game, player_id):
        await message.answer(
            "⚠️ That doesn't look like a valid Player ID (numbers only, correct length). Please re-enter:"
        )
        return

    await state.update_data(player_id=player_id)
    await save_player_id(db_user.id, game, player_id)
    await state.set_state(BuyFlow.reviewing_summary)
    await send_summary(message, state, db_user)


@router.callback_query(F.data == "buy:use_saved_id", BuyFlow.entering_player_id)
async def buy_use_saved_id(call: CallbackQuery, state: FSMContext, db_user: User):
    data = await state.get_data()
    game = GameType(data["game"])
    saved_id = saved_id_for(db_user, game)
    if not saved_id:
        await call.answer("No saved ID found.", show_alert=True)
        return
    await state.update_data(player_id=saved_id)
    await state.set_state(BuyFlow.reviewing_summary)
    await send_summary(call, state, db_user)


async def save_player_id(user_id: int, game: GameType, player_id: str) -> None:
    if game not in (GameType.BGMI, GameType.FREEFIRE):
        return
    field = "last_bgmi_id" if game == GameType.BGMI else "last_ff_id"
    async with SessionLocal() as session:
        user_row = await session.get(User, user_id)
        setattr(user_row, field, player_id)
        await session.commit()


async def compute_final_price(data: dict, db_user: User) -> tuple[float, float, float, float]:
    """Returns (vip_discount, flash_discount, coupon_discount+points_discount, final_price)."""
    price = data["price"]
    vip_disc = vip_discount_amount(db_user, price)
    sale = await get_active_flash_sale()
    flash_disc = flash_sale_discount(sale, price)
    other_disc = data.get("coupon_discount", 0.0) + data.get("points_discount", 0.0)
    final = max(0.0, round(price - vip_disc - flash_disc - other_disc, 2))
    return vip_disc, flash_disc, other_disc, final


async def summary_lines(data: dict, db_user: User) -> tuple[list[str], float]:
    game = GameType(data["game"])
    vip_disc, flash_disc, other_disc, final_price = await compute_final_price(data, db_user)
    lines = [
        f"🎮 Game: {GAME_LABELS[game]}",
        f"📦 Package: {data['package_name']}",
        f"💰 Price: ₹{data['price']:g}",
    ]
    if vip_disc:
        lines.append(f"⭐ VIP Discount: -₹{vip_disc:g}")
    if flash_disc:
        lines.append(f"⚡ Flash Sale: -₹{flash_disc:g}")
    if data.get("coupon_code"):
        lines.append(f"🏷️ Coupon ({data['coupon_code']}): -₹{data.get('coupon_discount', 0):g}")
    if data.get("points_discount"):
        lines.append(f"🎯 Points Redeemed: -₹{data['points_discount']:g}")
    lines.append(f"✅ <b>Total: ₹{final_price:g}</b>")
    return lines, final_price


async def send_summary(event, state: FSMContext, db_user: User):
    data = await state.get_data()
    lines, final_price = await summary_lines(data, db_user)
    await state.update_data(final_price=final_price)
    text = (
        "🧾 <b>Order Summary</b>\n\n" + "\n".join(lines) +
        f"\n⏱ Delivery Time: ~15 minutes\n🆔 Player ID: <code>{data['player_id']}</code>\n\n"
        "Please confirm to proceed to payment."
    )
    await render(event, text, order_summary_actions())


async def send_payment_screen(event, state: FSMContext, db_user: User):
    data = await state.get_data()
    lines, final_price = await summary_lines(data, db_user)
    await state.update_data(final_price=final_price)
    text = "💳 <b>Choose Payment Method</b>\n\n" + "\n".join(lines)
    await render(event, text, payment_methods(db_user.wallet_balance, db_user.reward_points))


@router.callback_query(F.data == "buy:back_to_id")
async def buy_back_to_id(call: CallbackQuery, state: FSMContext):
    await state.set_state(BuyFlow.entering_player_id)
    await render(call, "🆔 Enter your <b>Player ID</b> again:", home_button())


@router.callback_query(F.data == "buy:cancel")
async def buy_cancel(call: CallbackQuery, state: FSMContext):
    await state.clear()
    await render(call, "❌ Order cancelled. No payment was taken.", home_button())


# ---------- Step 4/5: confirm -> payment method ----------

@router.callback_query(F.data == "buy:confirm")
async def buy_confirm(call: CallbackQuery, state: FSMContext, db_user: User):
    await state.set_state(BuyFlow.choosing_payment)
    await send_payment_screen(call, state, db_user)


@router.callback_query(F.data == "buy:back_to_summary")
async def buy_back_to_summary(call: CallbackQuery, state: FSMContext, db_user: User):
    await state.set_state(BuyFlow.reviewing_summary)
    await send_summary(call, state, db_user)


@router.callback_query(F.data == "pay:upi_qr")
async def pay_upi_qr(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    caption = (
        f"📱 <b>Scan & Pay ₹{data['final_price']:g}</b>\n\n"
        f"UPI ID: <code>{config.UPI_ID}</code>\n\n"
        f"After payment, submit your proof below."
    )
    await call.answer()
    if config.UPI_QR_FILE_ID:
        await call.message.answer_photo(config.UPI_QR_FILE_ID, caption=caption, reply_markup=payment_proof_choice())
    else:
        await call.message.answer(caption, reply_markup=payment_proof_choice())


@router.callback_query(F.data == "pay:upi_id")
async def pay_upi_id(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    await render(
        call,
        f"🆔 <b>Pay via UPI ID</b>\n\nSend ₹{data['final_price']:g} to:\n<code>{config.UPI_ID}</code>\n\n"
        f"After payment, submit your proof below.",
        payment_proof_choice(),
    )


@router.callback_query(F.data == "pay:wallet")
async def pay_wallet(call: CallbackQuery, state: FSMContext, db_user: User):
    data = await state.get_data()
    price = data["final_price"]
    if db_user.wallet_balance < price:
        await call.answer("Insufficient wallet balance.", show_alert=True)
        return
    order = await create_order(db_user, data, payment_method="wallet", auto_verify=True)
    await deduct_wallet(db_user.id, price, TxnType.ORDER_PAYMENT, f"Order #{order.id}")
    if data.get("coupon_code"):
        await mark_coupon_used(data["coupon_code"])
    await state.clear()
    await render(call, order_placed_text(order, paid_by_wallet=True), order_tracking_actions(order.id))


@router.callback_query(F.data == "pay:redeem_points")
async def pay_redeem_points(call: CallbackQuery, state: FSMContext, db_user: User):
    if db_user.reward_points < 50:
        await call.answer("You need at least 50 points to redeem.", show_alert=True)
        return
    data = await state.get_data()
    max_discount_value = round(db_user.reward_points * config.POINTS_REDEMPTION_RATE, 2)
    _, _, _, current_final = await compute_final_price(data, db_user)
    usable_discount = min(max_discount_value, current_final)
    points_to_use = int(usable_discount / config.POINTS_REDEMPTION_RATE)
    usable_discount = round(points_to_use * config.POINTS_REDEMPTION_RATE, 2)

    if points_to_use <= 0:
        await call.answer("Not enough points value to apply here.", show_alert=True)
        return

    await state.update_data(points_discount=usable_discount, points_used=points_to_use)
    await call.answer(f"🎯 Applied {points_to_use} points (-₹{usable_discount:g})")
    await send_payment_screen(call, state, db_user)


@router.callback_query(F.data == "pay:coupon")
async def pay_coupon_prompt(call: CallbackQuery, state: FSMContext):
    await state.set_state(BuyFlow.entering_coupon)
    await render(call, "🏷️ Enter your coupon code:", home_button())


@router.message(BuyFlow.entering_coupon)
async def apply_coupon(message: Message, state: FSMContext, db_user: User):
    code = message.text.strip() if message.text else ""
    data = await state.get_data()
    try:
        coupon = await validate_coupon(code)
    except CouponError as e:
        await message.answer(f"⚠️ {e} Try another code or tap Back.")
        return

    price = data["price"]
    discount = calculate_discount(coupon, price)
    await state.update_data(coupon_code=coupon.code, coupon_discount=discount)
    await state.set_state(BuyFlow.choosing_payment)
    await message.answer(f"✅ Coupon <b>{coupon.code}</b> applied — you saved ₹{discount:g}!")
    await send_payment_screen(message, state, db_user)


# ---------- Step 6: payment proof ----------

@router.callback_query(F.data == "pay:enter_utr", BuyFlow.choosing_payment)
async def pay_enter_utr(call: CallbackQuery, state: FSMContext):
    await state.set_state(BuyFlow.entering_utr)
    await render(call, "🔢 Enter your <b>UTR / Transaction Reference number</b>:", home_button())


@router.message(BuyFlow.entering_utr)
async def receive_utr(message: Message, state: FSMContext, db_user: User):
    utr = message.text.strip() if message.text else ""
    if len(utr) < 6:
        await message.answer("⚠️ That doesn't look like a valid UTR. Please re-check and re-enter:")
        return
    if await is_utr_already_used(utr):
        await message.answer(
            "⚠️ This UTR has already been used for another order. If you believe this is a "
            "mistake, please contact support instead of resubmitting."
        )
        return
    data = await state.get_data()
    order = await create_order(db_user, data, payment_method="upi", utr_number=utr)
    if data.get("coupon_code"):
        await mark_coupon_used(data["coupon_code"])
    await state.clear()
    await message.answer(order_placed_text(order), reply_markup=order_tracking_actions(order.id))


@router.callback_query(F.data == "pay:upload_ss", BuyFlow.choosing_payment)
async def pay_upload_ss(call: CallbackQuery, state: FSMContext):
    await state.set_state(BuyFlow.uploading_screenshot)
    await render(call, "📸 Send a screenshot of your payment confirmation:", home_button())


@router.message(BuyFlow.uploading_screenshot, F.photo)
async def receive_screenshot(message: Message, state: FSMContext, db_user: User):
    file_id = message.photo[-1].file_id
    data = await state.get_data()
    order = await create_order(db_user, data, payment_method="upi", screenshot_file_id=file_id)
    if data.get("coupon_code"):
        await mark_coupon_used(data["coupon_code"])
    await state.clear()
    await message.answer(order_placed_text(order), reply_markup=order_tracking_actions(order.id))


@router.message(BuyFlow.uploading_screenshot)
async def receive_screenshot_wrong_type(message: Message):
    await message.answer("⚠️ Please send an image (screenshot) of the payment confirmation.")


# ---------- helpers ----------

async def create_order(db_user: User, data: dict, payment_method: str, utr_number: str | None = None,
                        screenshot_file_id: str | None = None, auto_verify: bool = False) -> Order:
    status = OrderStatus.PROCESSING if auto_verify else OrderStatus.PAYMENT_VERIFICATION
    total_discount = round(data["price"] - data["final_price"], 2)

    async with SessionLocal() as session:
        order = Order(
            user_id=db_user.id,
            product_id=data.get("product_id"),
            game=GameType(data["game"]),
            package_name=data["package_name"],
            price=data["price"],
            discount=total_discount,
            final_price=data["final_price"],
            player_id=data["player_id"],
            payment_method=payment_method,
            utr_number=utr_number,
            screenshot_file_id=screenshot_file_id,
            status=status,
            coupon_code=data.get("coupon_code"),
        )
        session.add(order)

        user_row = await session.get(User, db_user.id)
        user_row.total_orders += 1
        if data.get("points_used"):
            user_row.reward_points = max(0, user_row.reward_points - data["points_used"])
        if auto_verify:
            user_row.total_spent += data["final_price"]

        await session.commit()
        await session.refresh(order)
    return order


def order_placed_text(order: Order, paid_by_wallet: bool = False) -> str:
    if paid_by_wallet:
        return (
            f"✅ <b>Order #{order.id} placed & paid from wallet!</b>\n\n"
            f"📦 {order.package_name}\n"
            f"🆔 Player ID: <code>{order.player_id}</code>\n"
            f"⚙️ Status: {STATUS_LABELS[order.status]}\n\n"
            f"Your order is now processing. You'll be notified on delivery."
        )
    return (
        f"🕒 <b>Order #{order.id} received!</b>\n\n"
        f"📦 {order.package_name}\n"
        f"💰 ₹{order.final_price:g}\n"
        f"🆔 Player ID: <code>{order.player_id}</code>\n"
        f"⚙️ Status: {STATUS_LABELS[order.status]}\n\n"
        f"Our team is verifying your payment. This usually takes a few minutes."
    )


@router.callback_query(F.data.startswith("order:view:"))
@router.callback_query(F.data.startswith("order:refresh:"))
async def view_order(call: CallbackQuery):
    order_id = int(call.data.split(":")[2])
    async with SessionLocal() as session:
        order = await session.get(Order, order_id)

    if not order:
        await call.answer("Order not found.", show_alert=True)
        return

    progress = {
        OrderStatus.PENDING: "🟡⬜⬜⬜",
        OrderStatus.PAYMENT_VERIFICATION: "🟩🟡⬜⬜",
        OrderStatus.PROCESSING: "🟩🟩🟡⬜",
        OrderStatus.COMPLETED: "🟩🟩🟩🟩",
        OrderStatus.CANCELLED: "❌❌❌❌",
    }
    text = (
        f"📦 <b>Order #{order.id}</b>\n\n"
        f"🎮 {order.package_name}\n"
        f"💰 ₹{order.final_price:g}\n"
        f"🆔 Player ID: <code>{order.player_id}</code>\n"
        f"⚙️ Status: {STATUS_LABELS[order.status]}\n"
        f"{progress[order.status]}\n\n"
        f"Pending → Verification → Processing → Completed"
    )
    await render(call, text, order_tracking_actions(order.id))


@router.callback_query(F.data.startswith("order:invoice:"))
async def order_invoice(call: CallbackQuery, db_user: User):
    order_id = int(call.data.split(":")[2])
    async with SessionLocal() as session:
        order = await session.get(Order, order_id)

    if not order or order.user_id != db_user.id:
        await call.answer("Order not found.", show_alert=True)
        return

    invoice = (
        f"🧾 <b>Invoice — Order #{order.id}</b>\n"
        f"{'─' * 24}\n"
        f"Date: {order.created_at:%d %b %Y, %I:%M %p}\n"
        f"Customer: {db_user.full_name}\n"
        f"Package: {order.package_name}\n"
        f"Base Price: ₹{order.price:g}\n"
        f"Discount: -₹{order.discount:g}\n"
        f"<b>Total Paid: ₹{order.final_price:g}</b>\n"
        f"Payment Method: {order.payment_method.upper()}\n"
        f"Player ID: <code>{order.player_id}</code>\n"
        f"Status: {STATUS_LABELS[order.status]}\n"
        f"{'─' * 24}\n"
        f"Thank you for your order! 🎮\n\n"
        f"<i>Tap and hold to copy, or forward this message as your receipt.</i>"
    )
    await call.answer()
    await call.message.answer(invoice)
