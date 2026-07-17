from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select, desc

from bot.db.engine import SessionLocal
from bot.db.models import Review, User
from bot.keyboards.inline import home_button
from bot.utils.messaging import render

router = Router(name="reviews")


class ReviewFlow(StatesGroup):
    entering_text = State()


@router.callback_query(F.data.startswith("review:rate:"))
async def review_rate(call: CallbackQuery, state: FSMContext):
    _, _, order_id_str, stars_str = call.data.split(":")
    await state.update_data(review_order_id=int(order_id_str), review_stars=int(stars_str))
    await state.set_state(ReviewFlow.entering_text)
    await render(
        call,
        "✍️ Thanks! Add a comment, or send a photo/video of your delivery (or send '-' to skip):",
        home_button(),
    )


async def _save_review(db_user: User, state: FSMContext, text: str = "",
                        photo_file_id: str | None = None, video_file_id: str | None = None) -> None:
    data = await state.get_data()
    async with SessionLocal() as session:
        session.add(Review(
            user_id=db_user.id, order_id=data["review_order_id"],
            rating=data["review_stars"], text=text.strip(),
            photo_file_id=photo_file_id, video_file_id=video_file_id,
        ))
        await session.commit()
    await state.clear()


@router.message(ReviewFlow.entering_text, F.photo)
async def review_photo(message: Message, state: FSMContext, db_user: User):
    await _save_review(db_user, state, text=message.caption or "", photo_file_id=message.photo[-1].file_id)
    await message.answer("🌟 Thanks for your photo review! It'll appear once approved by our team.", reply_markup=home_button())


@router.message(ReviewFlow.entering_text, F.video)
async def review_video(message: Message, state: FSMContext, db_user: User):
    await _save_review(db_user, state, text=message.caption or "", video_file_id=message.video.file_id)
    await message.answer("🌟 Thanks for your video review! It'll appear once approved by our team.", reply_markup=home_button())


@router.message(ReviewFlow.entering_text, F.text)
async def review_text(message: Message, state: FSMContext, db_user: User):
    text = "" if message.text.strip() == "-" else message.text
    await _save_review(db_user, state, text=text)
    await message.answer("🌟 Thanks for your feedback! It'll appear once approved by our team.", reply_markup=home_button())


@router.callback_query(F.data == "nav:reviews")
async def show_reviews(call: CallbackQuery):
    async with SessionLocal() as session:
        result = await session.execute(
            select(Review).where(Review.is_approved == True).order_by(desc(Review.created_at)).limit(8)
        )
        reviews = result.scalars().all()

    if not reviews:
        await render(call, "⭐ No reviews yet — be the first to order and leave one!", home_button())
        return

    await call.answer()
    text_reviews = [r for r in reviews if not r.photo_file_id and not r.video_file_id]
    media_reviews = [r for r in reviews if r.photo_file_id or r.video_file_id]

    lines = ["⭐ <b>Customer Reviews</b>\n"]
    for r in text_reviews:
        stars = "⭐" * r.rating
        snippet = f" — {r.text}" if r.text else ""
        lines.append(f"{stars}{snippet}")
    await render(call, "\n".join(lines), home_button())

    for r in media_reviews:
        caption = f"{'⭐' * r.rating}" + (f" — {r.text}" if r.text else "")
        if r.photo_file_id:
            await call.message.answer_photo(r.photo_file_id, caption=caption)
        elif r.video_file_id:
            await call.message.answer_video(r.video_file_id, caption=caption)
