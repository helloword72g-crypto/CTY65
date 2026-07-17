import random
import string

from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy import select

from bot.config import config
from bot.db.models import Base, Product, GameType, User

engine = create_async_engine(config.DATABASE_URL, echo=False, future=True)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


def gen_referral_code(length: int = 7) -> str:
    return "".join(random.choices(string.ascii_uppercase + string.digits, k=length))


async def init_db() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await seed_products()


async def seed_products() -> None:
    """Seed default packages if the products table is empty."""
    async with SessionLocal() as session:
        result = await session.execute(select(Product).limit(1))
        if result.scalar_one_or_none():
            return

        defaults = [
            (GameType.BGMI, "60 UC", 60, 79, False),
            (GameType.BGMI, "325 UC", 325, 399, True),
            (GameType.BGMI, "660 UC", 660, 799, True),
            (GameType.BGMI, "1800 UC", 1800, 2099, False),
            (GameType.BGMI, "3850 UC", 3850, 4399, False),
            (GameType.BGMI, "8100 UC", 8100, 8999, False),
            (GameType.FREEFIRE, "100 Diamonds", 100, 79, False),
            (GameType.FREEFIRE, "310 Diamonds", 310, 229, True),
            (GameType.FREEFIRE, "520 Diamonds", 520, 379, True),
            (GameType.FREEFIRE, "1060 Diamonds", 1060, 749, False),
            (GameType.FREEFIRE, "2180 Diamonds", 2180, 1499, False),
        ]
        for game, name, amount, price, popular in defaults:
            session.add(Product(
                game=game, name=name, amount=amount, price=price,
                is_popular=popular, delivery_minutes=15,
            ))
        await session.commit()


async def get_or_create_user(telegram_id: int, username: str | None, full_name: str,
                              referred_by_code: str | None = None) -> User:
    async with SessionLocal() as session:
        result = await session.execute(select(User).where(User.telegram_id == telegram_id))
        user = result.scalar_one_or_none()
        if user:
            changed = False
            if user.username != username:
                user.username = username
                changed = True
            if changed:
                await session.commit()
            return user

        referred_by_id = None
        if referred_by_code:
            r = await session.execute(select(User).where(User.referral_code == referred_by_code))
            ref_user = r.scalar_one_or_none()
            if ref_user:
                referred_by_id = ref_user.id

        code = gen_referral_code()
        while (await session.execute(select(User).where(User.referral_code == code))).scalar_one_or_none():
            code = gen_referral_code()

        user = User(
            telegram_id=telegram_id,
            username=username,
            full_name=full_name,
            referral_code=code,
            referred_by=referred_by_id,
            is_admin=telegram_id in config.ADMIN_IDS,
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)
        return user
