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

DB_NAME = "flpepe.db"

# ================== СОСТОЯНИЯ ==================
class AdminStates(StatesGroup):
    waiting_for_post = State()
    waiting_for_link = State()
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

# ================== ХЕНДЛЕРЫ /JOB И GIVEPOP ==================

@dp.message(Command("job"))
async def job_command(message: Message):
    if message.chat.type != "private" and message.chat.id != TARGET_CHAT_ID: 
        return
    u = get_user(message.chat.id, message.from_user)
    now = int(time.time())
    if now - u['last_job'] < 1800:
        rem = (1800 - (now - u['last_job'])) // 60
        return await message.reply(f"⏳ Ты уже работал! Приходи через {rem} мин.")
    
    # ВСЕ ФРАЗЫ ИЗ ОРИГИНАЛЬНОГО ФАЙЛА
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
    
    random_pop = randint(3, 7)
    update(message.chat.id, message.from_user.id, "last_job", now)
    add(message.chat.id, message.from_user.id, "popularity", random_pop)
    await message.answer(f"{choice(phrases)}\n\n⭐ Популярность: +{random_pop}")

@dp.message(Command("givepop"), F.from_user.id.in_(ADMIN_IDS))
async def give_pop_cmd(message: Message):
    args = message.text.split()
    if message.reply_to_message:
        if len(args) < 2: return await message.reply("Пиши: /givepop [число]")
        amount = int(args[1])
        add(message.chat.id, message.reply_to_message.from_user.id, "popularity", amount)
        await message.answer(f"✅ Выдано ⭐ {amount} популярности!")
    elif len(args) == 3:
        try:
            target_id, amount = int(args[1]), int(args[2])
            add(message.chat.id, target_id, "popularity", amount)
            await message.answer(f"✅ Пользователю {target_id} выдано ⭐ {amount} популярности!")
        except: pass

# ================== ОБРАБОТКА КНОПОК МЕНЮ ==================

@dp.callback_query(F.data == "profile")
async def profile(call: CallbackQuery):
    u = get_user(call.message.chat.id, call.from_user)
    await call.message.edit_text(f"🎤 <b>Профиль</b>\n👤 {u['name']}\n🎖️ {get_rank(u['popularity'])}\n🏷️ Лейбл: «{u['label'] or 'нет'}»\n\n💰 Баланс: {u['balance']} FL$\n⚡ Энергия: {u['energy']}/{u['energy_limit']}\n⭐ Популярность: {u['popularity']}", reply_markup=back_kb())

@dp.callback_query(F.data == "track")
async def track_start(call: CallbackQuery):
    u = get_user(call.message.chat.id, call.from_user)
    if u["energy"] <= 0: return await call.message.edit_text("⚡ Нет энергии!", reply_markup=back_kb())
    await call.message.edit_text("🎵 <b>Этап 1: 🥁 Бит</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🥁 Сделать бит", callback_data=f"tr:arr|{u['user_id']}")],[InlineKeyboardButton(text="⬅ Назад", callback_data="back")]]))

@dp.callback_query(F.data.startswith("tr:"))
async def track_steps(call: CallbackQuery):
    if not guard(call): return
    step = call.data.split(":")[1].split("|")[0]
    flow = {"arr": ("🎼 Аранж", "voc"), "voc": ("🎤 Запись", "mix"), "mix": ("🎚️ Сведение", "cov"), "cov": ("🎨 Обложка", "rel")}
    if step in flow:
        name, nxt = flow[step]
        await call.message.edit_text(f"🎵 <b>Этап: {name}</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Далее ➡️", callback_data=f"tr:{nxt}|{call.from_user.id}")]]))
    elif step == "rel":
        u = get_user(call.message.chat.id, call.from_user)
        r = choice([30, 60, 90]); pop = r // 30; inc = r * 15
        add(u['chat_id'], u['user_id'], "popularity", pop); add(u['chat_id'], u['user_id'], "energy", -1); add(u['chat_id'], u['user_id'], "balance", inc)
        await call.message.edit_text(f"🎵 <b>Трек выпущен!</b>\n\n🎯 RZT: {r}\n⭐ Популярность +{pop}\n💰 +{inc} FL$", reply_markup=back_kb())

@dp.callback_query(F.data == "battle_menu")
async def btl_menu(call: CallbackQuery):
    await call.message.edit_text("⚔️ <b>Баттл-arena</b>\nНапиши /battle в ответ на сообщение.", reply_markup=back_kb())

@dp.callback_query(F.data == "top")
async def top_menu(call: CallbackQuery):
    await call.message.edit_text("🏆 <b>Выберите топ:</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🏠 Чата", callback_data="top_c"), InlineKeyboardButton(text="🌍 Глобал", callback_data="top_g")],[InlineKeyboardButton(text="⬅ Назад", callback_data="back")]]))

@dp.callback_query(F.data.startswith("top_"))
async def show_top(call: CallbackQuery):
    is_c = "c" in call.data
    cur.execute(f"SELECT name, popularity, label FROM users {'WHERE chat_id=?' if is_c else ''} ORDER BY popularity DESC LIMIT 10", (call.message.chat.id,) if is_c else ())
    text = f"🏆 <b>{'Топ чата' if is_c else 'Глобальный топ'}</b>\n\n"
    for i, r in enumerate(cur.fetchall(), 1):
        lbl = f" «{r['label']}»" if r['label'] else ""
        text += f"{i}. {r['name']}{lbl} — ⭐ {r['popularity']}\n"
    await call.message.edit_text(text, reply_markup=back_kb())

@dp.callback_query(F.data == "label")
async def label_menu(call: CallbackQuery):
    u = get_user(call.message.chat.id, call.from_user)
    await call.message.edit_text(f"🏷️ <b>Твой лейбл:</b> «{u['label'] or 'отсутствует'}»", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="✍️ Изменить", callback_data=f"ed_l|{u['user_id']}")],[InlineKeyboardButton(text="⬅ Назад", callback_data="back")]]))

@dp.callback_query(F.data.startswith("ed_l"))
async def ed_l(call: CallbackQuery, state: FSMContext):
    if not guard(call): return
    await state.set_state(UserStates.waiting_for_label_name)
    await call.message.edit_text("✍️ Введите название лейбла (до 30 символов):", reply_markup=back_kb())

@dp.message(UserStates.waiting_for_label_name)
async def proc_lbl(message: Message, state: FSMContext):
    update(message.chat.id, message.from_user.id, "label", message.text[:30])
    await state.clear()
    await message.answer(f"✅ Новый лейбл: <b>«{message.text[:30]}»</b>", reply_markup=main_kb())

@dp.callback_query(F.data == "shop")
async def shop_menu(call: CallbackQuery):
    u_id = call.from_user.id
    kb = [[InlineKeyboardButton(text="⚡ +10 Энергии — 200 FL$", callback_data=f"buy:e|{u_id}")],[InlineKeyboardButton(text="⬆ Лимит 50 — 600 FL$", callback_data=f"buy:l|{u_id}")],[InlineKeyboardButton(text="⬅ Назад", callback_data="back")]]
    await call.message.edit_text("🛒 <b>Магазин</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data.startswith("buy:"))
async def buy_cmd(call: CallbackQuery):
    if not guard(call): return
    u = get_user(call.message.chat.id, call.from_user)
    t = call.data.split(":")[1].split("|")[0]
    price = 200 if t == 'e' else 600
    if u['balance'] < price: return await call.answer("Недостаточно FL$!", show_alert=True)
    add(u['chat_id'], u['user_id'], "balance", -price)
    if t == 'e': update(u['chat_id'], u['user_id'], "energy", min(u['energy'] + 10, u['energy_limit']))
    else: update(u['chat_id'], u['user_id'], "energy_limit", 50)
    await call.answer("✅ Успешно куплено!"); await shop_menu(call)

@dp.callback_query(F.data == "energy_info")
async def e_info(call: CallbackQuery):
    u = get_user(call.message.chat.id, call.from_user)
    await call.message.edit_text(f"⚡ <b>Энергия:</b> {u['energy']}/{u['energy_limit']}", reply_markup=back_kb())

@dp.callback_query(F.data == "income")
async def get_income(call: CallbackQuery):
    u = get_user(call.message.chat.id, call.from_user)
    if u["last_income"] == str(date.today()): return await call.answer("Доход уже получен!", show_alert=True)
    inc = max(200, u["popularity"] * 150)
    add(u["chat_id"], u["user_id"], "balance", inc); update(u["chat_id"], u["user_id"], "last_income", str(date.today()))
    await call.message.edit_text(f"💰 Ваш доход: +{inc} FL$", reply_markup=back_kb())

@dp.callback_query(F.data == "bonus")
async def bonus_cmd(call: CallbackQuery):
    add(call.message.chat.id, call.from_user.id, "balance", 150)
    await call.answer("💰 Бонус +150 FL$")

# ================== АДМИН ПАНЕЛЬ (РАССЫЛКА) ==================

@dp.message(Command("admin"), F.from_user.id.in_(ADMIN_IDS))
async def admin_cmd(message: Message):
    await admin_menu(message) # Использует существующую функцию вызова меню

# ================== ОБЩИЕ КОМАНДЫ ==================

@dp.message(Command("start"))
async def start(message: Message):
    get_user(message.chat.id, message.from_user)
    await message.answer("🎧 <b>FL ПЕПЕ</b> — твой путь к хитам!", reply_markup=main_kb())

@dp.callback_query(F.data == "back")
async def back_to_menu(call: CallbackQuery, state: FSMContext):
    await state.clear()
    await call.message.edit_text("🎧 <b>Главное меню</b>", reply_markup=main_kb())

@dp.message(Command("battle"))
async def battle_cmd(message: Message):
    if not message.reply_to_message: return await message.answer("❌ Ответь на сообщение противника!")
    p1, p2 = message.from_user, message.reply_to_message.from_user
    u1 = get_user(message.chat.id, p1)
    if u1['energy'] < 2: return await message.answer("⚡ Нужно 2 энергии!")
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="✅ Принять", callback_data=f"bt_a|{p1.id}|{p2.id}"), InlineKeyboardButton(text="❌ Отказ", callback_data="back")]])
    await message.answer(f"🎤 {p1.first_name} вызывает {p2.first_name}!", reply_markup=kb)

@dp.callback_query(F.data.startswith("bt_a"))
async def bt_acc(call: CallbackQuery):
    data = call.data.split("|")
    id1, id2 = int(data[1]), int(data[2])
    if call.from_user.id != id2: return await call.answer("Не твой вызов!")
    u1_info = await bot.get_chat_member(call.message.chat.id, id1)
    n1, n2 = u1_info.user.first_name, call.from_user.first_name
    add(call.message.chat.id, id1, "energy", -2)
    m = await call.message.edit_text(f"🔥 <b>БАТТЛ: {n1} VS {n2}</b>")
    await asyncio.sleep(2)
    s1, s2 = randint(1, 30), randint(1, 30)
    if s1 != s2: add(call.message.chat.id, id1 if s1 > s2 else id2, \"popularity\", 2)
    await m.edit_text(f"🔥 Итог: {n1} ({s1}) - {n2} ({s2})\n🏆 Победа: {n1 if s1 > s2 else n2}", reply_markup=back_kb())

async def main(): await dp.start_polling(bot)
if __name__ == "__main__": asyncio.run(main())
