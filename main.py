from telebot import TeleBot, types
import random
import asyncio
import re
import html
import uuid
from typing import Dict, Any
import threading
from datetime import datetime

from settings.config import *
from module.platega import *

bot = TeleBot(config.token)

platega = PlategaIO(config.platega_id, 
                    config.platega_key
                )

TG_EMOJI_IDS = {
    "✅": "5825794181183836432",
    "👇": "5875008416132370818",
    "❌": "5870657884844462243",
    "📜": "5870931487146119264",
    "🔒": "5879895758202735862",
    "⏳": "5776213190387961618",
    "💳": "5927169041595634481",
    "🔍": "5874960879434338403",
    "✔": "5825794181183836432",
}

BTN_EMOJI_PAY = "💳"
BTN_EMOJI_CHECK = "🔍"
BTN_EMOJI_POLICY = "📜"
BTN_EMOJI_PRIVACY = "🔒"

PAYMENTS: Dict[str, Dict[str, Any]] = {}
INLINE_PAYMENT_DRAFTS: Dict[str, Dict[str, Any]] = {}


def add_tg_emoji_markup(text: str) -> str:
    if not isinstance(text, str) or not text:
        return text
    result = text
    for emoji_char, emoji_id in TG_EMOJI_IDS.items():
        result = result.replace(emoji_char, f'<tg-emoji emoji-id="{emoji_id}">{emoji_char}</tg-emoji>')
    return result


def patch_bot_output_methods():
    orig_send_message = bot.send_message
    orig_edit_message_text = bot.edit_message_text
    orig_reply_to = bot.reply_to

    def wrapped_send_message(chat_id, text, *args, **kwargs):
        kwargs.setdefault("parse_mode", "HTML")
        return orig_send_message(chat_id, add_tg_emoji_markup(text), *args, **kwargs)

    def wrapped_edit_message_text(text=None, *args, **kwargs):
        if text is not None:
            text = add_tg_emoji_markup(text)
        elif "text" in kwargs:
            kwargs["text"] = add_tg_emoji_markup(kwargs["text"])
        kwargs.setdefault("parse_mode", "HTML")
        return orig_edit_message_text(text=text, *args, **kwargs)

    def wrapped_reply_to(message, text, *args, **kwargs):
        kwargs.setdefault("parse_mode", "HTML")
        return orig_reply_to(message, add_tg_emoji_markup(text), *args, **kwargs)

    bot.send_message = wrapped_send_message
    bot.edit_message_text = wrapped_edit_message_text
    bot.reply_to = wrapped_reply_to


def format_creator_label(user) -> str:
    if not user:
        return "—"
    name = " ".join(p for p in (getattr(user, "first_name", None) or "", getattr(user, "last_name", None) or "") if p).strip()
    if not name:
        name = str(getattr(user, "id", ""))
    return html.escape(name)


def build_payment_text(id_pay: str, amount: str, failed_check: bool = False, creator_label: str = "—") -> str:
    text = f'''<b>Заказ</b> <code>#{id_pay}</code> от <code>{datetime.now().strftime("%d.%m.%Y %H:%M")}</code>

✅ <b>Платежная форма для вас создана</b>
├ <b>Сумма:</b> <code>{amount}₽</code>
├ <b>Время действия счета:</b> <code>30 минут</code>
└ <b>Создал чек:</b> <code>{creator_label}</code>'''

    if failed_check:
        text += f'''
        
❌ Оплата пока что не прошла! Попробуйте снова через пару секунд'''
    else:
        text += f'''
        
👇 <b><i>Для оплаты перейдите по ссылке ниже</i></b>'''
    return text


def build_paid_text(id_pay: str, amount: str, creator_label: str = "—") -> str:
    return f'''<b>Заказ</b> <code>#{id_pay}</code> от <code>{datetime.now().strftime("%d.%m.%Y %H:%M")}</code>

✅ <b>Платежная форма для вас создана</b>
├ <b>Сумма:</b> <code>{amount}₽</code>
├ <b>Время действия счета:</b> <code>30 минут</code>
└ <b>Создал чек:</b> <code>{creator_label}</code>
        
✔ <b>Оплата успешно прошла! Для дальнейшего получения товара обратитесь к менеджеру</b>'''


def build_payment_keyboard(pay_url: str, id_pay: str):
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton(
        text=f"{BTN_EMOJI_PAY} Оплатить с помощью СБП",
        url=pay_url
    ))
    kb.add(types.InlineKeyboardButton(
        text=f"{BTN_EMOJI_CHECK} Проверить оплату",
        callback_data=f"check_pay:{id_pay}"
    ))
    kb.add(
        types.InlineKeyboardButton(
            text=f"{BTN_EMOJI_POLICY} Пользовательское соглашение",
            url="https://telegra.ph/POLZOVATELSKOE-SOGLASHENIE-OTVETY-PRO-03-29"
        )
    )
    return kb

def start_payment_check(transaction_id: str, id_pay: str, amount: str, user_id: int):
    async def start_check():
        await check_sbp(
            transaction_id=transaction_id,
            id_pay=id_pay,
            count=str(amount),
            user_id=user_id,
            bot=bot,
            max_checks=180
        )

    loop = asyncio.new_event_loop()
    task = loop.create_task(start_check())

    def run_loop():
        asyncio.set_event_loop(loop)
        loop.run_until_complete(task)

    thread = threading.Thread(target=run_loop)
    thread.daemon = True
    thread.start()


def create_payment_for_user(message, amount: str):
    id_pay = generate_random_string()
    creator_label = format_creator_label(message.from_user)
    loading_msg = bot.send_message(
        message.chat.id,
        "⏳ <b>Создание ссылки...</b>",
        parse_mode="HTML"
    )

    pay_link = platega.create(amount=int(amount), description=f'Заказ #{id_pay}')
    kb = build_payment_keyboard(pay_url=pay_link['redirect'], id_pay=id_pay)

    bot.edit_message_text(
        build_payment_text(id_pay=id_pay, amount=amount, creator_label=creator_label),
        chat_id=loading_msg.chat.id,
        message_id=loading_msg.message_id,
        parse_mode="HTML",
        reply_markup=kb
    )

    PAYMENTS[id_pay] = {
        "transaction_id": pay_link["transactionId"],
        "redirect": pay_link["redirect"],
        "amount": str(amount),
        "user_id": message.from_user.id,
        "chat_id": loading_msg.chat.id,
        "message_id": loading_msg.message_id,
        "creator_label": creator_label,
        "is_paid": False
    }

    start_payment_check(
        transaction_id=pay_link["transactionId"],
        id_pay=id_pay,
        amount=str(amount),
        user_id=message.from_user.id
    )


def create_payment_for_inline(amount: str, user_id: int, inline_message_id: str, creator_label: str):
    id_pay = generate_random_string()
    pay_link = platega.create(amount=int(amount), description=f'Заказ #{id_pay}')
    kb = build_payment_keyboard(pay_url=pay_link['redirect'], id_pay=id_pay)

    bot.edit_message_text(
        build_payment_text(id_pay=id_pay, amount=amount, creator_label=creator_label),
        inline_message_id=inline_message_id,
        parse_mode="HTML",
        reply_markup=kb
    )

    PAYMENTS[id_pay] = {
        "transaction_id": pay_link["transactionId"],
        "redirect": pay_link["redirect"],
        "amount": str(amount),
        "user_id": user_id,
        "inline_message_id": inline_message_id,
        "creator_label": creator_label,
        "is_paid": False
    }

    start_payment_check(
        transaction_id=pay_link["transactionId"],
        id_pay=id_pay,
        amount=str(amount),
        user_id=user_id
    )

@bot.message_handler(commands=['start'])
def command_start(message):
    arg = message.text.split(' ')
    if len(arg) >= 2 and arg[1].isdigit():
        create_payment_for_user(message, arg[1])


@bot.inline_handler(func=lambda query: True)
def inline_query_handler(query):
    q = (query.query or "").strip()
    amount = None

    direct_amount = re.match(r'^(\d+)$', q)
    if direct_amount:
        amount = direct_amount.group(1)

    if amount is None:
        create_match = re.match(r'^(?:создать\s+чек\s+на)\s+(\d+)\s*(?:₽|руб|р)?\.?$', q, flags=re.IGNORECASE)
        if create_match:
            amount = create_match.group(1)

    results = []
    if amount is not None:
        result_id = str(uuid.uuid4())
        INLINE_PAYMENT_DRAFTS[result_id] = {
            "amount": amount,
            "user_id": query.from_user.id,
            "creator_label": format_creator_label(query.from_user),
        }
        preview_text = "⏳ <b>Создание ссылки...</b>"
        placeholder_kb = types.InlineKeyboardMarkup()
        placeholder_kb.add(types.InlineKeyboardButton(text="·", callback_data="noop"))
        results.append(
            types.InlineQueryResultArticle(
                id=result_id,
                title=f"Создать чек на {amount}₽",
                description="После отправки чек создастся автоматически",
                input_message_content=types.InputTextMessageContent(
                    preview_text,
                    parse_mode="HTML"
                ),
                reply_markup=placeholder_kb
            )
        )
    else:
        results.append(
            types.InlineQueryResultArticle(
                id=str(uuid.uuid4()),
                title="Формат: 300 или Создать чек на 300",
                description="Введите сумму для создания инлайн-чека",
                input_message_content=types.InputTextMessageContent(
                    "Введите сумму в inline-запросе, например: 300",
                    parse_mode="HTML"
                )
            )
        )

    bot.answer_inline_query(query.id, results, cache_time=1, is_personal=True)


@bot.chosen_inline_handler(func=lambda chosen: True)
def chosen_inline_handler(chosen):
    try:
        inline_message_id = getattr(chosen, "inline_message_id", None)
        if not inline_message_id:
            return

        draft = INLINE_PAYMENT_DRAFTS.get(chosen.result_id)
        if not draft:
            return

        create_payment_for_inline(
            amount=str(draft["amount"]),
            user_id=int(draft["user_id"]),
            inline_message_id=inline_message_id,
            creator_label=draft.get("creator_label") or "—",
        )

        INLINE_PAYMENT_DRAFTS.pop(chosen.result_id, None)
    except Exception as e:
        print(f"Chosen inline create error: {e}")


@bot.callback_query_handler(func=lambda call: call.data == "noop")
def noop_callback(call):
    bot.answer_callback_query(call.id)


@bot.message_handler(func=lambda message: True, content_types=['text'])
def mention_amount_handler(message):
    if not message.text:
        return

    text = message.text.strip()
    mention_match = re.match(r'^@([A-Za-z0-9_]{5,})\s+(\d+)$', text)

    if mention_match:
        mentioned_username = mention_match.group(1).lower()
        amount = mention_match.group(2)
        bot_username = bot.get_me().username.lower()

        if mentioned_username == bot_username:
            create_payment_for_user(message, amount)
        return

    create_match = re.match(r'^(создать\s+чек\s+на)\s+(\d+)\s*(?:₽|руб|р)?\.?$', text, flags=re.IGNORECASE)
    if create_match:
        amount = create_match.group(2)
        create_payment_for_user(message, amount)


@bot.callback_query_handler(func=lambda call: call.data.startswith("check_pay:"))
def check_payment_callback(call):
    id_pay = call.data.split(":", 1)[1]
    payment_data = PAYMENTS.get(id_pay)

    if not payment_data:
        bot.answer_callback_query(call.id, "Данные платежа не найдены или устарели.", show_alert=True)
        return

    try:
        status = platega.check(transaction_id=payment_data["transaction_id"])
        if status == 'CONFIRMED':
            payment_data["is_paid"] = True
            creator_label = payment_data.get("creator_label") or "—"
            paid_text = build_paid_text(id_pay=id_pay, amount=payment_data["amount"], creator_label=creator_label)
            paid_kb = types.InlineKeyboardMarkup()
            paid_kb.add(types.InlineKeyboardButton(
                text=f"{BTN_EMOJI_POLICY} Пользовательское соглашение",
                url="https://telegra.ph/Polzovatelskoe-soglashenie-i-oferta-proekta-ExamsFlow-11-23"
            ))
            paid_kb.add(types.InlineKeyboardButton(
                text=f"{BTN_EMOJI_PRIVACY} Политика конфиденциальности",
                url="https://telegra.ph/Politika-konfidencialnosti-proekta-ExamsFlow-11-23"
            ))
            if call.inline_message_id:
                bot.edit_message_text(
                    paid_text,
                    inline_message_id=call.inline_message_id,
                    parse_mode="HTML",
                    reply_markup=paid_kb
                )
            else:
                bot.edit_message_text(
                    paid_text,
                    chat_id=call.message.chat.id,
                    message_id=call.message.message_id,
                    parse_mode="HTML",
                    reply_markup=paid_kb
                )
            bot.answer_callback_query(call.id, "Оплата уже прошла ✅")
            return

        creator_label = payment_data.get("creator_label") or "—"
        text = build_payment_text(
            id_pay=id_pay,
            amount=payment_data["amount"],
            failed_check=True,
            creator_label=creator_label,
        )
        keyboard = build_payment_keyboard(pay_url=payment_data["redirect"], id_pay=id_pay)
        if call.inline_message_id:
            bot.edit_message_text(
                text,
                inline_message_id=call.inline_message_id,
                parse_mode="HTML",
                reply_markup=keyboard
            )
        else:
            bot.edit_message_text(
                text,
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                parse_mode="HTML",
                reply_markup=keyboard
            )
        bot.answer_callback_query(call.id, "Платеж пока не подтвержден.")
    except Exception:
        bot.answer_callback_query(call.id, "Ошибка проверки, попробуйте снова.", show_alert=True)

async def check_sbp(transaction_id: str, id_pay: str, count: str, user_id: Dict[str, Any], bot, max_checks: int, check_interval: int = 10):
    
    for i in range(1, max_checks + 1):
        try:
            status = platega.check(transaction_id=transaction_id)
            print(status)

            if status == 'CONFIRMED':
                if id_pay in PAYMENTS:
                    PAYMENTS[id_pay]["is_paid"] = True
                for i in config.admin_id:
                    bot.send_message(i, f'<b>Пользователь <code>{bot.get_chat(user_id).first_name}</code> оплатил заказ <code>#{id_pay}</code> на <code>{count}₽</code></b>', parse_mode="HTML")

                break

            elif status == 'CANCELED': 
                bot.send_message(user_id, f"❗ <b>Срок действия платежа <code>#{id_pay}</code> истёк</b>", parse_mode="HTML")
                break

            await asyncio.sleep(check_interval)

        except Exception as e:
            print(f"Ошибка при проверке платежа {transaction_id} на итерации {i}: {e}")
            await asyncio.sleep(check_interval)

def generate_random_string(length=5):
    characters = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'
    return ''.join(random.choice(characters) for _ in range(length))

patch_bot_output_methods()
bot.infinity_polling()