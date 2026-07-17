from sqlalchemy import select

from bot.config import config
from bot.db.engine import SessionLocal
from bot.db.models import BotSetting

# Registry of everything the admin can edit from the Content Manager.
# type: "text" -> plain/HTML text stored as-is.
#       "media" -> stored as "photo:<file_id>" or "video:<file_id>".
CONTENT_REGISTRY: dict[str, dict] = {
    "welcome_text": {
        "label": "🏠 Welcome Message",
        "type": "text",
        "default": (
            "👋 <b>Welcome to {brand}!</b>\n\n"
            "🎮 Instant BGMI UC & Free Fire Diamond top-ups\n"
            "⚡ Fast delivery • 🔒 Secure payments • ⭐ Trusted by 1000s\n\n"
            "Tap below to get started 👇"
        ),
    },
    "welcome_media": {
        "label": "🎬 Welcome Video/Photo",
        "type": "media",
        "default": "",
    },
    "offers_text": {
        "label": "🔥 Offers Text",
        "type": "text",
        "default": (
            "🔥 <b>Today's Offers</b>\n\n"
            "• 5% instant cashback on wallet payments\n"
            "• Extra {vip_discount}% off for VIP members\n"
            "• First order? Use a referral link for bonus savings"
        ),
    },
    "faq_text": {
        "label": "❓ FAQ",
        "type": "text",
        "default": (
            "❓ <b>FAQ</b>\n\n"
            "• Delivery usually takes ~15 minutes after payment verification.\n"
            "• Double-check your Player ID before confirming — wrong IDs can't be refunded.\n"
            "• Payments are verified via UTR or screenshot; keep your proof handy.\n"
            "• Wallet payments are instant, no verification wait."
        ),
    },
    "terms_text": {
        "label": "📜 Terms & Conditions",
        "type": "text",
        "default": (
            "📜 <b>Terms & Conditions</b>\n\n"
            "• All sales are final once the correct Player ID has been topped up.\n"
            "• Orders placed with an incorrect Player ID cannot be refunded or redirected.\n"
            "• Delivery times are estimates, not guarantees, during high demand.\n"
            "• We reserve the right to refuse service in cases of suspected fraud."
        ),
    },
    "privacy_text": {
        "label": "🔒 Privacy Policy",
        "type": "text",
        "default": (
            "🔒 <b>Privacy Policy</b>\n\n"
            "We only store the information needed to process your orders — Telegram ID, "
            "order history, and wallet balance. We never share your data with third parties "
            "except as required to fulfil your order."
        ),
    },
    "about_text": {
        "label": "ℹ️ About Us",
        "type": "text",
        "default": (
            "ℹ️ <b>About {brand}</b>\n\n"
            "We're a fast, secure BGMI UC & Free Fire Diamond top-up store trusted by "
            "thousands of gamers. Instant delivery, real support, no scams."
        ),
    },
    "announcement_channel_url": {
        "label": "📢 Announcement Channel Link",
        "type": "text",
        "default": "https://t.me/{channel}",
    },
}


def _fill_placeholders(text: str) -> str:
    return text.format(
        brand=config.BRAND_NAME,
        channel=config.CHANNEL_USERNAME,
        vip_discount=f"{config.VIP_DISCOUNT_PERCENT:g}",
    )


async def get_setting(key: str) -> str:
    async with SessionLocal() as session:
        result = await session.execute(select(BotSetting).where(BotSetting.key == key))
        row = result.scalar_one_or_none()
    if row and row.value:
        return row.value
    default = CONTENT_REGISTRY.get(key, {}).get("default", "")
    return _fill_placeholders(default) if default else default


async def set_setting(key: str, value: str) -> None:
    async with SessionLocal() as session:
        result = await session.execute(select(BotSetting).where(BotSetting.key == key))
        row = result.scalar_one_or_none()
        if row:
            row.value = value
        else:
            session.add(BotSetting(key=key, value=value))
        await session.commit()


async def get_welcome_media() -> tuple[str, str] | None:
    """Returns (media_type, file_id) or None if no welcome media is set."""
    raw = await get_setting("welcome_media")
    if not raw or ":" not in raw:
        return None
    media_type, file_id = raw.split(":", 1)
    if media_type not in ("photo", "video") or not file_id:
        return None
    return media_type, file_id
