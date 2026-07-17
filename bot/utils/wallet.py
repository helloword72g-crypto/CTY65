from bot.db.engine import SessionLocal
from bot.db.models import User, WalletTransaction, TxnType


async def credit_wallet(user_id: int, amount: float, txn_type: TxnType, note: str = "") -> float:
    """Adds `amount` (positive) to the user's wallet. Returns new balance."""
    async with SessionLocal() as session:
        user_row = await session.get(User, user_id)
        user_row.wallet_balance += amount
        session.add(WalletTransaction(
            user_id=user_id, type=txn_type, amount=amount,
            balance_after=user_row.wallet_balance, note=note,
        ))
        await session.commit()
        return user_row.wallet_balance


async def deduct_wallet(user_id: int, amount: float, txn_type: TxnType, note: str = "") -> float:
    """Removes `amount` (positive number) from the user's wallet. Returns new balance."""
    async with SessionLocal() as session:
        user_row = await session.get(User, user_id)
        user_row.wallet_balance -= amount
        session.add(WalletTransaction(
            user_id=user_id, type=txn_type, amount=-amount,
            balance_after=user_row.wallet_balance, note=note,
        ))
        await session.commit()
        return user_row.wallet_balance


async def add_points(user_id: int, points: int) -> int:
    async with SessionLocal() as session:
        user_row = await session.get(User, user_id)
        user_row.reward_points += points
        await session.commit()
        return user_row.reward_points


async def redeem_points(user_id: int, points: int) -> int:
    async with SessionLocal() as session:
        user_row = await session.get(User, user_id)
        user_row.reward_points = max(0, user_row.reward_points - points)
        await session.commit()
        return user_row.reward_points
