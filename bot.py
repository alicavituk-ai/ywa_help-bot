import asyncio
import logging
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

import os

BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
# Второй админ. Если переменная не задана — заявки уйдут только первому.
ADMIN_ID2 = int(os.getenv("ADMIN_ID2", "0"))

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# Список всех админов, которым приходят заявки
ADMINS = [a for a in [ADMIN_ID, ADMIN_ID2] if a]

# Хранилище заявок (в реальном боте лучше использовать базу данных)
active_requests = {}
user_states = {} # Связь: id_пользователя -> id_заявки для чата

CHALLENGES = [
    ("Амеба", "ch_ameba"),
    ("Исчезновение", "ch_disappear"),
    ("Бдительность", "ch_vigilance"),
    ("Смятение", "ch_confusion"),
    ("Сбой", "ch_glitch"),
    ("Горение", "ch_burning"),
    ("Конвееры", "ch_conveyors"),
    ("Пули", "ch_bullets"),
    ("Фазирование", "ch_phasing"),
]

TIMES = [
    ("Утро(6-12)", "tm_morning"),
    ("День(12-18)", "tm_day"),
    ("Вечер(18-0)", "tm_evening"),
    ("Ночь(0-6)", "tm_night"),
]

challenge_names = {cd: name for name, cd in CHALLENGES}

class Form(StatesGroup):
    challenge = State()
    friends = State()
    wins = State()
    time = State()
    nick = State()

# --- КЛАВИАТУРЫ С ГАЛОЧКАМИ ---
def build_challenge_kb(selected):
    rows = []
    for i in range(0, len(CHALLENGES), 2):
        row = []
        for name, cd in CHALLENGES[i:i+2]:
            mark = "✅ " if cd in selected else ""
            row.append(InlineKeyboardButton(text=mark + name, callback_data=cd))
        rows.append(row)
    rows.append([InlineKeyboardButton(text="Продолжить ➡️", callback_data="step_friends")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def build_friends_kb(selected=None):
    yes = "✅ Да" if selected == "Да" else "Да"
    no = "✅ Нет" if selected == "Нет" else "Нет"
    rows = [
        [InlineKeyboardButton(text=yes, callback_data="fr_yes"),
         InlineKeyboardButton(text=no, callback_data="fr_no")]
    ]
    if selected:
        rows.append([InlineKeyboardButton(text="Продолжить ➡️", callback_data="step_wins")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def build_time_kb(selected=None):
    rows = []
    for i in range(0, len(TIMES), 2):
        row = []
        for name, cd in TIMES[i:i+2]:
            mark = "✅ " if selected == cd else ""
            row.append(InlineKeyboardButton(text=mark + name, callback_data=cd))
        rows.append(row)
    if selected:
        rows.append([InlineKeyboardButton(text="Продолжить ➡️", callback_data="step_finish")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

# --- ГЛАВНОЕ МЕНЮ ---
@dp.message(Command("start"))
async def cmd_start(message: types.Message, state: FSMContext):
    await state.clear()
    kb_main = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📝 Оставить заявку", callback_data="start_form")],
        [InlineKeyboardButton(text="📚 Гайды по челленджам", callback_data="show_guides")]
    ])
    await message.answer("привет!! это бот для помощи прохождение челленджей от увы, здесь тебе помогут пройти почти любой челлендж\n\nВыбери, что тебе нужно:", reply_markup=kb_main)

# --- ШАГ 1: выбор челленджа (можно несколько, с галочками) ---
@dp.callback_query(F.data == "start_form")
async def start_form(callback: types.CallbackQuery, state: FSMContext):
    await state.set_state(Form.challenge)
    await state.update_data(ch_selected=[])
    await callback.message.edit_text("какой челлендж тебе нужен??\n(можно выбрать несколько, потом нажми Продолжить)", reply_markup=build_challenge_kb([]))
    await callback.answer()

@dp.callback_query(Form.challenge, F.data.startswith("ch_"))
async def process_challenge(callback: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    selected = data.get("ch_selected", [])
    if callback.data in selected:
        selected.remove(callback.data)  # повторное нажатие снимает галочку
    else:
        selected.append(callback.data)
    await state.update_data(ch_selected=selected)
    await callback.message.edit_reply_markup(reply_markup=build_challenge_kb(selected))
    await callback.answer()

# Дальше не пустит, пока не выбран хотя бы один челлендж
@dp.callback_query(Form.challenge, F.data == "step_friends")
async def ask_friends(callback: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    if not data.get("ch_selected"):
        await callback.answer("сначала выбери хотя бы один челлендж!", show_alert=True)
        return
    await callback.message.edit_text("есть ли я у тебя в друзьях?", reply_markup=build_friends_kb())
    await state.set_state(Form.friends)
    await callback.answer()

# --- ШАГ 2: друзья (с галочкой, продолжение появляется после выбора) ---
@dp.callback_query(Form.friends, F.data.startswith("fr_"))
async def process_friends(callback: types.CallbackQuery, state: FSMContext):
    val = "Да" if callback.data == "fr_yes" else "Нет"
    await state.update_data(friends=val)
    await callback.message.edit_reply_markup(reply_markup=build_friends_kb(val))
    await callback.answer()

@dp.callback_query(Form.friends, F.data == "step_wins")
async def ask_wins(callback: types.CallbackQuery, state: FSMContext):
    await callback.message.edit_text("сколько у тебя побед в сапере?\n(Напиши число)")
    await state.set_state(Form.wins)
    await callback.answer()

# --- ШАГ 3: победы (только цифры!) ---
@dp.message(Form.wins)
async def process_wins(message: types.Message, state: FSMContext):
    text = (message.text or "").strip()
    if not text.isdigit():
        await message.answer("напиши цифрами!")
        return
    await state.update_data(wins=text)

    kb = build_time_kb()
    await message.answer("в какое время ты можешь играть?", reply_markup=kb)
    await state.set_state(Form.time)

# --- ШАГ 4: время (с галочкой, продолжение после выбора) ---
@dp.callback_query(Form.time, F.data.startswith("tm_"))
async def process_time(callback: types.CallbackQuery, state: FSMContext):
    await state.update_data(time=callback.data)
    await callback.message.edit_reply_markup(reply_markup=build_time_kb(callback.data))
    await callback.answer()

@dp.callback_query(Form.time, F.data == "step_finish")
async def ask_nick(callback: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    if not data.get("time"):
        await callback.answer("сначала выбери время!", show_alert=True)
        return
    await callback.message.edit_text("какой у тебя ник в роблоксе?\nнапиши без смайлов и пробелов")
    await state.set_state(Form.nick)
    await callback.answer()

# --- ШАГ 5: ник в роблоксе и финал ---
@dp.message(Form.nick)
async def process_nick(message: types.Message, state: FSMContext):
    nick = (message.text or "").strip()
    # только буквы, цифры и _ — без пробелов и смайлов
    if not nick or " " in nick or not all(ch.isalnum() or ch == "_" for ch in nick) or len(nick) > 20:
        await message.answer("ник должен быть без смайлов и пробелов (только буквы, цифры и _), и не длиннее 20 символов. попробуй еще раз:")
        return
    await state.update_data(nick=nick)
    user_data = await state.get_data()

    # Генерируем ID заявки
    req_id = str(message.from_user.id)
    active_requests[req_id] = {
        "user_id": message.from_user.id,
        "username": message.from_user.username,
        "data": user_data
    }

    # Кнопка отмены
    kb_cancel = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Отменить заявку", callback_data="cancel_req")]
    ])

    challenges = ", ".join(challenge_names.get(cd, "Неизвестно") for cd in user_data.get("ch_selected", []))

    # Отправляем анкету всем админам
    report = (
        f"🔔 Новая заявка!\n\n"
        f"👤 От: @{message.from_user.username} (ID: {message.from_user.id})\n"
        f"🕹 Ник в роблоксе: {nick}\n"
        f"🎯 Челлендж: {challenges}\n"
        f"🤝 Друзья: {user_data.get('friends')}\n"
        f"🏆 Побед: {user_data.get('wins')}\n"
        f"⏰ Время: {challenge_names.get(user_data.get('time'), user_data.get('time'))}"
    )

    kb_admin = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Принять и начать чат", callback_data=f"accept_{req_id}")]
    ])

    for admin_id in ADMINS:
        try:
            await bot.send_message(chat_id=admin_id, text=report, reply_markup=kb_admin)
        except Exception as e:
            logging.error(f"Ошибка отправки админу {admin_id}: {e}")

    await message.answer("твоя заявка принята!! в скором времени я возьму ее, если хочешь отменить заявку, нажимай кнопку ниже", reply_markup=kb_cancel)
    await state.clear()

# --- ОТМЕНА ЗАЯВКИ ПОЛЬЗОВАТЕЛЕМ ---
@dp.callback_query(F.data == "cancel_req")
async def cancel_request(callback: types.CallbackQuery):
    req_id = str(callback.from_user.id)
    if req_id in active_requests:
        del active_requests[req_id]
    await callback.message.edit_text("Твоя заявка отменена. Если захочешь записаться снова, напиши /start")
    await callback.answer()

# --- ПРИНЯТИЕ ЗАЯВКИ АДМИНОМ И ЧАТ ---
@dp.callback_query(F.data.startswith("accept_"))
async def accept_request(callback: types.CallbackQuery):
    req_id = callback.data.split("_")[1]

    if req_id not in active_requests:
        await callback.answer("Эта заявка уже отменена или принята другим админом.", show_alert=True)
        return

    user_id = active_requests[req_id]["user_id"]
    username = active_requests[req_id]["username"]

    # Связываем ID админа и юзера для чата
    user_states[callback.from_user.id] = user_id
    user_states[user_id] = callback.from_user.id

    # Уведомляем пользователя
    try:
        await bot.send_message(chat_id=user_id, text="🎉 Ура! Твоя заявка принята. Теперь ты можешь писать сюда, и тебе ответят.")
    except Exception:
        pass

    await callback.message.edit_text(f"Ты принял заявку от @{username}. Теперь все твои сообщения будут пересылаться ему, а его — тебе. Чтобы выйти из чата, напиши /stop_chat")
    await callback.answer()

# --- ЛОГИКА ЧАТА (ПЕРЕСЫЛКА СООБЩЕНИЙ) ---
@dp.message(F.text, ~F.text.startswith("/"))
async def chat_forwarder(message: types.Message):
    sender_id = message.from_user.id

    # Если отправитель в режиме чата
    if sender_id in user_states:
        receiver_id = user_states[sender_id]
        try:
            # Пересылаем сообщение
            await bot.send_message(chat_id=receiver_id, text=f"💬 Сообщение от {'админа' if sender_id in ADMINS else 'пользователя'}:\n\n{message.text}")
        except Exception:
            await message.answer("Не удалось доставить сообщение. Возможно, пользователь заблокировал бота.")
    else:
        # Если это обычный юзер, который не в чате
        if sender_id not in ADMINS:
            await message.answer("Пожалуйста, напиши /start, чтобы оставить заявку.")

# --- ВЫХОД ИЗ ЧАТА ---
@dp.message(Command("stop_chat"))
async def stop_chat(message: types.Message):
    user_id = message.from_user.id
    if user_id in user_states:
        partner_id = user_states[user_id]
        del user_states[user_id]
        if partner_id in user_states:
            del user_states[partner_id]
        await message.answer("Чат завершен.")
        try:
            await bot.send_message(chat_id=partner_id, text="Собеседник завершил чат.")
        except: pass

# --- ГАЙДЫ ---
@dp.callback_query(F.data == "show_guides")
async def show_guides(callback: types.CallbackQuery):
    kb_guides = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🕷️ Амеба", callback_data="g_ameba"),
         InlineKeyboardButton(text="👁️ Бдительность", callback_data="g_vigilance")],
        [InlineKeyboardButton(text="🌪️ Смятение", callback_data="g_confusion"),
         InlineKeyboardButton(text="🔥 Горение", callback_data="g_burning")],
        [InlineKeyboardButton(text="💻 Сбой", callback_data="g_glitch"),
         InlineKeyboardButton(text="⚙️ Конвееры", callback_data="g_conveyors")],
        [InlineKeyboardButton(text="🫥 Исчезновение", callback_data="g_disappear"),
         InlineKeyboardButton(text="🔫 Пули", callback_data="g_bullets")],
        [InlineKeyboardButton(text="👻 Фазирование", callback_data="g_phasing")],
        [InlineKeyboardButton(text="⬅️ Назад в меню", callback_data="back_menu")]
    ])
    await callback.message.edit_text("Выбери челлендж, чтобы прочитать гайд:", reply_markup=kb_guides)
    await callback.answer()

@dp.callback_query(F.data.startswith("g_"))
async def send_guide(callback: types.CallbackQuery):
    guides = {
        "g_ameba": "🕷️ Амеба\n\nОткрывайте клетки по краю, не бойтесь рандомить, думаю этот челлендж больше зависит от удачи.",
        "g_vigilance": "👁️ Бдительность\n\nСчитайте тайминги в голове, прыгайте, если остались на клетках без сейв зоны, старайтесь открывать клетки чаще, чтобы оставаться в безопасности.",
        "g_confusion": "🌪️ Смятение\n\nИспользуй коробку выбора курсора, внимательно следи за цифрами и за тем, где поле открыто, а где нет.",
        "g_burning": "🔥 Горение\n\nХодите четко по клеточкам, чтобы загорались только они, не идите туда, где уже горит огонь, лучше подождите когда он потухнет.",
        "g_glitch": "💻 Сбой\n\nЗдесь главное аккуратность. Если будете спешить, то можете случайно упасть под поле или наступить на мину. Будьте внимательны, следите за флагами, на поле ставятся чужие флаги, и ваши тоже.",
        "g_conveyors": "⚙️ Конвееры\n\nГлавное — прыгать, чтобы не упасть с поля или не наступить на мину, ставьте под себя сейв флаги чтобы случайно не наступить мимо.",
        "g_disappear": "🫥 Исчезновение\n\nКак только вы заспавнились, сразу поставьте все флажки и только потом начните проходить, можете ставить другие флажки туда, где не помните цифр.",
        "g_bullets": "🔫 Пули\n\nЖелательно не попадать ни в какие пули кроме зеленых и синих, сначала научитесь мансить от пуль, понять их траекторию, а потом пытаться проходить.",
        "g_phasing": "👻 Фазирование\n\nТут главное быть осторожным, также на поле есть сейв клетки, если встанете одновременно 4 клетки, то не упадете."
    }
    text = guides.get(callback.data, "Гайд не найден.")
    kb_back = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ Назад к гайдам", callback_data="show_guides")]
    ])
    await callback.message.edit_text(text, reply_markup=kb_back)
    await callback.answer()

@dp.callback_query(F.data == "back_menu")
async def back_menu(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    kb_main = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📝 Оставить заявку", callback_data="start_form")],
        [InlineKeyboardButton(text="📚 Гайды по челленджам", callback_data="show_guides")]
    ])
    await callback.message.edit_text("Главное меню:", reply_markup=kb_main)
    await callback.answer()

# --- ЗАПУСК ---
async def main():
    logging.basicConfig(level=logging.INFO)
    await dp.start_polling(bot)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Бот остановлен")
    
