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

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# Хранилище заявок (в реальном боте лучше использовать базу данных)
active_requests = {}
user_states = {} # Связь: id_пользователя -> id_заявки для чата

class Form(StatesGroup):
    challenge = State()
    friends = State()
    wins = State()
    time = State()

# --- ГЛАВНОЕ МЕНЮ ---
@dp.message(Command("start"))
async def cmd_start(message: types.Message, state: FSMContext):
    await state.clear()
    kb_main = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📝 Оставить заявку", callback_data="start_form")],
        [InlineKeyboardButton(text="📚 Гайды по челленджам", callback_data="show_guides")]
    ])
    await message.answer("привет!! это бот для помощи прохождение челленджей от увы, здесь тебе помогут пройти почти любой челлендж\n\nВыбери, что тебе нужно:", reply_markup=kb_main)

# --- НАЧАЛО АНКЕТЫ: выбор челленджа ---
@dp.callback_query(F.data == "start_form")
async def start_form(callback: types.CallbackQuery, state: FSMContext):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="амеба", callback_data="ch_ameba"),
         InlineKeyboardButton(text="исчезновение", callback_data="ch_disappear")],
        [InlineKeyboardButton(text="бдительность", callback_data="ch_vigilance"),
         InlineKeyboardButton(text="смятение", callback_data="ch_confusion")],
        [InlineKeyboardButton(text="сбой", callback_data="ch_glitch"),
         InlineKeyboardButton(text="горение", callback_data="ch_burning")],
        [InlineKeyboardButton(text="конвееры", callback_data="ch_conveyors"),
         InlineKeyboardButton(text="пули", callback_data="ch_bullets")],
        [InlineKeyboardButton(text="фазирование", callback_data="ch_phasing")],
        [InlineKeyboardButton(text="продолжить ➡️", callback_data="step_friends")]
    ])
    await callback.message.edit_text("какой челлендж тебе нужен??", reply_markup=kb)
    await state.set_state(Form.challenge)
    await callback.answer()

# Ловим выбор челленджа
@dp.callback_query(Form.challenge, F.data.startswith("ch_"))
async def process_challenge(callback: types.CallbackQuery, state: FSMContext):
    challenge_map = {
        "ch_ameba": "Амеба", "ch_disappear": "Исчезновение",
        "ch_vigilance": "Бдительность", "ch_confusion": "Смятение",
        "ch_glitch": "Сбой", "ch_burning": "Горение",
        "ch_conveyors": "Конвееры",
        "ch_bullets": "Пули", "ch_phasing": "Фазирование"
    }
    await state.update_data(challenge=challenge_map.get(callback.data, "Неизвестно"))
    await callback.answer("Челлендж выбран!")

# --- ШАГ 2: Кнопка Продолжить и Вопрос про друзей ---
@dp.callback_query(Form.challenge, F.data == "step_friends")
async def ask_friends(callback: types.CallbackQuery, state: FSMContext):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="да", callback_data="fr_yes"),
         InlineKeyboardButton(text="нет", callback_data="fr_no")],
        [InlineKeyboardButton(text="продолжить ➡️", callback_data="step_wins")]
    ])
    await callback.message.edit_text("есть ли я у тебя в друзьях?", reply_markup=kb)
    await state.set_state(Form.friends)
    await callback.answer()

@dp.callback_query(Form.friends, F.data.startswith("fr_"))
async def process_friends(callback: types.CallbackQuery, state: FSMContext):
    friends_val = "Да" if callback.data == "fr_yes" else "Нет"
    await state.update_data(friends=friends_val)
    await callback.answer("Ответ принят!")

# --- ШАГ 3: Вопрос про победы ---
@dp.callback_query(Form.friends, F.data == "step_wins")
async def ask_wins(callback: types.CallbackQuery, state: FSMContext):
    await callback.message.edit_text("сколько у тебя побед в сапере?\n(Напиши число)")
    await state.set_state(Form.wins)
    await callback.answer()

@dp.message(Form.wins)
async def process_wins(message: types.Message, state: FSMContext):
    await state.update_data(wins=message.text)
    
    # Кнопки времени
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Утро(6-12)", callback_data="tm_morning"),
         InlineKeyboardButton(text="День(12-18)", callback_data="tm_day")],
        [InlineKeyboardButton(text="Вечер(18-0)", callback_data="tm_evening"),
         InlineKeyboardButton(text="Ночь(0-6)", callback_data="tm_night")],
        [InlineKeyboardButton(text="Продолжить ➡️", callback_data="step_finish")]
    ])
    await message.answer("в какое время ты можешь играть?", reply_markup=kb)
    await state.set_state(Form.time)

# --- ШАГ 4: Выбор времени и завершение ---
@dp.callback_query(Form.time, F.data.startswith("tm_"))
async def process_time(callback: types.CallbackQuery, state: FSMContext):
    time_map = {"tm_morning": "Утро(6-12)", "tm_day": "День(12-18)", "tm_evening": "Вечер(18-0)", "tm_night": "Ночь(0-6)"}
    await state.update_data(time=time_map.get(callback.data, "Неизвестно"))
    await callback.answer("Время выбрано!")

@dp.callback_query(Form.time, F.data == "step_finish")
async def finish_form(callback: types.CallbackQuery, state: FSMContext):
    user_data = await state.get_data()
    
    # Генерируем ID заявки
    req_id = str(callback.from_user.id) 
    active_requests[req_id] = {
        "user_id": callback.from_user.id,
        "username": callback.from_user.username,
        "data": user_data
    }
    
    # Кнопка отмены
    kb_cancel = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Отменить заявку", callback_data="cancel_req")]
    ])
    
    await callback.message.edit_text("твоя заявка в списке!! в скором времени я возьму ее, если хочешь отменить заяку, нажимай кнопку ниже", reply_markup=kb_cancel)
    
    # Отправляем анкету тебе (админу)
    report = (
        f"🔔 Новая заявка!\n\n"
        f"👤 От: @{callback.from_user.username} (ID: {callback.from_user.id})\n"
        f"🎯 Челлендж: {user_data.get('challenge')}\n"
        f"🤝 Друзья: {user_data.get('friends')}\n"
        f"🏆 Побед: {user_data.get('wins')}\n"
        f"⏰ Время: {user_data.get('time')}"
    )
    
    kb_admin = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Принять и начать чат", callback_data=f"accept_{req_id}")]
    ])
    
    try:
        await bot.send_message(chat_id=ADMIN_ID, text=report, reply_markup=kb_admin)
    except Exception as e:
        logging.error(f"Ошибка отправки админу: {e}")
        
    await callback.answer()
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
        await callback.answer("Эта заявка уже отменена или не существует.", show_alert=True)
        return
        
    user_id = active_requests[req_id]["user_id"]
    username = active_requests[req_id]["username"]
    
    # Связываем ID админа и юзера для чата
    user_states[ADMIN_ID] = user_id
    user_states[user_id] = ADMIN_ID
    
    # Уведомляем пользователя
    try:
        await bot.send_message(chat_id=user_id, text="🎉 Ура! Ува приняла твою заявку. Теперь ты можешь писать сюда, и Ува тебе ответит.")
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
            await bot.send_message(chat_id=receiver_id, text=f"💬 Сообщение от {'Увы' if sender_id == ADMIN_ID else 'пользователя'}:\n\n{message.text}")
        except Exception:
            await message.answer("Не удалось доставить сообщение. Возможно, пользователь заблокировал бота.")
    else:
        # Если это обычный юзер, который не в чате
        if sender_id != ADMIN_ID:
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
        
