import datetime as dt

from sqlalchemy import select

from bot.db.engine import SessionLocal
from bot.db.models import Coupon


class CouponError(Exception):
    pass


async def validate_coupon(code: str) -> Coupon:
    code = code.strip().upper()
    async with SessionLocal() as session:
        result = await session.execute(select(Coupon).where(Coupon.code == code))
        coupon = result.scalar_one_or_none()

    if not coupon:
        raise CouponError("Coupon code not found.")
    if not coupon.is_active:
        raise CouponError("This coupon is no longer active.")
    if coupon.expires_at and coupon.expires_at < dt.datetime.utcnow():
        raise CouponError("This coupon has expired.")
    if coupon.used_count >= coupon.max_uses:
        raise CouponError("This coupon has reached its usage limit.")
    return coupon


def calculate_discount(coupon: Coupon, price: float) -> float:
    discount = 0.0
    if coupon.discount_percent:
        discount += price * (coupon.discount_percent / 100)
    if coupon.discount_flat:
        discount += coupon.discount_flat
    return round(min(discount, price), 2)


async def mark_coupon_used(code: str) -> None:
    async with SessionLocal() as session:
        result = await session.execute(select(Coupon).where(Coupon.code == code.strip().upper()))
        coupon = result.scalar_one_or_none()
        if coupon:
            coupon.used_count += 1
            await session.commit()
