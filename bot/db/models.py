import enum
import datetime as dt

from sqlalchemy import (
    BigInteger, String, Integer, Float, ForeignKey, DateTime, Boolean,
    Enum, Text, func
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class OrderStatus(str, enum.Enum):
    PENDING = "pending"
    PAYMENT_VERIFICATION = "payment_verification"
    PROCESSING = "processing"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class GameType(str, enum.Enum):
    BGMI = "bgmi_uc"
    FREEFIRE = "freefire_diamond"
    GIFTCARD = "gift_card"


class TxnType(str, enum.Enum):
    ADD_MONEY = "add_money"
    ORDER_PAYMENT = "order_payment"
    CASHBACK = "cashback"
    REFERRAL_BONUS = "referral_bonus"
    REFUND = "refund"
    WITHDRAW = "withdraw"
    ADMIN_ADJUST = "admin_adjust"
    VIP_PURCHASE = "vip_purchase"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True)
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    full_name: Mapped[str] = mapped_column(String(128), default="")
    language: Mapped[str] = mapped_column(String(8), default="en")

    wallet_balance: Mapped[float] = mapped_column(Float, default=0.0)
    reward_points: Mapped[int] = mapped_column(Integer, default=0)

    is_vip: Mapped[bool] = mapped_column(Boolean, default=False)
    vip_expires_at: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
    is_banned: Mapped[bool] = mapped_column(Boolean, default=False)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    notifications_enabled: Mapped[bool] = mapped_column(Boolean, default=True)

    referral_code: Mapped[str] = mapped_column(String(16), unique=True)
    referred_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    last_bgmi_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_ff_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_spin_at: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)

    total_orders: Mapped[int] = mapped_column(Integer, default=0)
    total_spent: Mapped[float] = mapped_column(Float, default=0.0)

    created_at: Mapped[dt.datetime] = mapped_column(DateTime, server_default=func.now())

    orders: Mapped[list["Order"]] = relationship(back_populates="user", foreign_keys="Order.user_id")


class Product(Base):
    """A purchasable package, e.g. 60 UC, 100 Diamonds."""
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True)
    game: Mapped[GameType] = mapped_column(Enum(GameType))
    name: Mapped[str] = mapped_column(String(64))       # "60 UC"
    amount: Mapped[int] = mapped_column(Integer)          # 60
    price: Mapped[float] = mapped_column(Float)            # 79.0
    delivery_minutes: Mapped[int] = mapped_column(Integer, default=15)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_popular: Mapped[bool] = mapped_column(Boolean, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class Coupon(Base):
    __tablename__ = "coupons"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    discount_percent: Mapped[float] = mapped_column(Float, default=0.0)
    discount_flat: Mapped[float] = mapped_column(Float, default=0.0)
    max_uses: Mapped[int] = mapped_column(Integer, default=100)
    used_count: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    expires_at: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))

    game: Mapped[GameType] = mapped_column(Enum(GameType))
    package_name: Mapped[str] = mapped_column(String(64))
    price: Mapped[float] = mapped_column(Float)
    discount: Mapped[float] = mapped_column(Float, default=0.0)
    final_price: Mapped[float] = mapped_column(Float)

    player_id: Mapped[str] = mapped_column(String(64))
    payment_method: Mapped[str] = mapped_column(String(32), default="")
    utr_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    screenshot_file_id: Mapped[str | None] = mapped_column(String(256), nullable=True)

    status: Mapped[OrderStatus] = mapped_column(Enum(OrderStatus), default=OrderStatus.PENDING)
    admin_note: Mapped[str] = mapped_column(Text, default="")
    coupon_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    referral_bonus_paid: Mapped[bool] = mapped_column(Boolean, default=False)
    points_awarded: Mapped[bool] = mapped_column(Boolean, default=False)

    created_at: Mapped[dt.datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())

    user: Mapped["User"] = relationship(back_populates="orders", foreign_keys=[user_id])


class WalletTransaction(Base):
    __tablename__ = "wallet_transactions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    type: Mapped[TxnType] = mapped_column(Enum(TxnType))
    amount: Mapped[float] = mapped_column(Float)          # can be negative
    balance_after: Mapped[float] = mapped_column(Float)
    note: Mapped[str] = mapped_column(String(256), default="")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, server_default=func.now())


class TopupStatus(str, enum.Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class WalletTopup(Base):
    __tablename__ = "wallet_topups"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    amount: Mapped[float] = mapped_column(Float)
    utr_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    screenshot_file_id: Mapped[str | None] = mapped_column(String(256), nullable=True)
    status: Mapped[TopupStatus] = mapped_column(Enum(TopupStatus), default=TopupStatus.PENDING)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, server_default=func.now())


class BotSetting(Base):
    """
    Generic key-value store for admin-editable content: welcome text/media,
    offers text, FAQ, terms, privacy policy, about us, etc. Lets the admin
    change bot content live from the admin panel without touching code.
    """
    __tablename__ = "bot_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class SupportTicket(Base):
    __tablename__ = "support_tickets"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    subject: Mapped[str] = mapped_column(String(128))
    message: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="open")  # open, closed
    admin_reply: Mapped[str] = mapped_column(Text, default="")
    replied_at: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, server_default=func.now())


class FlashSale(Base):
    """
    Single global flash sale, applied as an extra discount stacked on top of
    VIP/coupon/points at checkout. Admin starts/stops it from the panel.
    Only one row is ever used in practice (id=1), but modeled as a table so
    history isn't lost when a new sale replaces the old one.
    """
    __tablename__ = "flash_sales"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(128), default="Flash Sale")
    discount_percent: Mapped[float] = mapped_column(Float, default=0.0)
    starts_at: Mapped[dt.datetime] = mapped_column(DateTime, server_default=func.now())
    ends_at: Mapped[dt.datetime] = mapped_column(DateTime)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Review(Base):
    __tablename__ = "reviews"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"), nullable=True)
    rating: Mapped[int] = mapped_column(Integer, default=5)
    text: Mapped[str] = mapped_column(Text, default="")
    photo_file_id: Mapped[str | None] = mapped_column(String(256), nullable=True)
    video_file_id: Mapped[str | None] = mapped_column(String(256), nullable=True)
    is_approved: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, server_default=func.now())
