from sqlalchemy import select

from bot.db.engine import SessionLocal
from bot.db.models import Order, OrderStatus, WalletTopup, TopupStatus


async def is_utr_already_used(utr: str) -> bool:
    """
    Checks whether this UTR has already been submitted for any order or wallet
    top-up (excluding rejected/cancelled ones, since those never actually
    consumed the payment). Prevents the same payment screenshot/UTR being
    reused across multiple orders.
    """
    utr = utr.strip()
    async with SessionLocal() as session:
        order_result = await session.execute(
            select(Order.id).where(Order.utr_number == utr, Order.status != OrderStatus.CANCELLED).limit(1)
        )
        if order_result.scalar_one_or_none():
            return True

        topup_result = await session.execute(
            select(WalletTopup.id).where(WalletTopup.utr_number == utr, WalletTopup.status != TopupStatus.REJECTED).limit(1)
        )
        if topup_result.scalar_one_or_none():
            return True

    return False
