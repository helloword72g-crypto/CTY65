from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery

from bot.db.engine import SessionLocal
from bot.db.models import User, SupportTicket
from bot.keyboards.inline import support_menu, home_button
from bot.states.flows import SupportFlow
from bot.utils.messaging import render
from bot.utils.settings_store import get_setting

router = Router(name="support")


@router.message(F.text == "📞 Support")
@router.callback_query(F.data == "nav:support")
async def support_home(event, db_user: User):
    text = "📞 <b>Support Center</b>\n\nHow can we help you today?"
    await render(event, text, support_menu())


@router.callback_query(F.data == "nav:faq")
async def faq(call: CallbackQuery):
    text = await get_setting("faq_text")
    await render(call, text, home_button())


@router.callback_query(F.data == "support:ticket")
async def create_ticket_start(call: CallbackQuery, state: FSMContext):
    await state.set_state(SupportFlow.entering_ticket_subject)
    await render(call, "🎫 What's your ticket about? (short subject)", home_button())


@router.message(SupportFlow.entering_ticket_subject)
async def ticket_subject(message: Message, state: FSMContext):
    await state.update_data(subject=message.text.strip())
    await state.set_state(SupportFlow.entering_ticket_message)
    await message.answer("✍️ Describe your issue in detail:")


@router.message(SupportFlow.entering_ticket_message)
async def ticket_message(message: Message, state: FSMContext, db_user: User):
    data = await state.get_data()
    async with SessionLocal() as session:
        ticket = SupportTicket(user_id=db_user.id, subject=data["subject"], message=message.text.strip())
        session.add(ticket)
        await session.commit()
        await session.refresh(ticket)
    await state.clear()
    await message.answer(
        f"✅ Ticket #{ticket.id} created. Our team will respond soon.",
        reply_markup=home_button(),
    )


@router.callback_query(F.data == "support:refund")
async def refund_request(call: CallbackQuery, state: FSMContext):
    await state.update_data(subject="Refund Request")
    await state.set_state(SupportFlow.entering_ticket_message)
    await render(call, "↩️ Please describe the order and reason for your refund request:", home_button())
