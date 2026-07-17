from aiogram.fsm.state import State, StatesGroup


class BuyFlow(StatesGroup):
    choosing_game = State()
    choosing_package = State()
    entering_custom_amount = State()
    entering_player_id = State()
    reviewing_summary = State()
    choosing_payment = State()
    entering_coupon = State()
    entering_utr = State()
    uploading_screenshot = State()


class WalletFlow(StatesGroup):
    entering_add_amount = State()
    entering_topup_utr = State()
    uploading_topup_screenshot = State()
    entering_withdraw_amount = State()


class SupportFlow(StatesGroup):
    entering_ticket_subject = State()
    entering_ticket_message = State()


class AdminFlow(StatesGroup):
    entering_broadcast = State()
    entering_new_product = State()
    entering_ban_id = State()
    entering_order_note = State()
    entering_coupon = State()
    entering_topup_note = State()
    editing_content = State()
    entering_ticket_reply = State()
    entering_user_search = State()
    entering_flash_sale = State()
