import os
import sys
import shutil
import glob
import asyncio
import sqlite3
import time
from datetime import date
from random import choice, randint
from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo, MenuButtonWebApp
from aiogram.filters import Command, StateFilter
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State

# ================== НАСТРОЙКИ ==================
TOKEN = os.getenv("BOT_TOKEN")
# Список ID администраторов
ADMIN_IDS = [985545005, 7107724247, 6811659941]  
TARGET_CHAT_ID = -1001579169101  
CHATS_PER_PAGE = 5 

if not TOKEN:
    raise RuntimeError("BOT_TOKEN не задан")

# на Bothost постоянная папка — /app/data: всё вне неё может пропасть при деплое
DATA_DIR = os.getenv("DATA_DIR") or ("/app/data" if os.path.isdir("/app/data") else ".")
os.makedirs(DATA_DIR, exist_ok=True)
DB_NAME = os.path.join(DATA_DIR, "flpepe.db")
def user_count(path):
    try:
        with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as c:
            return c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    except sqlite3.Error:
        return 0

if not user_count(DB_NAME):  # старая база может называться иначе
    found = [f for d in {DATA_DIR, ".", "data"} for e in ("*.db", "*.sqlite*") for f in glob.glob(os.path.join(d, e))]
    best = max(found, key=user_count, default=None)
    if best and user_count(best):
        shutil.copy(best, DB_NAME)
DOMAIN = os.getenv("DOMAIN", "").split("://")[-1].strip("/")
WEBAPP_URL = os.getenv("WEBAPP_URL") or (f"https://{DOMAIN}" if DOMAIN else "https://flpepe.bothost.tech")

import webapp.server as webapp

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
    have = {r[1] for r in cur.execute("PRAGMA table_info(users)")}
    new = {"click_lvl": "INTEGER DEFAULT 1", "gear_lvl": "INTEGER DEFAULT 0", "last_bonus": "INTEGER DEFAULT 0",
           "last_tap": "REAL DEFAULT 0", "energy_ts": "INTEGER DEFAULT 0",
           "taps": "INTEGER DEFAULT 0", "pop_day": "TEXT DEFAULT ''", "pop_today": "INTEGER DEFAULT 0", "dup_pop": "INTEGER DEFAULT 0", "last_dick": "TEXT DEFAULT ''"}
    if set(new) - have:
        if not os.path.exists(DB_NAME + ".bak"):
            bak = sqlite3.connect(DB_NAME + ".bak"); con.backup(bak); bak.close()
        for col in set(new) - have:
            cur.execute(f"ALTER TABLE users ADD COLUMN {col} {new[col]}")
    cur.execute("CREATE TABLE IF NOT EXISTS tracks(chat_id INTEGER, user_id INTEGER, title TEXT, rzt INTEGER, ts INTEGER)")
    con.commit()

def columns(table):
    return [r[1] for r in cur.execute(f"PRAGMA table_info({table})")]

if columns("users") and "chat_id" not in columns("users"):
    bak = sqlite3.connect(DB_NAME + ".old.bak"); con.backup(bak); bak.close()
    cur.execute("ALTER TABLE users RENAME TO users_old")
    con.commit()
init_db()
if columns("users_old") and not cur.execute("SELECT 1 FROM users LIMIT 1").fetchone():
    old = columns("users_old")
    for col in set(old) - set(columns("users")):
        cur.execute(f'ALTER TABLE users ADD COLUMN "{col}"')
    names = ",".join(f'"{c}"' for c in old)
    cur.execute(f"INSERT OR IGNORE INTO users(chat_id,{names}) SELECT ?,{names} FROM users_old", (TARGET_CHAT_ID,))
    cur.execute("UPDATE users SET name=COALESCE(name, username, 'Артист')")
    con.commit()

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
        u, now = dict(row), int(time.time())
        full = u['energy'] >= u['energy_limit'] or not u['energy_ts']
        gain = 0 if full else (now - u['energy_ts']) // 300
        ts = now if full else u['energy_ts'] + gain * 300
        u['energy'] = u['energy'] if full else min(u['energy'] + gain, u['energy_limit'])
        u['energy_ts'] = ts
        cur.execute("UPDATE users SET energy=?, energy_ts=? WHERE chat_id=? AND user_id=?", (u['energy'], ts, chat_id, uid))
        con.commit()
        return u
    
    cur.execute("INSERT OR IGNORE INTO users(chat_id, user_id, username, name) VALUES(?,?,?,?)", 
                (chat_id, uid, uname, fname))
    con.commit()
    cur.execute("SELECT * FROM users WHERE chat_id=? AND user_id=?", (chat_id, uid))
    return dict(cur.fetchone())

def update(chat_id, uid, field, value):
    cur.execute(f"UPDATE users SET {field}=? WHERE chat_id=? AND user_id=?", (value, chat_id, uid))
    con.commit()

def add(chat_id, uid, field, value):
    cur.execute(f"UPDATE users SET {field}={field}+? WHERE chat_id=? AND user_id=?", (value, chat_id, uid))
    con.commit()

# ================== КЛАВИАТУРЫ ==================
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

PHRASES = [
    "фа Пепе, эта работа на 30 шнейне 💸",
    "детка ты выглядишь на 5 с плюсом 😍",
    "опа, у меня тоже есть птички 🐦",
    "возьми телефон детка, я знаю ты хочешь сделать хит 👀",
    "красавчик 90 🔥",
    "Я ТАКОЕ НЕ СЛУШАЮ НО МНЕ ПОНРАВИЛОСЬ",
    "Пепе тайп бит",
    "хочу тебя..., я хочу...",
    "Даже на мой хутор, приезжает кокер 🤔",
    "ОТКРЫТАЯ ШЛЯПА, УДАРНИК СДЕЛАЛ ПИНАТЬ",
    "АААААА МАЛЕНЬКИЙ ДИНОЗАВР",
    "ДАННЫЙ ТЕКСТ БЫЛ ЗАЦЕНЗУРЕН РОСКОМНАДЗОРОМ",
    "Ш@вка это ты, а нет wawка",
    "хайпонул",
    "кекс, компотики 🥰",
    "кушаю котлетку, меня сильно мажет",
    "+30,000 IQ. Та я шучу да",
    "Я в конфетках я в конфеткааах",
    "Трек недоступен по требованию Роскомнадзора 🚫",
    "Народный свэг",
    "Заиграл бассок в 9 классе",
    "С#ська, п#ська, Киска, ж#па, — перечислятор Heronwater"
]

def do_job(u) -> str:
    now = int(time.time())
    if now - u['last_job'] < 1800:
        return f"⏳ Ты уже работал! Приходи через {(1800 - (now - u['last_job'])) // 60} мин."
    pop = randint(3, 7)
    cur.execute("UPDATE users SET last_job=?, popularity=popularity+? WHERE chat_id=? AND user_id=?",
                (now, pop, u['chat_id'], u['user_id']))
    con.commit()
    return f"{choice(PHRASES)}\n\n⭐ Популярность: +{pop}\n📈 Всего популярности: {u['popularity'] + pop}"

def clean(text) -> str:
    return "".join(c for c in (text or "") if c not in "<>&").strip()[:30]

def do_bonus(u) -> str:
    left = 3600 - (int(time.time()) - u['last_bonus'])
    if left > 0: return f"⏳ Бонус через {left // 60 + 1} мин."
    add(u['chat_id'], u['user_id'], "balance", 150)
    update(u['chat_id'], u['user_id'], "last_bonus", int(time.time()))
    return "💰 Бонус +150 FL$"

# общая популярность = все чаты; dup_pop убирает копии очков из миниаппа
GLOBAL_TOP = ("SELECT name, MAX(label) AS label, SUM(popularity-dup_pop) AS popularity FROM users "
              "GROUP BY user_id ORDER BY popularity DESC LIMIT 10")

def home_chat(uid, chat_id=0):
    if chat_id < 0: return chat_id
    row = cur.execute("SELECT chat_id FROM users WHERE user_id=? AND chat_id<0 ORDER BY popularity DESC LIMIT 1", (uid,)).fetchone()
    return row[0] if row else TARGET_CHAT_ID

async def app_kb(chat, ctx=None):
    if not WEBAPP_URL: return None
    if chat.type == "private":
        url = f"{WEBAPP_URL}?chat={ctx}" if ctx else WEBAPP_URL
        btn = InlineKeyboardButton(text="🎛 Открыть FL ПЕПЕ", web_app=WebAppInfo(url=url))
    else:  # в группах web_app-кнопки запрещены, только ссылка
        me = await bot.me()
        q = f"startapp={chat.id}" if getattr(me, "has_main_web_app", False) else f"start=app_{chat.id}"
        btn = InlineKeyboardButton(text="🎛 Открыть FL ПЕПЕ", url=f"https://t.me/{me.username}?{q}")
    return InlineKeyboardMarkup(inline_keyboard=[[btn]])

def do_dick(user, chat_id, everywhere=True) -> str:
    get_user(chat_id, user)
    uid, today = user.id, str(date.today())
    mention = f"<b>{clean(user.first_name)}</b>"
    def stats():
        rows = cur.execute("SELECT user_id, SUM(popularity-dup_pop) AS p FROM users GROUP BY user_id ORDER BY p DESC").fetchall()
        return next((i + 1, r['p']) for i, r in enumerate(rows) if r['user_id'] == uid)
    if cur.execute("SELECT MAX(last_dick) FROM users WHERE user_id=?", (uid,)).fetchone()[0] == today:
        rank, total = stats()
        return f"{mention}, ты уже продвигал свой трек сегодня.\n📈 Твоя популярность: <b>{total}</b>.\n🏆 Место в топе: <b>{rank}</b>."
    growth = randint(20, 42)
    cur.execute("UPDATE users SET popularity=popularity+?, dup_pop=dup_pop+CASE WHEN chat_id=? THEN 0 ELSE ? END, last_dick=? "
                "WHERE user_id=?" + ("" if everywhere else " AND chat_id=?"),
                (growth, chat_id, growth, today, uid) + (() if everywhere else (chat_id,)))
    con.commit()
    rank, total = stats()
    return f"{mention}, прослушивания выросли на <b>{growth}</b>!\n🔥 Общая популярность: <b>{total}</b>.\n🏆 Место: <b>{rank}</b>."

@dp.message(Command("dick", ignore_case=True, ignore_mention=True))
async def dick_command(message: Message):
    chat = message.chat
    await message.reply(do_dick(message.from_user, chat.id), reply_markup=await app_kb(chat))

# ================== КОМАНДА /JOB ==================
@dp.message(Command("job"))
async def job_command(message: Message):
    if message.chat.type != "private" and message.chat.id != TARGET_CHAT_ID: 
        return
        
    # Использование from_user.id гарантирует начисление человеку, а не группе
    u_id = message.from_user.id
    u = get_user(TARGET_CHAT_ID, message.from_user)
    await message.answer(do_job(u), reply_markup=await app_kb(message.chat))

# ================== АДМИН-КОМАНДЫ (SETNAME, GIVEPOP) ==================

@dp.message(Command("setname"), F.from_user.id.in_(ADMIN_IDS))
async def cmd_setname(message: Message):
    args = message.text.split(maxsplit=2)
    if len(args) < 3:
        return await message.reply("❓ Использование: <code>/setname ID Имя</code>")
    try:
        t_id, new_name = int(args[1]), args[2]
        cur.execute("UPDATE users SET name=? WHERE user_id=?", (new_name, t_id))
        con.commit()
        await message.answer(f"✅ Для ID <code>{t_id}</code> установлено имя: <b>{new_name}</b>")
    except ValueError:
        await message.reply("❌ Некорректный ID")

async def admin_modify_pop(message: Message, is_add: bool):
    if message.from_user.id not in ADMIN_IDS: return
    args = message.text.split()
    if len(args) < 2:
        return await message.reply("❓ Использование: <code>/givepop [число] [ID]</code>")

    try:
        amount = int(args[1])
        if not is_add: amount = -amount
    except ValueError:
        return await message.reply("❌ Сумма должна быть числом.")

    target_user_id = None
    if message.reply_to_message:
        if message.reply_to_message.sender_chat:
            target_user_id = int(args[2]) if len(args) >= 3 else message.from_user.id
        else:
            target_user_id = message.reply_to_message.from_user.id
    elif len(args) >= 3:
        target_user_id = int(args[2])

    if not target_user_id:
        return await message.reply("❌ Не удалось определить ID.")

    cur.execute("SELECT name FROM users WHERE chat_id=? AND user_id=?", (TARGET_CHAT_ID, target_user_id))
    row = cur.fetchone()
    if not row:
        name_placeholder = f"User_{target_user_id}"
        cur.execute("INSERT INTO users(chat_id, user_id, username, name, popularity) VALUES(?,?,?,?,?)", 
                    (TARGET_CHAT_ID, target_user_id, str(target_user_id), name_placeholder, amount))
        display_name = name_placeholder
    else:
        add(TARGET_CHAT_ID, target_user_id, "popularity", amount)
        display_name = row['name']
    con.commit()
    res_action = "выдано" if is_add else "удалено"
    await message.answer(f"✅ Пользователю <b>{display_name}</b> {res_action} {abs(amount)}⭐.")

@dp.message(Command("givepop"))
async def cmd_givepop(message: Message): await admin_modify_pop(message, True)

@dp.message(Command("deletepop"))
async def cmd_deletepop(message: Message): await admin_modify_pop(message, False)

# ================== РАССЫЛКА И СПИСКИ ==================
@dp.message(Command("admin"), F.from_user.id.in_(ADMIN_IDS))
async def admin_menu(message: Message):
    await message.answer("🛠 <b>Админ-панель</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📢 Общая рассылка", callback_data="adm_br_all")],
        [InlineKeyboardButton(text="📊 Список чатов", callback_data="adm_list:0")]
    ]))

@dp.callback_query(F.data == "cancel_broadcast")
async def cancel_br(call: CallbackQuery, state: FSMContext):
    await state.clear()
    await call.message.edit_text("❌ Рассылка отменена.", reply_markup=back_kb())

@dp.callback_query(F.data.startswith("adm_list:"), F.from_user.id.in_(ADMIN_IDS))
async def adm_list_paged(call: CallbackQuery):
    page = int(call.data.split(":")[1])
    cur.execute("SELECT DISTINCT chat_id FROM users")
    all_ids = [r[0] for r in cur.fetchall()]
    start_idx = page * CHATS_PER_PAGE
    current_page_ids = all_ids[start_idx:start_idx + CHATS_PER_PAGE]
    kb = []
    text = f"📊 <b>Чаты (Стр. {page + 1}):</b>\n\n"
    for cid in current_page_ids:
        try:
            c = await bot.get_chat(cid)
            title = c.title or f"Личка ({cid})"
            text += f"• {title}\n"
            kb.append([InlineKeyboardButton(text=f"📢 {title[:20]}", callback_data=f"target:{cid}")])
        except: text += f"• Нет доступа к {cid}\n"
    nav = []
    if page > 0: nav.append(InlineKeyboardButton(text="⬅️", callback_data=f"adm_list:{page-1}"))
    if start_idx + CHATS_PER_PAGE < len(all_ids): nav.append(InlineKeyboardButton(text="➡️", callback_data=f"adm_list:{page+1}"))
    if nav: kb.append(nav)
    kb.append([InlineKeyboardButton(text="⬅ Назад", callback_data="back")])
    await call.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data == "adm_br_all", F.from_user.id.in_(ADMIN_IDS))
@dp.callback_query(F.data.startswith("target:"), F.from_user.id.in_(ADMIN_IDS))
async def br_start(call: CallbackQuery, state: FSMContext):
    target = "all" if "all" in call.data else call.data.split(":")[1]
    await state.update_data(target=target)
    await state.set_state(AdminStates.waiting_for_post if target=="all" else AdminStates.waiting_for_single_post)
    await call.message.edit_text("📝 Пришли пост для рассылки:", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_broadcast")]]))

@dp.message(StateFilter(AdminStates.waiting_for_post, AdminStates.waiting_for_single_post), F.from_user.id.in_(ADMIN_IDS))
async def br_msg_rec(message: Message, state: FSMContext):
    await state.update_data(msg_id=message.message_id, from_chat=message.chat.id)
    cur_st = await state.get_state()
    await state.set_state(AdminStates.waiting_for_link if cur_st == AdminStates.waiting_for_post else AdminStates.waiting_for_single_link)
    await message.answer("🔗 Введи кнопку: <code>Текст | ссылка</code>\nИли /skip", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⏭ Пропустить", callback_data="skip_link")]]))

@dp.callback_query(F.data == "skip_link", F.from_user.id.in_(ADMIN_IDS))
@dp.message(StateFilter(AdminStates.waiting_for_link, AdminStates.waiting_for_single_link), F.from_user.id.in_(ADMIN_IDS))
async def br_finish(event, state: FSMContext):
    data = await state.get_data()
    await state.clear()
    kb = None
    if isinstance(event, Message) and "|" in event.text:
        try:
            t, u = event.text.split("|", 1)
            kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t.strip(), url=u.strip())]])
        except: pass
    target_chats = [r[0] for r in cur.execute("SELECT DISTINCT chat_id FROM users").fetchall()] if data['target'] == "all" else [data['target']]
    m = await (event.answer if isinstance(event, Message) else event.message.answer)("🚀 Рассылка...")
    ok, err = 0, 0
    for cid in target_chats:
        try:
            await bot.copy_message(chat_id=cid, from_chat_id=data['from_chat'], message_id=data['msg_id'], reply_markup=kb)
            ok += 1
            await asyncio.sleep(0.05)
        except: err += 1
    await m.edit_text(f"✅ Успешно: {ok}, Ошибок: {err}")

# ================== ТРЕКИ ==================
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

# ================== БАТТЛЫ ==================
@dp.callback_query(F.data == "battle_menu")
async def btl_menu(call: CallbackQuery):
    await call.message.edit_text("⚔️ <b>Баттл-arena</b>\nНапиши <code>/battle</code> ответом на сообщение.", reply_markup=back_kb())

@dp.message(Command("battle"))
async def battle_cmd(message: Message):
    if not message.reply_to_message: return await message.answer("❌ Ответь на сообщение противника!")
    p1, p2 = message.from_user, message.reply_to_message.from_user
    u1 = get_user(message.chat.id, p1)
    if u1['energy'] < 2: return await message.answer("⚡ Нужно 2 энергии!")
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="✅ Принять", callback_data=f"bt_a|{p1.id}|{p2.id}"), InlineKeyboardButton(text="❌ Отказ", callback_data=f"bt_d")]])
    await message.answer(f"🎤 {p1.first_name} вызывает {p2.first_name}!", reply_markup=kb)

@dp.callback_query(F.data.startswith("bt_a"))
async def bt_acc(call: CallbackQuery):
    data = call.data.split("|")
    id1, id2 = int(data[1]), int(data[2])
    if call.from_user.id != id2: return await call.answer("Это не твой вызов!", show_alert=True)
    
    u1_info = await bot.get_chat_member(call.message.chat.id, id1)
    n1, n2 = u1_info.user.first_name, call.from_user.first_name
    add(call.message.chat.id, id1, "energy", -2)
    
    m = await call.message.edit_text(f"🔥 <b>БАТТЛ: {n1} VS {n2}</b>", reply_markup=None)
    s1, s2 = 0, 0
    for r in ["🥁 Бит", "🎤 Текст", "🎚️ Вайб"]:
        await asyncio.sleep(2); r1, r2 = randint(1, 10), randint(1, 10)
        s1 += r1; s2 += r2
        await m.edit_text(f"🔥 <b>Раунд: {r}</b>\n{n1}: {r1}\n{n2}: {r2}")
    
    res = f"🏆 Победа: {n1 if s1 > s2 else n2}!" if s1 != s2 else "🤝 Ничья!"
    if s1 != s2: add(call.message.chat.id, id1 if s1 > s2 else id2, "popularity", 2)
    await m.edit_text(f"🔥 <b>ИТОГ: {n1} ({s1}) VS {n2} ({s2})</b>\n\n{res}", reply_markup=back_kb())

@dp.callback_query(F.data == "bt_d")
async def bt_dec(call: CallbackQuery):
    await call.message.edit_text("❌ Баттл отклонен.")

# ================== ТОПЫ ==================
@dp.callback_query(F.data == "top")
async def top_menu(call: CallbackQuery):
    await call.message.edit_text("🏆 <b>Выберите топ:</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🏠 Чата", callback_data="top_c"), InlineKeyboardButton(text="🌍 Глобал", callback_data="top_g")],[InlineKeyboardButton(text="⬅ Назад", callback_data="back")]]))

@dp.callback_query(F.data.startswith("top_"))
async def show_top(call: CallbackQuery):
    is_c = "c" in call.data
    if is_c:
        cur.execute("SELECT name, popularity, label FROM users WHERE chat_id=? ORDER BY popularity DESC LIMIT 10",
                    (home_chat(call.from_user.id, call.message.chat.id),))
    else:
        cur.execute(GLOBAL_TOP)
    text = f"🏆 <b>{'Топ чата' if is_c else 'Глобальный топ'}</b>\n\n"
    for i, r in enumerate(cur.fetchall(), 1):
        lbl = f" «{r['label']}»" if r['label'] else ""
        text += f"{i}. {r['name']}{lbl} — ⭐ {r['popularity']}\n"
    await call.message.edit_text(text, reply_markup=back_kb())

# ================== ЭНЕРГИЯ И МАГАЗИН ==================
@dp.callback_query(F.data == "energy_info")
async def e_info(call: CallbackQuery):
    u = get_user(call.message.chat.id, call.from_user)
    await call.message.edit_text(f"⚡ <b>Энергия:</b> {u['energy']}/{u['energy_limit']}\n\nПополняется при покупке в магазине или через время.", reply_markup=back_kb())

@dp.callback_query(F.data == "shop")
async def shop_menu(call: CallbackQuery):
    u_id = call.from_user.id
    kb = [[InlineKeyboardButton(text="⚡ +10 Энергии — 200 FL$", callback_data=f"buy:e|{u_id}")],[InlineKeyboardButton(text="⬆ Лимит 50 — 600 FL$", callback_data=f"buy:l|{u_id}")],[InlineKeyboardButton(text="⬅ Назад", callback_data="back")]]
    u = get_user(call.message.chat.id, call.from_user)
    await call.message.edit_text(f"🛒 <b>Магазин</b>\n\n💰 Баланс: {u['balance']} FL$\n⚡ Энергия: {u['energy']}/{u['energy_limit']}", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data.startswith("buy:"))
async def buy_cmd(call: CallbackQuery):
    if not guard(call): return await call.answer("Это не ваш магазин!", show_alert=True)
    u = get_user(call.message.chat.id, call.from_user)
    t = call.data.split(":")[1].split("|")[0]
    price = 200 if t == 'e' else 600
    if u['balance'] < price: return await call.answer("Недостаточно FL$!", show_alert=True)
    
    add(u['chat_id'], u['user_id'], "balance", -price)
    if t == 'e': update(u['chat_id'], u['user_id'], "energy", min(u['energy'] + 10, u['energy_limit']))
    else: update(u['chat_id'], u['user_id'], "energy_limit", 50)
    await call.answer(f"✅ Успешно куплено! Баланс: {u['balance'] - price} FL$")
    await shop_menu(call)

# ================== ОСНОВНЫЕ КОМАНДЫ ==================
@dp.message(Command("start"))
async def start(message: Message):
    get_user(message.chat.id, message.from_user)
    await message.answer("🎧 <b>FL ПЕПЕ</b> — твой путь к хитам!", reply_markup=main_kb())
    if WEBAPP_URL and message.chat.type == "private":
        arg = message.text.partition("app_")[2]
        await message.answer("🐸 Студия в миниаппе", reply_markup=await app_kb(message.chat, arg if arg.lstrip("-").isdigit() else None))

@dp.callback_query(F.data == "back")
async def back_to_menu(call: CallbackQuery, state: FSMContext):
    await state.clear()
    get_user(call.message.chat.id, call.from_user)
    await call.message.edit_text("🎧 <b>Главное меню</b>", reply_markup=main_kb())

@dp.callback_query(F.data == "profile")
async def profile(call: CallbackQuery):
    u = get_user(call.message.chat.id, call.from_user)
    total = cur.execute("SELECT SUM(popularity-dup_pop) FROM users WHERE user_id=?", (call.from_user.id,)).fetchone()[0]
    await call.message.edit_text(f"🎤 <b>Профиль</b>\n👤 {u['name']}\n🎖️ {get_rank(u['popularity'])}\n🏷️ Лейбл: «{u['label'] or 'нет'}»\n\n💰 Баланс: {u['balance']} FL$\n⚡ Энергия: {u['energy']}/{u['energy_limit']}\n⭐ Популярность: {u['popularity']}\n🌍 Общая: {total}", reply_markup=back_kb())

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
    update(TARGET_CHAT_ID, message.from_user.id, "label", clean(message.text))
    await state.clear()
    await message.answer(f"✅ Теперь твой лейбл: <b>«{clean(message.text)}»</b>", reply_markup=main_kb())

@dp.callback_query(F.data == "income")
async def get_income(call: CallbackQuery):
    u = get_user(call.message.chat.id, call.from_user)
    if u["last_income"] == str(date.today()): return await call.answer("Доход уже получен сегодня!", show_alert=True)
    inc = max(200, u["popularity"] * 150)
    add(u["chat_id"], u["user_id"], "balance", inc); update(u["chat_id"], u["user_id"], "last_income", str(date.today()))
    await call.message.edit_text(f"💰 Ваш доход составил: +{inc} FL$", reply_markup=back_kb())

@dp.callback_query(F.data == "bonus")
async def bonus_cmd(call: CallbackQuery):
    await call.answer(do_bonus(get_user(call.message.chat.id, call.from_user)))

async def main():
    if WEBAPP_URL:
        await webapp.run(sys.modules[__name__])
        try:
            await bot.set_chat_menu_button(menu_button=MenuButtonWebApp(text="Студия", web_app=WebAppInfo(url=WEBAPP_URL)))
        except Exception as e:  # сбой сети не должен ронять бота
            print("Кнопка меню не установлена:", e)
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
