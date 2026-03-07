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
CHATS_PER_PAGE = 5

if not TOKEN:
    raise RuntimeError("BOT_TOKEN не задан")

# ХИТРАЯ НАСТРОЙКА ПУТИ К БАЗЕ:
# Мы кладем базу на уровень выше папки бота. 
# Это гарантирует, что GitHub ее не удалит при обновлении.
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# Поднимаемся на одну папку вверх
PARENT_DIR = os.path.dirname(BASE_DIR)
DB_NAME = os.path.join(PARENT_DIR, "flpepe.db")

# ================== СОСТОЯНИЯ ==================
class AdminStates(StatesGroup):
    waiting_for_post = State()
    waiting_for_link = State()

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
    cur.execute("""
    CREATE TABLE IF NOT EXISTS users(
        chat_id INTEGER, user_id INTEGER, username TEXT, name TEXT,
        balance INTEGER DEFAULT 100, energy INTEGER DEFAULT 20,
        energy_limit INTEGER DEFAULT 20, popularity INTEGER DEFAULT 0,
        label TEXT DEFAULT '', last_job INTEGER DEFAULT 0, last_income TEXT DEFAULT '',
        PRIMARY KEY (chat_id, user_id)
    )""")
    con.commit()

init_db()

# ================== УТИЛИТЫ ==================
def get_rank(popularity: int) -> str:
    if popularity >= 60: return "👑 Легенда"
    elif popularity >= 30: return "🚀 Хитмейкер"
    elif popularity >= 15: return "🌟 Саундмейкер"
    elif popularity >= 5: return "🎤 Артист"
    else: return "🎧 Новичок"

def get_user(chat_id: int, user):
    uid = user.id
    uname = user.username or str(uid)
    fname = user.first_name or "Артист"
    cur.execute("SELECT * FROM users WHERE chat_id=? AND user_id=?", (chat_id, uid))
    row = cur.fetchone()
    if row:
        cur.execute("UPDATE users SET username=?, name=? WHERE chat_id=? AND user_id=?", (uname, fname, chat_id, uid))
        con.commit()
        return dict(row)
    cur.execute("INSERT OR IGNORE INTO users(chat_id, user_id, username, name) VALUES(?,?,?,?)", (chat_id, uid, uname, fname))
    con.commit()
    cur.execute("SELECT * FROM users WHERE chat_id=? AND user_id=?", (chat_id, uid))
    return dict(cur.fetchone())

def update(chat_id, uid, field, value):
    cur.execute(f"UPDATE users SET {field}=? WHERE chat_id=? AND user_id=?", (value, chat_id, uid))
    con.commit()

def add(chat_id, uid, field, value):
    cur.execute(f"UPDATE users SET {field}={field}+? WHERE chat_id=? AND user_id=?", (value, chat_id, uid))
    con.commit()

def back_kb():
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅ Назад", callback_data="back")]])

def main_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👤 Профиль", callback_data="profile"), InlineKeyboardButton(text="🎵 Трек", callback_data="track")],
        [InlineKeyboardButton(text="⚔️ Баттл", callback_data="battle_menu"), InlineKeyboardButton(text="🏷️ Лейбл", callback_data="label")],
        [InlineKeyboardButton(text="🏆 Топ", callback_data="top"), InlineKeyboardButton(text="⚡ Энергия", callback_data="energy_info")],
        [InlineKeyboardButton(text="💰 Бонус", callback_data="bonus"), InlineKeyboardButton(text="📈 Доход", callback_data="income")],
        [InlineKeyboardButton(text="🛒 Магазин", callback_data="shop")]
    ])

def guard(call: CallbackQuery):
    if "|" in (call.data or ""):
        try:
            owner_id = int(call.data.split("|")[-1])
            return owner_id == call.from_user.id
        except: return True
    return True

# ================== КОМАНДЫ АДМИНА ==================

@dp.message(Command("givepop"), F.from_user.id.in_(ADMIN_IDS))
async def give_pop_cmd(message: Message):
    args = message.text.split()
    
    # 1. Если ответом на сообщение
    if message.reply_to_message:
        if len(args) < 2: return await message.reply("Использование: /givepop [число]")
        amount = int(args[1])
        target_id = message.reply_to_message.from_user.id
        add(message.chat.id, target_id, "popularity", amount)
        await message.answer(f"✅ Выдано ⭐ {amount} популярности!")
        
    # 2. В ЛС: /givepop [USER_ID] [CHAT_ID] [AMOUNT]
    elif len(args) == 4:
        try:
            u_id, c_id, amt = int(args[1]), int(args[2]), int(args[3])
            add(c_id, u_id, "popularity", amt)
            await message.answer(f"✅ Успешно выдано {amt} для ID {u_id} в чате {c_id}")
        except: await message.reply("Ошибка в ID или числах")

# ================== РАБОТА /JOB ==================

@dp.message(Command("job"))
async def job_command(message: Message):
    if message.chat.type != "private" and message.chat.id != TARGET_CHAT_ID: return
    u = get_user(message.chat.id, message.from_user)
    now = int(time.time())
    if now - u['last_job'] < 1800:
        rem = (1800 - (now - u['last_job'])) // 60
        return await message.reply(f"⏳ Ты уже работал! Приходи через {rem} мин.")
    
    phrases = [
        "фа Пепе, эта работа на 30 шнейне 💸",
        "детка ты выглядишь на 5 с плюсом 😍",
        "опа, у меня тоже есть птички 🐦",
        "возьми телефон детка, я знаю ты хочешь сделать хит 👀",
        "красавчик 90 🔥",
        "Я ТАКОЕ НЕ СЛУШАЮ НО МНЕ ПОНРАВИЛОСЬ",
        "Пепе тайп бит",
        "この商品が判明したのは9",
        "Легендарная х*ня 90",
        "хочу тебя..., я хочу...",
        "Даже на мой хутор, приезжает кокер 🤔",
        "ОТКРЫТАЯ ШЛЯПА, УДАРНИК СДЕЛАЛ ПИНАТЬ",
        "АААААА МАЛЕНЬКИЙ ДИНОЗАВР",
        "ДАННЫЙ ТЕКСТ БЫЛ ЗАЦЕНЗУРЕН РОСКОМНАДЗОРОМ",
        "Ш@вка это ты, а нет wawка",
        "я чё Влад",
        "хайпонул",
        "кекс, компотики 🥰",
        "кушаю котлетку, меня сильно мажет",
        "+30,000 IQ. Та я шучу да",
        "Я в конфетках я в конфеткааах",
        "Твой рэп звучит, как будто в нем вообще нет звука: **********",
        "Трек недоступен по требованию Роскомнадзора 🚫",
        "Народный свэг",
        "Заиграл бассок в 9 классе",
        "С#ська, п#ська, Киска, ж#па, — перечислятор Heronwater"
    ]
    
    gain = randint(3, 7)
    add(message.chat.id, message.from_user.id, "popularity", gain)
    update(message.chat.id, message.from_user.id, "last_job", now)
    
    new_u = get_user(message.chat.id, message.from_user)
    
    await message.answer(
        f"{choice(phrases)}\n\n"
        f"⭐ Популярность: +{gain}\n"
        f"📊 Всего популярности: {new_u['popularity']}"
    )

# ================== КНОПКИ МЕНЮ ==================

@dp.callback_query(F.data == "profile")
async def profile_btn(call: CallbackQuery):
    u = get_user(call.message.chat.id, call.from_user)
    text = (f"🎤 <b>Профиль</b>\n👤 {u['name']}\n🎖️ {get_rank(u['popularity'])}\n"
            f"🏷️ Лейбл: «{u['label'] or 'нет'}»\n\n💰 Баланс: {u['balance']} FL$\n"
            f"⚡ Энергия: {u['energy']}/{u['energy_limit']}\n⭐ Популярность: {u['popularity']}")
    await call.message.edit_text(text, reply_markup=back_kb())

@dp.callback_query(F.data == "shop")
async def shop_btn(call: CallbackQuery):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⚡ +10 Энергии — 200 FL$", callback_data=f"buy:e|{call.from_user.id}")],
        [InlineKeyboardButton(text="⬆ Лимит 50 — 600 FL$", callback_data=f"buy:l|{call.from_user.id}")],
        [InlineKeyboardButton(text="⬅ Назад", callback_data="back")]
    ])
    await call.message.edit_text("🛒 <b>Магазин</b>", reply_markup=kb)

@dp.callback_query(F.data.startswith("buy:"))
async def buy_logic(call: CallbackQuery):
    if not guard(call): return
    u = get_user(call.message.chat.id, call.from_user)
    action = call.data.split(":")[1].split("|")[0]
    
    if action == "e":
        if u['balance'] < 200: return await call.answer("Недостаточно FL$", show_alert=True)
        add(call.message.chat.id, call.from_user.id, "balance", -200)
        add(call.message.chat.id, call.from_user.id, "energy", 10)
        await call.answer("Куплено +10 энергии")
    elif action == "l":
        if u['balance'] < 600: return await call.answer("Недостаточно FL$", show_alert=True)
        add(call.message.chat.id, call.from_user.id, "balance", -600)
        update(call.message.chat.id, call.from_user.id, "energy_limit", 50)
        await call.answer("Лимит увеличен до 50")
    await profile_btn(call)

@dp.callback_query(F.data == "income")
async def income_btn(call: CallbackQuery):
    u = get_user(call.message.chat.id, call.from_user)
    if u["last_income"] == str(date.today()): return await call.answer("Уже получал!", show_alert=True)
    inc = max(200, u["popularity"] * 150)
    add(u["chat_id"], u["user_id"], "balance", inc)
    update(u["chat_id"], u["user_id"], "last_income", str(date.today()))
    await call.message.edit_text(f"💰 Доход: +{inc} FL$", reply_markup=back_kb())

@dp.callback_query(F.data == "top")
async def top_btn(call: CallbackQuery):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🏠 Чата", callback_data="top_c"), InlineKeyboardButton(text="🌍 Глобал", callback_data="top_g")],
        [InlineKeyboardButton(text="⬅ Назад", callback_data="back")]
    ])
    await call.message.edit_text("🏆 Выбери топ:", reply_markup=kb)

@dp.callback_query(F.data.startswith("top_"))
async def show_top(call: CallbackQuery):
    is_c = "c" in call.data
    cur.execute(f"SELECT name, popularity FROM users {'WHERE chat_id=?' if is_c else ''} ORDER BY popularity DESC LIMIT 10", (call.message.chat.id,) if is_c else ())
    res = cur.fetchall()
    text = f"🏆 <b>{'Топ чата' if is_c else 'Глобал'}</b>\n\n"
    for i, r in enumerate(res, 1): text += f"{i}. {r['name']} — ⭐ {r['popularity']}\n"
    await call.message.edit_text(text, reply_markup=back_kb())

@dp.message(Command("start"))
async def start_cmd(message: Message):
    get_user(message.chat.id, message.from_user)
    await message.answer("🎧 <b>FL ПЕПЕ</b> запущен!", reply_markup=main_kb())

@dp.callback_query(F.data == "back")
async def back_to_menu(call: CallbackQuery, state: FSMContext):
    await state.clear()
    await call.message.edit_text("🎧 <b>Главное меню</b>", reply_markup=main_kb())

async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
