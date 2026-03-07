import os
import asyncio
import sqlite3
import time
from datetime import date
from random import choice, randint
from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command, StateFilter
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State

# ================== НАСТРОЙКИ ==================
TOKEN = os.getenv("BOT_TOKEN")
ADMIN_IDS = [985545005, 7107724247]
TARGET_CHAT_ID = -1001579169101
CHATS_PER_PAGE = 7  # Как ты и просил

if not TOKEN:
    raise RuntimeError("BOT_TOKEN не задан")

# База на уровень выше для защиты от удаления при деплое
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_NAME = os.path.join(os.path.dirname(BASE_DIR), "flpepe.db")

# ================== СОСТОЯНИЯ ==================
class AdminStates(StatesGroup):
    waiting_for_post = State()
    waiting_for_link = State()
    # Для личной рассылки
    waiting_for_target_chat = State()
    waiting_for_single_post = State()
    waiting_for_single_link = State()

class UserStates(StatesGroup):
    waiting_for_label_name = State()

# ================== БОТ ==================
bot = Bot(token=TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()

# ================== БАЗА ДАННЫХ ==================
con = sqlite3.connect(DB_NAME, check_same_thread=False)
con.row_factory = sqlite3.Row
cur = con.cursor()

def init_db():
    # Добавляем колонку chat_name если её нет
    cur.execute("""
    CREATE TABLE IF NOT EXISTS users(
        chat_id INTEGER, user_id INTEGER, username TEXT, name TEXT,
        chat_name TEXT DEFAULT 'Группа',
        balance INTEGER DEFAULT 100, energy INTEGER DEFAULT 20,
        energy_limit INTEGER DEFAULT 20, popularity INTEGER DEFAULT 0,
        label TEXT DEFAULT '', last_job INTEGER DEFAULT 0, last_income TEXT DEFAULT '',
        PRIMARY KEY (chat_id, user_id)
    )""")
    con.commit()

init_db()

# ================== УТИЛИТЫ ==================
def get_user(chat_id: int, user, chat_title="Группа"):
    uid = user.id
    uname = user.username or str(uid)
    fname = user.first_name or "Артист"
    cur.execute("SELECT * FROM users WHERE chat_id=? AND user_id=?", (chat_id, uid))
    row = cur.fetchone()
    if row:
        cur.execute("UPDATE users SET username=?, name=?, chat_name=? WHERE chat_id=? AND user_id=?", 
                   (uname, fname, chat_title, chat_id, uid))
        con.commit()
        return dict(row)
    cur.execute("INSERT INTO users(chat_id, user_id, username, name, chat_name) VALUES(?,?,?,?,?)", 
               (chat_id, uid, uname, fname, chat_title))
    con.commit()
    return get_user(chat_id, user, chat_title)

def add(chat_id, uid, field, value):
    cur.execute(f"UPDATE users SET {field}={field}+? WHERE chat_id=? AND user_id=?", (value, chat_id, uid))
    con.commit()

def update(chat_id, uid, field, value):
    cur.execute(f"UPDATE users SET {field}=? WHERE chat_id=? AND user_id=?", (value, chat_id, uid))
    con.commit()

def back_kb():
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data="admin_cancel")]])

def main_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👤 Профиль", callback_data="profile"), InlineKeyboardButton(text="🎵 Трек", callback_data="track")],
        [InlineKeyboardButton(text="⚔️ Баттл", callback_data="battle_menu"), InlineKeyboardButton(text="🏷️ Лейбл", callback_data="label")],
        [InlineKeyboardButton(text="🏆 Топ", callback_data="top"), InlineKeyboardButton(text="⚡ Энергия", callback_data="energy_info")],
        [InlineKeyboardButton(text="💰 Бонус", callback_data="bonus"), InlineKeyboardButton(text="📈 Доход", callback_data="income")],
        [InlineKeyboardButton(text="🛒 Магазин", callback_data="shop")]
    ])

# ================== АДМИНКА И РАССЫЛКА ==================

@dp.message(Command("admin"), F.from_user.id.in_(ADMIN_IDS))
async def admin_panel(message: Message):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📢 Рассылка (Всем)", callback_data="admin_broadcast_all")],
        [InlineKeyboardButton(text="👤 Рассылка (Выбрать чат)", callback_data="admin_select_chat:0")]
    ])
    await message.answer("🛠 <b>Панель администратора</b>", reply_markup=kb)

@dp.callback_query(F.data == "admin_cancel")
async def admin_cancel(call: CallbackQuery, state: FSMContext):
    await state.clear()
    await call.message.edit_text("❌ Действие отменено.", reply_markup=None)

# 1. Рассылка ВСЕМ
@dp.callback_query(F.data == "admin_broadcast_all")
async def br_all_step1(call: CallbackQuery, state: FSMContext):
    await state.set_state(AdminStates.waiting_for_post)
    await call.message.edit_text("Отправьте пост для рассылки всем пользователям:", reply_markup=back_kb())

@dp.message(AdminStates.waiting_for_post)
async def br_all_step2(message: Message, state: FSMContext):
    await state.update_data(post=message)
    await state.set_state(AdminStates.waiting_for_link)
    await message.answer("Введите ссылку для кнопки (или напишите 'нет'):", reply_markup=back_kb())

@dp.message(AdminStates.waiting_for_link)
async def br_all_final(message: Message, state: FSMContext):
    data = await state.get_data()
    post = data['post']
    link = message.text
    await state.clear()

    cur.execute("SELECT DISTINCT user_id FROM users")
    users = cur.fetchall()
    
    kb = None
    if link.lower() != 'нет':
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Перейти", url=link)]])

    ok, err = 0, 0
    for row in users:
        try:
            await post.send_copy(chat_id=row['user_id'], reply_markup=kb)
            ok += 1
            await asyncio.sleep(0.05)
        except: err += 1
    await message.answer(f"📢 Рассылка завершена!\n✅ Успешно: {ok}\n❌ Ошибок: {err}")

# 2. Личная рассылка с выбором чата (Пагинация)
@dp.callback_query(F.data.startswith("admin_select_chat:"))
async def select_chat_page(call: CallbackQuery):
    page = int(call.data.split(":")[1])
    cur.execute("SELECT DISTINCT chat_id, chat_name FROM users")
    all_chats = cur.fetchall()
    
    start = page * CHATS_PER_PAGE
    end = start + CHATS_PER_PAGE
    chats_slice = all_chats[start:end]

    btns = []
    for c in chats_slice:
        name = c['chat_name'][:20] or f"ID: {c['chat_id']}"
        btns.append([InlineKeyboardButton(text=f"📁 {name}", callback_data=f"target:{c['chat_id']}")])

    # Кнопки навигации
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="⬅️", callback_data=f"admin_select_chat:{page-1}"))
    if end < len(all_chats):
        nav.append(InlineKeyboardButton(text="➡️", callback_data=f"admin_select_chat:{page+1}"))
    if nav: btns.append(nav)
    
    btns.append([InlineKeyboardButton(text="❌ Отмена", callback_data="admin_cancel")])
    
    await call.message.edit_text(f"Выберите чат для рассылки (Стр. {page+1}):", 
                               reply_markup=InlineKeyboardMarkup(inline_keyboard=btns))

@dp.callback_query(F.data.startswith("target:"))
async def target_chosen(call: CallbackQuery, state: FSMContext):
    chat_id = int(call.data.split(":")[1])
    await state.update_data(target_chat=chat_id)
    await state.set_state(AdminStates.waiting_for_single_post)
    await call.message.edit_text(f"Отправьте пост для чата <code>{chat_id}</code>:", reply_markup=back_kb())

@dp.message(AdminStates.waiting_for_single_post)
async def single_step2(message: Message, state: FSMContext):
    await state.update_data(post=message)
    await state.set_state(AdminStates.waiting_for_single_link)
    await message.answer("Введите ссылку для кнопки (или 'нет'):", reply_markup=back_kb())

@dp.message(AdminStates.waiting_for_single_link)
async def single_final(message: Message, state: FSMContext):
    data = await state.get_data()
    chat_id = data['target_chat']
    post = data['post']
    link = message.text
    await state.clear()

    cur.execute("SELECT user_id FROM users WHERE chat_id=?", (chat_id,))
    users = cur.fetchall()
    
    kb = None
    if link.lower() != 'нет':
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔗 Подробнее", url=link)]])

    ok = 0
    for row in users:
        try:
            await post.send_copy(chat_id=row['user_id'], reply_markup=kb)
            ok += 1
        except: pass
    await message.answer(f"✅ В чат {chat_id} отправлено {ok} сообщений.")

# ================== КОМАНДЫ ==================

@dp.message(Command("givepop"), F.from_user.id.in_(ADMIN_IDS))
async def give_pop(message: Message):
    args = message.text.split()
    if message.reply_to_message:
        amount = int(args[1]) if len(args) > 1 else 0
        add(message.chat.id, message.reply_to_message.from_user.id, "popularity", amount)
        await message.answer(f"⭐ Выдано {amount} популярности!")
    elif len(args) == 4:
        # /givepop [USER_ID] [CHAT_ID] [AMOUNT]
        try:
            u_id, c_id, amt = int(args[1]), int(args[2]), int(args[3])
            add(c_id, u_id, "popularity", amt)
            await message.answer(f"⭐ Выдано {amt} для ID {u_id} в чате {c_id}")
        except: pass

@dp.message(Command("job"))
async def job_cmd(message: Message):
    if message.chat.type != "private" and message.chat.id != TARGET_CHAT_ID: return
    
    chat_title = message.chat.title or "Личка"
    u = get_user(message.chat.id, message.from_user, chat_title)
    
    now = int(time.time())
    if now - u['last_job'] < 1800:
        rem = (1800 - (now - u['last_job'])) // 60
        return await message.reply(f"⏳ Ты уже работал! Приходи через {rem} мин.")
    
    phrases = [
        "фа Пепе, эта работа на 30 шнейне 💸", "детка ты выглядишь на 5 с плюсом 😍",
        "опа, у меня тоже есть птички 🐦", "возьми телефон детка, я знаю ты хочешь сделать хит 👀",
        "красавчик 90 🔥", "Я ТАКОЕ НЕ СЛУШАЮ НО МНЕ ПОНРАВИЛОСЬ", "Пепе тайп бит",
        "この商品が判明したのは9", "Легендарная х*ня 90", "хочу тебя..., я хочу...",
        "Даже на мой хутор, приезжает кокер 🤔", "ОТКРЫТАЯ ШЛЯПА, УДАРНИК СДЕЛАЛ ПИНАТЬ",
        "АААААА МАЛЕНЬКИЙ ДИНОЗАВР", "ДАННЫЙ ТЕКСТ БЫЛ ЗАЦЕНЗУРЕН РОСКОМНАДЗОРОМ",
        "Ш@вка это ты, а нет wawка", "я чё Влад", "хайпонул", "кекс, компотики 🥰",
        "кушаю котлетку, меня сильно мажет", "+30,000 IQ. Та я шучу да",
        "Я в конфетках я в конфеткааах", "Твой рэп звучит, как будто в нем вообще нет звука: **********",
        "Трек недоступен по требованию Роскомнадзора 🚫", "Народный свэг",
        "Заиграл бассок в 9 классе", "С#ська, п#ська, Киска, ж#па, — перечислятор Heronwater"
    ]
    
    gain = randint(3, 7)
    add(message.chat.id, message.from_user.id, "popularity", gain)
    update(message.chat.id, message.from_user.id, "last_job", now)
    
    new_u = get_user(message.chat.id, message.from_user, chat_title)
    await message.answer(f"{choice(phrases)}\n\n⭐ Популярность: +{gain}\n📊 Всего популярности: {new_u['popularity']}")

# ================== ОСТАЛЬНАЯ ЛОГИКА (ПРОФИЛЬ, ТРЕК И Т.Д.) ==================

@dp.message(Command("start"))
async def start_cmd(message: Message):
    get_user(message.chat.id, message.from_user, message.chat.title or "Личка")
    await message.answer("🎧 <b>FL ПЕПЕ БОТ</b>\nСтань легендой музыки!", reply_markup=main_kb())

@dp.callback_query(F.data == "profile")
async def profile_btn(call: CallbackQuery):
    u = get_user(call.message.chat.id, call.from_user)
    def get_rank(p):
        if p >= 60: return "👑 Легенда"
        if p >= 30: return "🚀 Хитмейкер"
        if p >= 15: return "🌟 Саундмейкер"
        return "🎤 Артист"

    text = (f"👤 <b>{u['name']}</b>\n🎖️ Ранг: {get_rank(u['popularity'])}\n"
            f"🏷️ Лейбл: «{u['label'] or 'нет'}»\n\n💰 Баланс: {u['balance']} FL$\n"
            f"⚡ Энергия: {u['energy']}/{u['energy_limit']}\n⭐ Популярность: {u['popularity']}")
    await call.message.edit_text(text, reply_markup=back_kb())

@dp.callback_query(F.data == "back")
async def back_to_menu(call: CallbackQuery, state: FSMContext):
    await state.clear()
    await call.message.edit_text("🎧 <b>Главное меню</b>", reply_markup=main_kb())

@dp.callback_query(F.data == "track")
async def track_start(call: CallbackQuery):
    u = get_user(call.message.chat.id, call.from_user)
    if u['energy'] <= 0: return await call.answer("⚡ Нет энергии!", show_alert=True)
    await call.message.edit_text("🎵 <b>Этап 1: Бит</b>", 
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🥁 Сделать бит", callback_data=f"tr:arr|{u['user_id']}")],
            [InlineKeyboardButton(text="⬅ Назад", callback_data="back")]
        ]))

@dp.callback_query(F.data.startswith("tr:"))
async def track_steps(call: CallbackQuery):
    data = call.data.split(":")[1].split("|")
    step, owner_id = data[0], int(data[1])
    if call.from_user.id != owner_id: return await call.answer("Это не твой трек!", show_alert=True)

    steps = {"arr": ("🎤 Запись", "voc"), "voc": ("🎚️ Сведение", "mix"), 
             "mix": ("🎨 Обложка", "cov"), "cov": ("🚀 Релиз", "rel")}
    
    if step in steps:
        name, nxt = steps[step]
        await call.message.edit_text(f"🎵 Процесс: <b>{name}...</b>", 
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="Далее ➡️", callback_data=f"tr:{nxt}|{owner_id}")]
            ]))
    else:
        r = choice([30, 60, 90]); pop = r // 30; inc = r * 15
        add(call.message.chat.id, owner_id, "popularity", pop)
        add(call.message.chat.id, owner_id, "energy", -1)
        add(call.message.chat.id, owner_id, "balance", inc)
        await call.message.edit_text(f"🎉 <b>Трек выпущен!</b>\n\n🎯 Оценка: {r}\n⭐ Популярность: +{pop}\n💰 Доход: +{inc} FL$", reply_markup=back_kb())

# (Тут можно добавить остальные обработчики Магазина, Топа и т.д. из оригинала)

async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
