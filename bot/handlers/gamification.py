import datetime as dt
import random

from aiogram import Router, F
from aiogram.types import CallbackQuery

from bot.db.engine import SessionLocal
from bot.db.models import User, TxnType
from bot.keyboards.inline import home_button
from bot.utils.messaging import render
from bot.utils.wallet import credit_wallet

router = Router(name="gamification")

SPIN_COOLDOWN_HOURS = 24

# (weight, kind, amount) — kind is "points" or "cash"
SPIN_PRIZES = [
    (35, "points", 10),
    (25, "points", 25),
    (15, "points", 50),
    (15, "cash", 5),
    (7, "cash", 15),
    (3, "cash", 50),
]


def roll_prize() -> tuple[str, int]:
    weights = [w for w, _, _ in SPIN_PRIZES]
    _, kind, amount = random.choices(SPIN_PRIZES, weights=weights, k=1)[0]
    return kind, amount


@router.callback_query(F.data == "nav:spin")
async def spin_screen(call: CallbackQuery, db_user: User):
    now = dt.datetime.utcnow()
    if db_user.last_spin_at and (now - db_user.last_spin_at) < dt.timedelta(hours=SPIN_COOLDOWN_HOURS):
        remaining = dt.timedelta(hours=SPIN_COOLDOWN_HOURS) - (now - db_user.last_spin_at)
        hours, rem = divmod(int(remaining.total_seconds()), 3600)
        minutes = rem // 60
        await render(
            call,
            f"🎰 <b>Daily Spin</b>\n\nYou already spun today! Come back in {hours}h {minutes}m for another try.",
            home_button(),
        )
        return

    kind, amount = roll_prize()

    async with SessionLocal() as session:
        user_row = await session.get(User, db_user.id)
        user_row.last_spin_at = now
        if kind == "points":
            user_row.reward_points += amount
        await session.commit()

    if kind == "cash":
        await credit_wallet(db_user.id, amount, TxnType.CASHBACK, "Daily lucky spin")
        prize_text = f"₹{amount} cashback"
    else:
        prize_text = f"{amount} reward points"

    await render(
        call,
        f"🎰 <b>Daily Spin</b>\n\n🎉 You won <b>{prize_text}</b>!\n\nCome back tomorrow for another spin.",
        home_button(),
    )
