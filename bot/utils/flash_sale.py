import datetime as dt

from sqlalchemy import select, desc

from bot.db.engine import SessionLocal
from bot.db.models import FlashSale


async def get_active_flash_sale() -> FlashSale | None:
    async with SessionLocal() as session:
        result = await session.execute(
            select(FlashSale).where(FlashSale.is_active == True).order_by(desc(FlashSale.id)).limit(1)
        )
        sale = result.scalar_one_or_none()
    if sale and sale.ends_at > dt.datetime.utcnow():
        return sale
    return None


def flash_sale_discount(sale: FlashSale | None, price: float) -> float:
    if not sale:
        return 0.0
    return round(price * (sale.discount_percent / 100), 2)


def time_left_str(ends_at: dt.datetime) -> str:
    delta = ends_at - dt.datetime.utcnow()
    if delta.total_seconds() <= 0:
        return "ended"
    hours, remainder = divmod(int(delta.total_seconds()), 3600)
    minutes = remainder // 60
    if hours:
        return f"{hours}h {minutes}m left"
    return f"{minutes}m left"
