import os
from dataclasses import dataclass, field


def _env(key: str, default: str = "") -> str:
    return os.getenv(key, default)


def _normalize_db_url(url: str) -> str:
    """
    Railway (and most hosts) inject DATABASE_URL as plain 'postgres://' or
    'postgresql://', which SQLAlchemy resolves to the sync psycopg2 driver.
    We need the async driver, so force the '+asyncpg' scheme here regardless
    of what the platform gives us. Also strips 'sslmode', a psycopg2-only
    query param that asyncpg doesn't understand and will error on.
    """
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+asyncpg://" + url[len("postgresql://"):]

    if url.startswith("postgresql+asyncpg://") and "sslmode" in url:
        from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
        parts = urlsplit(url)
        query = [(k, v) for k, v in parse_qsl(parts.query) if k != "sslmode"]
        url = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))

    return url


def _int_list(key: str) -> list[int]:
    raw = os.getenv(key, "")
    return [int(x) for x in raw.split(",") if x.strip().isdigit()]


@dataclass
class Config:
    BOT_TOKEN: str = field(default_factory=lambda: _env("BOT_TOKEN"))
    DATABASE_URL: str = field(default_factory=lambda: _normalize_db_url(_env(
        "DATABASE_URL", "sqlite+aiosqlite:///./store.db"
    )))
    ADMIN_IDS: list[int] = field(default_factory=lambda: _int_list("ADMIN_IDS"))
    SUPPORT_USERNAME: str = field(default_factory=lambda: _env("SUPPORT_USERNAME", "yoursupport"))
    CHANNEL_USERNAME: str = field(default_factory=lambda: _env("CHANNEL_USERNAME", "yourchannel"))
    UPI_ID: str = field(default_factory=lambda: _env("UPI_ID", "yourstore@upi"))
    UPI_QR_FILE_ID: str = field(default_factory=lambda: _env("UPI_QR_FILE_ID", ""))
    CURRENCY_SYMBOL: str = "₹"
    BRAND_NAME: str = field(default_factory=lambda: _env("BRAND_NAME", "UC & FF Store"))
    # anti-spam: min seconds between actions per user
    RATE_LIMIT_SECONDS: float = float(_env("RATE_LIMIT_SECONDS", "0.6"))

    # loyalty / VIP / referral economics — tune these to your real margins
    VIP_PRICE: float = float(_env("VIP_PRICE", "149"))          # ₹ per 30 days
    VIP_DISCOUNT_PERCENT: float = float(_env("VIP_DISCOUNT_PERCENT", "5"))
    REFERRAL_BONUS_PERCENT: float = float(_env("REFERRAL_BONUS_PERCENT", "5"))
    POINTS_PER_RUPEE_SPENT: float = float(_env("POINTS_PER_RUPEE_SPENT", "0.1"))   # 1 point per ₹10
    POINTS_REDEMPTION_RATE: float = float(_env("POINTS_REDEMPTION_RATE", "0.1"))   # 1 point = ₹0.10


config = Config()
