import datetime as dt

from bot.config import config
from bot.db.engine import SessionLocal
from bot.db.models import User, Order, TxnType



def is_vip_active(user: User) -> bool:
    if not user.is_vip:
        return False
    if user.vip_expires_at and user.vip_expires_at < dt.datetime.utcnow():
        return False
    return True


def vip_discount_amount(user: User, price: float) -> float:
    if not is_vip_active(user):
        return 0.0
    return round(price * (config.VIP_DISCOUNT_PERCENT / 100), 2)


async def award_completion_rewards(order_id: int) -> None:
    """
    Called when an order is marked Completed. Awards reward points to the buyer,
    and — on the buyer's very first completed order only — a referral cashback
    to whoever referred them. Idempotent: guarded by Order.points_awarded /
    Order.referral_bonus_paid so re-triggering (e.g. admin double click) is safe.
    """
    async with SessionLocal() as session:
        order = await session.get(Order, order_id)
        if not order:
            return

        buyer = await session.get(User, order.user_id)

        if not order.points_awarded:
            points = int(order.final_price * config.POINTS_PER_RUPEE_SPENT)
            if points > 0:
                buyer.reward_points += points
            order.points_awarded = True

        if not order.referral_bonus_paid and buyer.referred_by:
            # Only reward on the referred user's first completed order
            is_first_order = buyer.total_orders <= 1
            if is_first_order:
                bonus = round(order.final_price * (config.REFERRAL_BONUS_PERCENT / 100), 2)
                referrer = await session.get(User, buyer.referred_by)
                if referrer and bonus > 0:
                    referrer.wallet_balance += bonus
                    from bot.db.models import WalletTransaction
                    session.add(WalletTransaction(
                        user_id=referrer.id, type=TxnType.REFERRAL_BONUS, amount=bonus,
                        balance_after=referrer.wallet_balance,
                        note=f"Referral bonus — order #{order.id} by {buyer.full_name}",
                    ))
            order.referral_bonus_paid = True

        await session.commit()
