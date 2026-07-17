from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery
from aiogram.enums import ButtonStyle
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import delete

from bot.db.engine import SessionLocal
from bot.db.models import User, BotSetting
from bot.states.flows import AdminFlow
from bot.utils.messaging import render
from bot.utils.settings_store import CONTENT_REGISTRY, get_setting, set_setting

router = Router(name="admin_content")


def is_admin(user: User | None) -> bool:
    from bot.config import config
    return bool(user and (user.is_admin or user.telegram_id in config.ADMIN_IDS))


def content_menu_kb():
    b = InlineKeyboardBuilder()
    for key, meta in CONTENT_REGISTRY.items():
        b.button(text=meta["label"], callback_data=f"admin:content:edit:{key}")
    b.button(text="⬅️ Back to Admin", callback_data="admin:dashboard")
    b.adjust(1)
    return b.as_markup()


def content_edit_kb(key: str):
    b = InlineKeyboardBuilder()
    b.button(text="🗑 Reset to Default", callback_data=f"admin:content:reset:{key}", style=ButtonStyle.DANGER)
    b.button(text="⬅️ Back", callback_data="admin:content")
    b.adjust(1)
    return b.as_markup()


@router.callback_query(F.data == "admin:content")
async def content_menu(call: CallbackQuery, db_user: User):
    if not is_admin(db_user):
        await call.answer("Not authorized.", show_alert=True)
        return
    await render(
        call,
        "🎨 <b>Content Manager</b>\n\nTap anything below to edit it live — changes apply instantly, no redeploy needed.",
        content_menu_kb(),
    )


@router.callback_query(F.data.startswith("admin:content:edit:"))
async def content_edit_prompt(call: CallbackQuery, db_user: User, state: FSMContext):
    if not is_admin(db_user):
        await call.answer("Not authorized.", show_alert=True)
        return
    key = call.data.split(":", 3)[3]
    meta = CONTENT_REGISTRY.get(key)
    if not meta:
        await call.answer("Unknown content key.", show_alert=True)
        return

    await state.set_state(AdminFlow.editing_content)
    await state.update_data(content_key=key)

    current = await get_setting(key)
    if meta["type"] == "media":
        instructions = "📸📹 Send a <b>photo or video</b> to set the new welcome media."
        preview = "Currently: " + ("set" if current else "not set — using default text-only welcome")
    else:
        instructions = "✍️ Send the new text (HTML formatting like &lt;b&gt;bold&lt;/b&gt; is supported)."
        preview = f"Current value:\n\n{current}"

    await render(call, f"✏️ <b>Editing: {meta['label']}</b>\n\n{preview}\n\n{instructions}", content_edit_kb(key))


@router.callback_query(F.data.startswith("admin:content:reset:"))
async def content_reset(call: CallbackQuery, db_user: User):
    if not is_admin(db_user):
        await call.answer("Not authorized.", show_alert=True)
        return
    key = call.data.split(":", 3)[3]
    async with SessionLocal() as session:
        await session.execute(delete(BotSetting).where(BotSetting.key == key))
        await session.commit()
    await call.answer("Reset to default.")
    await content_menu(call, db_user)


@router.message(AdminFlow.editing_content, F.photo)
async def content_receive_photo(message: Message, db_user: User, state: FSMContext):
    if not is_admin(db_user):
        return
    data = await state.get_data()
    key = data.get("content_key")
    if CONTENT_REGISTRY.get(key, {}).get("type") != "media":
        await message.answer("⚠️ This field expects text, not a photo. Send text instead, or go Back and pick a media field.")
        return
    file_id = message.photo[-1].file_id
    await set_setting(key, f"photo:{file_id}")
    await state.clear()
    await message.answer(f"✅ {CONTENT_REGISTRY[key]['label']} updated!")


@router.message(AdminFlow.editing_content, F.video)
async def content_receive_video(message: Message, db_user: User, state: FSMContext):
    if not is_admin(db_user):
        return
    data = await state.get_data()
    key = data.get("content_key")
    if CONTENT_REGISTRY.get(key, {}).get("type") != "media":
        await message.answer("⚠️ This field expects text, not a video. Send text instead, or go Back and pick a media field.")
        return
    file_id = message.video.file_id
    await set_setting(key, f"video:{file_id}")
    await state.clear()
    await message.answer(f"✅ {CONTENT_REGISTRY[key]['label']} updated!")


@router.message(AdminFlow.editing_content, F.text)
async def content_receive_text(message: Message, db_user: User, state: FSMContext):
    if not is_admin(db_user):
        return
    data = await state.get_data()
    key = data.get("content_key")
    meta = CONTENT_REGISTRY.get(key)
    if not meta:
        await state.clear()
        return
    if meta["type"] == "media":
        await message.answer("⚠️ This field expects a photo or video, not text.")
        return
    await set_setting(key, message.text)
    await state.clear()
    await message.answer(f"✅ {meta['label']} updated!")
