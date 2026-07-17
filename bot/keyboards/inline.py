from aiogram.enums import ButtonStyle
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder

from bot.db.models import Product, OrderStatus


def nav_row(back: str | None = None, home: bool = True, cancel: str | None = None) -> list[InlineKeyboardButton]:
    row = []
    if back:
        row.append(InlineKeyboardButton(text="⬅️ Back", callback_data=back))
    if home:
        row.append(InlineKeyboardButton(text="🏠 Home", callback_data="nav:home"))
    if cancel:
        row.append(InlineKeyboardButton(text="❌ Cancel", callback_data=cancel, style=ButtonStyle.DANGER))
    return row


def home_menu() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="🛒 Buy Now", callback_data="buy:start", style=ButtonStyle.PRIMARY)
    b.button(text="🔥 Offers", callback_data="nav:offers")
    b.button(text="⭐ VIP", callback_data="nav:vip", style=ButtonStyle.SUCCESS)
    b.button(text="🌟 Reviews", callback_data="nav:reviews")
    b.button(text="☰ More", callback_data="nav:more")
    b.button(text="📢 Channel", callback_data="nav:channel")
    b.adjust(2, 2, 2)
    return b.as_markup()


def more_menu() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="📋 Price List", callback_data="nav:pricelist")
    b.button(text="🎁 Rewards", callback_data="nav:rewards")
    b.button(text="🎰 Daily Spin", callback_data="nav:spin", style=ButtonStyle.SUCCESS)
    b.button(text="📜 Terms & Conditions", callback_data="nav:terms")
    b.button(text="🔒 Privacy Policy", callback_data="nav:privacy")
    b.button(text="ℹ️ About Us", callback_data="nav:about")
    b.adjust(1)
    b.row(*nav_row())
    return b.as_markup()


def choose_game() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    # Colors nod to each game's brand accent within Telegram's 3-color limit
    b.button(text="🔫 BGMI UC", callback_data="buy:game:bgmi_uc", style=ButtonStyle.PRIMARY)
    b.button(text="🔥 Free Fire Diamond", callback_data="buy:game:freefire_diamond", style=ButtonStyle.DANGER)
    b.button(text="🎁 Gift Cards", callback_data="buy:game:gift_card", style=ButtonStyle.SUCCESS)
    b.row(InlineKeyboardButton(text="🏠 Home", callback_data="nav:home"))
    b.adjust(1)
    return b.as_markup()


def choose_package(products: list[Product]) -> InlineKeyboardMarkup:
    unit_by_game = {
        "bgmi_uc": "UC",
        "freefire_diamond": "💎",
        "gift_card": "",
    }
    b = InlineKeyboardBuilder()
    for p in products:
        unit = unit_by_game.get(p.game.value, "")
        label = f"{'🔥 ' if p.is_popular else ''}{p.amount}{unit} — ₹{p.price:g}"
        style = ButtonStyle.SUCCESS if p.is_popular else None
        b.button(text=label, callback_data=f"buy:pkg:{p.id}", style=style)
    b.button(text="✏️ Custom Amount", callback_data="buy:custom")
    b.adjust(1)
    b.row(*nav_row(back="buy:start"))
    return b.as_markup()


def order_summary_actions() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="✅ Confirm", callback_data="buy:confirm", style=ButtonStyle.SUCCESS)
    b.button(text="⬅️ Back", callback_data="buy:back_to_id")
    b.button(text="❌ Cancel", callback_data="buy:cancel", style=ButtonStyle.DANGER)
    b.adjust(1)
    return b.as_markup()


def payment_methods(wallet_balance: float, reward_points: int = 0) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="📱 UPI QR", callback_data="pay:upi_qr", style=ButtonStyle.PRIMARY)
    b.button(text="🆔 UPI ID", callback_data="pay:upi_id", style=ButtonStyle.PRIMARY)
    b.button(text=f"👛 Wallet (₹{wallet_balance:g})", callback_data="pay:wallet", style=ButtonStyle.SUCCESS)
    b.button(text="🏷️ Coupon", callback_data="pay:coupon")
    if reward_points >= 50:
        b.button(text=f"🎯 Redeem {reward_points} pts", callback_data="pay:redeem_points")
    b.adjust(1)
    b.row(*nav_row(back="buy:back_to_summary", cancel="buy:cancel"))
    return b.as_markup()


def payment_proof_choice() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="📸 Upload Screenshot", callback_data="pay:upload_ss", style=ButtonStyle.PRIMARY)
    b.button(text="🔢 Enter UTR Number", callback_data="pay:enter_utr", style=ButtonStyle.PRIMARY)
    b.adjust(1)
    return b.as_markup()


def order_tracking_actions(order_id: int) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="🔄 Refresh", callback_data=f"order:refresh:{order_id}", style=ButtonStyle.PRIMARY)
    b.button(text="🧾 Invoice", callback_data=f"order:invoice:{order_id}")
    b.button(text="📞 Support", callback_data="nav:support")
    b.row(*nav_row())
    b.adjust(2)
    return b.as_markup()


def wallet_menu() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="➕ Add Money", callback_data="wallet:add", style=ButtonStyle.SUCCESS)
    b.button(text="📜 History", callback_data="wallet:history")
    b.button(text="🎁 Referral", callback_data="wallet:referral")
    b.button(text="🏧 Withdraw", callback_data="wallet:withdraw", style=ButtonStyle.DANGER)
    b.adjust(2)
    b.row(*nav_row())
    return b.as_markup()


def profile_menu() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="📦 My Orders", callback_data="nav:orders")
    b.button(text="🔗 Referral Link", callback_data="wallet:referral")
    b.button(text="⚙️ Settings", callback_data="nav:settings")
    b.adjust(1)
    b.row(*nav_row())
    return b.as_markup()


def support_menu() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="💬 Contact Admin", url="https://t.me/yoursupport")
    b.button(text="🎫 Create Ticket", callback_data="support:ticket", style=ButtonStyle.PRIMARY)
    b.button(text="↩️ Refund Request", callback_data="support:refund", style=ButtonStyle.DANGER)
    b.button(text="❓ FAQ", callback_data="nav:faq")
    b.adjust(1)
    b.row(*nav_row())
    return b.as_markup()


def orders_list_keyboard(orders) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    status_style = {
        OrderStatus.PENDING: None,
        OrderStatus.PAYMENT_VERIFICATION: None,
        OrderStatus.PROCESSING: ButtonStyle.PRIMARY,
        OrderStatus.COMPLETED: ButtonStyle.SUCCESS,
        OrderStatus.CANCELLED: ButtonStyle.DANGER,
    }
    status_emoji = {
        OrderStatus.PENDING: "🟡",
        OrderStatus.PAYMENT_VERIFICATION: "🔎",
        OrderStatus.PROCESSING: "⚙️",
        OrderStatus.COMPLETED: "✅",
        OrderStatus.CANCELLED: "❌",
    }
    for o in orders:
        b.button(
            text=f"{status_emoji.get(o.status, '•')} #{o.id} {o.package_name} — ₹{o.final_price:g}",
            callback_data=f"order:view:{o.id}",
            style=status_style.get(o.status),
        )
    b.adjust(1)
    b.row(*nav_row())
    return b.as_markup()


def home_button() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text="🏠 Home", callback_data="nav:home"))
    return b.as_markup()


def vip_menu(is_vip: bool) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    if is_vip:
        b.button(text="🔁 Renew VIP (+30 days)", callback_data="vip:buy", style=ButtonStyle.SUCCESS)
    else:
        b.button(text="⭐ Become VIP", callback_data="vip:buy", style=ButtonStyle.SUCCESS)
    b.adjust(1)
    b.row(*nav_row())
    return b.as_markup()


def offers_menu() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="🛒 Buy Now", callback_data="buy:start", style=ButtonStyle.PRIMARY)
    b.row(*nav_row())
    return b.as_markup()


def settings_menu(user) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    lang_label = "🇮🇳 Switch to Hindi" if user.language == "en" else "🇬🇧 Switch to English"
    notif_label = "🔕 Turn Off Notifications" if user.notifications_enabled else "🔔 Turn On Notifications"
    b.button(text=lang_label, callback_data="settings:toggle_lang", style=ButtonStyle.PRIMARY)
    b.button(text=notif_label, callback_data="settings:toggle_notif")
    b.adjust(1)
    b.row(*nav_row())
    return b.as_markup()


def review_prompt_kb(order_id: int) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    styles = {5: ButtonStyle.SUCCESS, 4: ButtonStyle.PRIMARY, 3: None}
    for stars in (5, 4, 3):
        b.button(text="⭐" * stars, callback_data=f"review:rate:{order_id}:{stars}", style=styles[stars])
    b.adjust(3)
    return b.as_markup()


def admin_topup_review_kb(topup_id: int) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="✅ Approve", callback_data=f"admin:topup:approve:{topup_id}", style=ButtonStyle.SUCCESS)
    b.button(text="❌ Reject", callback_data=f"admin:topup:reject:{topup_id}", style=ButtonStyle.DANGER)
    b.adjust(2)
    return b.as_markup()


def admin_product_row_kb(product) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    toggle_label = "🔴 Deactivate" if product.is_active else "🟢 Activate"
    toggle_style = ButtonStyle.DANGER if product.is_active else ButtonStyle.SUCCESS
    b.button(text=toggle_label, callback_data=f"admin:product:toggle:{product.id}", style=toggle_style)
    return b.as_markup()
