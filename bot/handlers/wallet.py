from aiogram import Router, F, Bot
from aiogram.enums import ButtonStyle
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import select, desc, func

from bot.config import config
from bot.db.engine import SessionLocal
from bot.db.models import User, WalletTransaction, WalletTopup, TopupStatus, TxnType
from bot.keyboards.inline import wallet_menu, payment_proof_choice, home_button, nav_row
from bot.states.flows import WalletFlow
from bot.utils.messaging import render
from bot.utils.fraud import is_utr_already_used

router = Router(name="wallet")


def referral_kb():
    b = InlineKeyboardBuilder()
    b.button(text="🏆 Leaderboard", callback_data="wallet:leaderboard", style=ButtonStyle.PRIMARY)
    b.adjust(1)
    b.row(*nav_row())
    return b.as_markup()


@router.message(F.text == "💰 Wallet")
@router.callback_query(F.data == "nav:wallet")
async def wallet_home(event, db_user: User):
    text = (
        f"👛 <b>Wallet</b>\n\n"
        f"Balance: ₹{db_user.wallet_balance:g}\n"
        f"Reward Points: {db_user.reward_points}\n\n"
        f"Use your wallet balance for instant checkout — no payment verification wait!"
    )
    await render(event, text, wallet_menu())


@router.callback_query(F.data == "wallet:add")
async def wallet_add_prompt(call: CallbackQuery, state: FSMContext):
    await state.set_state(WalletFlow.entering_add_amount)
    await render(call, "➕ Enter the amount you'd like to add to your wallet (₹):", home_button())


@router.message(WalletFlow.entering_add_amount)
async def wallet_add_amount(message: Message, state: FSMContext):
    if not message.text or not message.text.strip().isdigit():
        await message.answer("⚠️ Please enter a valid number.")
        return
    amount = int(message.text.strip())
    if amount < 10:
        await message.answer("⚠️ Minimum top-up amount is ₹10. Enter again:")
        return
    await state.update_data(topup_amount=amount)
    caption = (
        f"💰 Pay ₹{amount} via UPI to top up your wallet:\n\n"
        f"UPI ID: <code>{config.UPI_ID}</code>\n\n"
        f"Then submit your proof below. Your balance will be credited once an admin approves it."
    )
    await message.answer(caption, reply_markup=payment_proof_choice())


@router.callback_query(F.data == "pay:enter_utr", WalletFlow.entering_add_amount)
async def topup_enter_utr_prompt(call: CallbackQuery, state: FSMContext):
    await state.set_state(WalletFlow.entering_topup_utr)
    await render(call, "🔢 Enter the UTR / Transaction Reference number for your top-up:", home_button())


@router.message(WalletFlow.entering_topup_utr)
async def topup_receive_utr(message: Message, state: FSMContext, db_user: User, bot: Bot):
    utr = message.text.strip() if message.text else ""
    if len(utr) < 6:
        await message.answer("⚠️ That doesn't look like a valid UTR. Please re-check and re-enter:")
        return
    if await is_utr_already_used(utr):
        await message.answer(
            "⚠️ This UTR has already been used. If you believe this is a mistake, contact support instead of resubmitting."
        )
        return
    data = await state.get_data()
    await create_topup_request(db_user, data["topup_amount"], utr_number=utr, bot=bot)
    await state.clear()
    await message.answer(
        "✅ Top-up request submitted! You'll be notified once it's approved.",
        reply_markup=home_button(),
    )


@router.callback_query(F.data == "pay:upload_ss", WalletFlow.entering_add_amount)
async def topup_upload_prompt(call: CallbackQuery, state: FSMContext):
    await state.set_state(WalletFlow.uploading_topup_screenshot)
    await render(call, "📸 Send a screenshot of your payment confirmation:", home_button())


@router.message(WalletFlow.uploading_topup_screenshot, F.photo)
async def topup_receive_screenshot(message: Message, state: FSMContext, db_user: User, bot: Bot):
    file_id = message.photo[-1].file_id
    data = await state.get_data()
    await create_topup_request(db_user, data["topup_amount"], screenshot_file_id=file_id, bot=bot)
    await state.clear()
    await message.answer(
        "✅ Top-up request submitted! You'll be notified once it's approved.",
        reply_markup=home_button(),
    )


@router.message(WalletFlow.uploading_topup_screenshot)
async def topup_receive_screenshot_wrong_type(message: Message):
    await message.answer("⚠️ Please send an image (screenshot) of the payment confirmation.")


async def create_topup_request(db_user: User, amount: float, utr_number: str | None = None,
                                screenshot_file_id: str | None = None, bot: Bot | None = None) -> None:
    async with SessionLocal() as session:
        topup = WalletTopup(
            user_id=db_user.id, amount=amount, utr_number=utr_number,
            screenshot_file_id=screenshot_file_id, status=TopupStatus.PENDING,
        )
        session.add(topup)
        await session.commit()
        await session.refresh(topup)

    if bot and config.ADMIN_IDS:
        from bot.keyboards.inline import admin_topup_review_kb
        text = (
            f"💰 <b>New Wallet Top-up Request</b>\n\n"
            f"👤 {db_user.full_name} (@{db_user.username or '—'})\n"
            f"Amount: ₹{amount:g}\n"
            f"UTR: {utr_number or '—'}"
        )
        for admin_id in config.ADMIN_IDS:
            try:
                if screenshot_file_id:
                    await bot.send_photo(admin_id, screenshot_file_id, caption=text,
                                          reply_markup=admin_topup_review_kb(topup.id))
                else:
                    await bot.send_message(admin_id, text, reply_markup=admin_topup_review_kb(topup.id))
            except Exception:
                pass


@router.callback_query(F.data == "wallet:history")
async def wallet_history(call: CallbackQuery, db_user: User):
    async with SessionLocal() as session:
        result = await session.execute(
            select(WalletTransaction)
            .where(WalletTransaction.user_id == db_user.id)
            .order_by(desc(WalletTransaction.created_at))
            .limit(10)
        )
        txns = result.scalars().all()

    if not txns:
        await render(call, "📜 No wallet transactions yet.", home_button())
        return

    lines = ["📜 <b>Recent Wallet Activity</b>\n"]
    for t in txns:
        sign = "+" if t.amount >= 0 else ""
        lines.append(f"{sign}₹{t.amount:g} — {t.note or t.type.value} ({t.created_at:%d %b, %I:%M %p})")
    await render(call, "\n".join(lines), home_button())


@router.callback_query(F.data == "wallet:referral")
async def wallet_referral(call: CallbackQuery, db_user: User):
    async with SessionLocal() as session:
        earned_result = await session.execute(
            select(func.coalesce(func.sum(WalletTransaction.amount), 0.0))
            .where(WalletTransaction.user_id == db_user.id, WalletTransaction.type == TxnType.REFERRAL_BONUS)
        )
        total_earned = earned_result.scalar_one()
        referral_count = (await session.execute(
            select(func.count(User.id)).where(User.referred_by == db_user.id)
        )).scalar_one()

    link = f"https://t.me/YourBotUsername?start=ref_{db_user.referral_code}"
    text = (
        f"🎁 <b>Referral Program</b>\n\n"
        f"Share your link and earn {config.REFERRAL_BONUS_PERCENT:g}% cashback when friends' "
        f"first order is completed:\n\n"
        f"<code>{link}</code>\n\n"
        f"Your code: <code>{db_user.referral_code}</code>\n\n"
        f"👥 Friends referred: {referral_count}\n"
        f"💰 Total earned: ₹{total_earned:g}"
    )
    await render(call, text, referral_kb())


@router.callback_query(F.data == "wallet:leaderboard")
async def referral_leaderboard(call: CallbackQuery):
    async with SessionLocal() as session:
        result = await session.execute(
            select(
                WalletTransaction.user_id,
                func.sum(WalletTransaction.amount).label("total"),
            )
            .where(WalletTransaction.type == TxnType.REFERRAL_BONUS)
            .group_by(WalletTransaction.user_id)
            .order_by(desc("total"))
            .limit(10)
        )
        rows = result.all()

    if not rows:
        await render(call, "🏆 No referral earnings yet — be the first on the leaderboard!", home_button())
        return

    lines = ["🏆 <b>Referral Leaderboard</b>\n"]
    async with SessionLocal() as session:
        for i, (user_id, total) in enumerate(rows, 1):
            u = await session.get(User, user_id)
            name = u.full_name if u else "Unknown"
            lines.append(f"{i}. {name} — ₹{total:g}")
    await render(call, "\n".join(lines), home_button())


@router.callback_query(F.data == "nav:rewards")
async def rewards_screen(call: CallbackQuery, db_user: User):
    points_value = round(db_user.reward_points * config.POINTS_REDEMPTION_RATE, 2)
    text = (
        f"🎁 <b>Rewards</b>\n\n"
        f"💎 Your Points: <b>{db_user.reward_points}</b> (worth ₹{points_value:g})\n\n"
        f"• Earn {config.POINTS_PER_RUPEE_SPENT:g} point per ₹1 spent, credited when your order completes\n"
        f"• Redeem at checkout — {config.POINTS_REDEMPTION_RATE:g} ₹ per point, minimum 50 points\n"
        f"• Points never expire"
    )
    await render(call, text, home_button())


@router.callback_query(F.data == "wallet:withdraw")
async def wallet_withdraw(call: CallbackQuery, state: FSMContext):
    await state.set_state(WalletFlow.entering_withdraw_amount)
    await render(call, "🏧 Enter the amount you'd like to withdraw (₹). Our team will process it manually:", home_button())


@router.message(WalletFlow.entering_withdraw_amount)
async def wallet_withdraw_amount(message: Message, state: FSMContext, db_user: User, bot: Bot):
    if not message.text or not message.text.strip().isdigit():
        await message.answer("⚠️ Please enter a valid number.")
        return
    amount = int(message.text.strip())
    if amount > db_user.wallet_balance:
        await message.answer("⚠️ That's more than your wallet balance. Enter a smaller amount:")
        return
    await state.clear()
    for admin_id in config.ADMIN_IDS:
        try:
            await bot.send_message(
                admin_id,
                f"🏧 Withdrawal request: ₹{amount} from {db_user.full_name} (@{db_user.username or '—'}, "
                f"id {db_user.telegram_id}). Process manually and adjust their wallet.",
            )
        except Exception:
            pass
    await message.answer(
        "✅ Withdrawal request sent to our team. You'll be contacted for payout details.",
        reply_markup=home_button(),
    )
