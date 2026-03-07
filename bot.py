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
# [span_0](start_span)Список ID администраторов[span_0](end_span)
ADMIN_IDS = [985545005, 7107724247]  
[span_1](start_span)TARGET_CHAT_ID = -1001579169101[span_1](end_span)
[span_2](start_span)CHATS_PER_PAGE = 5[span_2](end_span)

if not TOKEN:
    raise RuntimeError("BOT_TOKEN не задан")

# Используем папку data для сохранения БД при обновлениях через GitHub
if not os.path.exists("data"):
    os.makedirs("data")

DB_NAME = "data/flpepe.db"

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
    [span_3](start_span))""")[span_3](end_span)
    con.commit()

init_db()

# ================== УТИЛИТЫ ==================
def get_rank(popularity: int) -> str:
    if popularity >= 60: return "👑 Легенда"
    elif popularity >= 30: return "🚀 Хитмейкер"
    elif popularity >= 15: return "🌟 Саундмейкер"
    elif popularity >= 5: return "🎤 Артист"
    [span_4](start_span)else: return "🎧 Новичок"[span_4](end_span)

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
    [span_5](start_span)return dict(cur.fetchone())[span_5](end_span)

def update(chat_id, uid, field, value):
    cur.execute(f"UPDATE users SET {field}=? WHERE chat_id=? AND user_id=?", (value, chat_id, uid))
    con.commit()

def add(chat_id, uid, field, value):
    cur.execute(f"UPDATE users SET {field}={field}+? WHERE chat_id=? AND user_id=?", (value, chat_id, uid))
    con.commit()

def back_kb():
    [span_6](start_span)return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅ Назад", callback_data="back")]])[span_6](end_span)

def main_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👤 Профиль", callback_data="profile"), InlineKeyboardButton(text="🎵 Трек", callback_data="track")],
        [InlineKeyboardButton(text="⚔️ Баттл", callback_data="battle_menu"), InlineKeyboardButton(text="🏷️ Лейбл", callback_data="label")],
        [InlineKeyboardButton(text="🏆 Топ", callback_data="top"), InlineKeyboardButton(text="⚡ Энергия", callback_data="energy_info")],
        [InlineKeyboardButton(text="💰 Бонус", callback_data="bonus"), InlineKeyboardButton(text="📈 Доход", callback_data="income")],
        [InlineKeyboardButton(text="🛒 Магазин", callback_data="shop")]
    [span_7](start_span)])[span_7](end_span)

def guard(call: CallbackQuery):
    if "|" in (call.data or ""):
        try:
            owner_id = int(call.data.split("|")[-1])
            return owner_id == call.from_user.id
        except: return True
    [span_8](start_span)return True[span_8](end_span)

# ================== АДМИН-КОМАНДЫ ==================
@dp.message(Command("givepop"), F.from_user.id.in_(ADMIN_IDS))
async def give_pop_cmd(message: Message):
    args = message.text.split()
    if message.reply_to_message:
        if len(args) < 2: return await message.reply("Использование: /givepop [количество]")
        amount = int(args[1])
        target_id = message.reply_to_message.from_user.id
        add(message.chat.id, target_id, "popularity", amount)
        await message.answer(f"✅ Игроку {message.reply_to_message.from_user.first_name} выдано ⭐ {amount} популярности!")
    elif len(args) == 3:
        target_id, amount = int(args[1]), int(args[2])
        add(message.chat.id, target_id, "popularity", amount)
        await message.answer(f"✅ Пользователю <code>{target_id}</code> выдано ⭐ {amount} популярности!")
    else:
        await message.reply("Используй: `/givepop 50` (ответ на сообщение) или `/givepop [ID] 50`.")

# ================== КОМАНДА /JOB ==================
@dp.message(Command("job"))
async def job_command(message: Message):
    if message.chat.type != "private" and message.chat.id != TARGET_CHAT_ID: 
        return
    u = get_user(message.chat.id, message.from_user)
    now = int(time.time())
    if now - u['last_job'] < 1800:
        remaining = (1800 - (now - u['last_job'])) // 60
        return await message.reply(f"⏳ Ты уже работал! [span_9](start_span)Приходи через {remaining} мин.")[span_9](end_span)
    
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
    [span_10](start_span)]
    
    random_pop = randint(3, 7)[span_10](end_span)
    update(message.chat.id, message.from_user.id, "last_job", now)
    add(message.chat.id, message.from_user.id, "popularity", random_pop)
    updated_user = get_user(message.chat.id, message.from_user)
    [span_11](start_span)await message.answer(f"{choice(phrases)}\n\n⭐ Популярность: +{random_pop}\n📈 Всего популярности: {updated_user['popularity']}")[span_11](end_span)

# ================== АДМИН-ПАНЕЛЬ ==================
@dp.message(Command("admin"), F.from_user.id.in_(ADMIN_IDS))
async def admin_menu(message: Message):
    await message.answer("🛠 <b>Админ-панель</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📢 Общая рассылка", callback_data="adm_br_all")],
        [InlineKeyboardButton(text="📊 Список чатов", callback_data="adm_list:0")]
    [span_12](start_span)]))[span_12](end_span)

@dp.callback_query(F.data == "cancel_broadcast")
async def cancel_br(call: CallbackQuery, state: FSMContext):
    await state.clear()
    [span_13](start_span)await call.message.edit_text("❌ Рассылка отменена.", reply_markup=back_kb())[span_13](end_span)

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
    [span_14](start_span)await call.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))[span_14](end_span)

@dp.callback_query(F.data == "adm_br_all", F.from_user.id.in_(ADMIN_IDS))
@dp.callback_query(F.data.startswith("target:"), F.from_user.id.in_(ADMIN_IDS))
async def br_start(call: CallbackQuery, state: FSMContext):
    target = "all" if "all" in call.data else call.data.split(":")[1]
    await state.update_data(target=target)
    await state.set_state(AdminStates.waiting_for_post if target=="all" else AdminStates.waiting_for_single_post)
    [span_15](start_span)await call.message.edit_text("📝 Пришли пост для рассылки:", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_broadcast")]]))[span_15](end_span)

@dp.message(StateFilter(AdminStates.waiting_for_post, AdminStates.waiting_for_single_post), F.from_user.id.in_(ADMIN_IDS))
async def br_msg_rec(message: Message, state: FSMContext):
    await state.update_data(msg_id=message.message_id, from_chat=message.chat.id)
    cur_st = await state.get_state()
    await state.set_state(AdminStates.waiting_for_link if cur_st == AdminStates.waiting_for_post else AdminStates.waiting_for_single_link)
    [span_16](start_span)await message.answer("🔗 Введи кнопку: <code>Текст | ссылка</code>\nИли /skip", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⏭ Пропустить", callback_data="skip_link")]]))[span_16](end_span)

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
    [span_17](start_span)await m.edit_text(f"✅ Успешно: {ok}, Ошибок: {err}")[span_17](end_span)

# ================== МЕХАНИКА ТРЕКА ==================
@dp.callback_query(F.data == "track")
async def track_start(call: CallbackQuery):
    u = get_user(call.message.chat.id, call.from_user)
    if u["energy"] <= 0: return await call.message.edit_text("⚡ Нет энергии!", reply_markup=back_kb())
    [span_18](start_span)await call.message.edit_text("🎵 <b>Этап 1: 🥁 Бит</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🥁 Сделать бит", callback_data=f"tr:arr|{u['user_id']}")],[InlineKeyboardButton(text="⬅ Назад", callback_data="back")]]))[span_18](end_span)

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
        [span_19](start_span)await call.message.edit_text(f"🎵 <b>Трек выпущен!</b>\n\n🎯 RZT: {r}\n⭐ Популярность +{pop}\n💰 +{inc} FL$", reply_markup=back_kb())[span_19](end_span)

# ================== БАТТЛЫ ==================
@dp.callback_query(F.data == "battle_menu")
async def btl_menu(call: CallbackQuery):
    [span_20](start_span)await call.message.edit_text("⚔️ <b>Баттл-arena</b>\nНапиши <code>/battle</code> ответом на сообщение.", reply_markup=back_kb())[span_20](end_span)

@dp.message(Command("battle"))
async def battle_cmd(message: Message):
    if not message.reply_to_message: return await message.answer("❌ Ответь на сообщение противника!")
    p1, p2 = message.from_user, message.reply_to_message.from_user
    u1 = get_user(message.chat.id, p1)
    if u1['energy'] < 2: return await message.answer("⚡ Нужно 2 энергии!")
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="✅ Принять", callback_data=f"bt_a|{p1.id}|{p2.id}"), InlineKeyboardButton(text="❌ Отказ", callback_data=f"bt_d")]])
    [span_21](start_span)await message.answer(f"🎤 {p1.first_name} вызывает {p2.first_name}!", reply_markup=kb)[span_21](end_span)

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
    [span_22](start_span)await m.edit_text(f"🔥 <b>ИТОГ: {n1} ({s1}) VS {n2} ({s2})</b>\n\n{res}", reply_markup=back_kb())[span_22](end_span)

@dp.callback_query(F.data == "bt_d")
async def bt_dec(call: CallbackQuery):
    [span_23](start_span)await call.message.edit_text("❌ Баттл отклонен.")[span_23](end_span)

# ================== ТОПЫ ==================
@dp.callback_query(F.data == "top")
async def top_menu(call: CallbackQuery):
    [span_24](start_span)await call.message.edit_text("🏆 <b>Выберите топ:</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🏠 Чата", callback_data="top_c"), InlineKeyboardButton(text="🌍 Глобал", callback_data="top_g")],[InlineKeyboardButton(text="⬅ Назад", callback_data="back")]]))[span_24](end_span)

@dp.callback_query(F.data.startswith("top_"))
async def show_top(call: CallbackQuery):
    is_c = "c" in call.data
    cur.execute(f"SELECT name, popularity, label FROM users {'WHERE chat_id=?' if is_c else ''} ORDER BY popularity DESC LIMIT 10", (call.message.chat.id,) if is_c else ())
    text = f"🏆 <b>{'Топ чата' if is_c else 'Глобальный топ'}</b>\n\n"
    for i, r in enumerate(cur.fetchall(), 1):
        lbl = f" «{r['label']}»" if r['label'] else ""
        text += f"{i}. {r['name']}{lbl} — ⭐ {r['popularity']}\n"
    [span_25](start_span)await call.message.edit_text(text, reply_markup=back_kb())[span_25](end_span)

# ================== МАГАЗИН И ЭНЕРГИЯ ==================
@dp.callback_query(F.data == "energy_info")
async def e_info(call: CallbackQuery):
    u = get_user(call.message.chat.id, call.from_user)
    [span_26](start_span)await call.message.edit_text(f"⚡ <b>Энергия:</b> {u['energy']}/{u['energy_limit']}\n\nПополняется при покупке в магазине или через время.", reply_markup=back_kb())[span_26](end_span)

@dp.callback_query(F.data == "shop")
async def shop_menu(call: CallbackQuery):
    u_id = call.from_user.id
    kb = [[InlineKeyboardButton(text="⚡ +10 Энергии — 200 FL$", callback_data=f"buy:e|{u_id}")],[InlineKeyboardButton(text="⬆ Лимит 50 — 600 FL$", callback_data=f"buy:l|{u_id}")],[InlineKeyboardButton(text="⬅ Назад", callback_data="back")]]
    [span_27](start_span)await call.message.edit_text("🛒 <b>Магазин</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))[span_27](end_span)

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
    await call.answer("✅ Успешно куплено!")
    [span_28](start_span)await shop_menu(call)[span_28](end_span)

# ================== ПРОФИЛЬ И ЛЕЙБЛ ==================
@dp.message(Command("start"))
async def start(message: Message):
    get_user(message.chat.id, message.from_user)
    [span_29](start_span)await message.answer("🎧 <b>FL ПЕПЕ</b> — твой путь к хитам!", reply_markup=main_kb())[span_29](end_span)

@dp.callback_query(F.data == "back")
async def back_to_menu(call: CallbackQuery, state: FSMContext):
    await state.clear()
    get_user(call.message.chat.id, call.from_user)
    [span_30](start_span)await call.message.edit_text("🎧 <b>Главное меню</b>", reply_markup=main_kb())[span_30](end_span)

@dp.callback_query(F.data == "profile")
async def profile(call: CallbackQuery):
    u = get_user(call.message.chat.id, call.from_user)
    [span_31](start_span)await call.message.edit_text(f"🎤 <b>Профиль</b>\n👤 {u['name']}\n🎖️ {get_rank(u['popularity'])}\n🏷️ Лейбл: «{u['label'] or 'нет'}»\n\n💰 Баланс: {u['balance']} FL$\n⚡ Энергия: {u['energy']}/{u['energy_limit']}\n⭐ Популярность: {u['popularity']}", reply_markup=back_kb())[span_31](end_span)

@dp.callback_query(F.data == "label")
async def label_menu(call: CallbackQuery):
    u = get_user(call.message.chat.id, call.from_user)
    [span_32](start_span)await call.message.edit_text(f"🏷️ <b>Твой лейбл:</b> «{u['label'] or 'отсутствует'}»", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="✍️ Изменить", callback_data=f"ed_l|{u['user_id']}")],[InlineKeyboardButton(text="⬅ Назад", callback_data="back")]]))[span_32](end_span)

@dp.callback_query(F.data.startswith("ed_l"))
async def ed_l(call: CallbackQuery, state: FSMContext):
    if not guard(call): return
    await state.set_state(UserStates.waiting_for_label_name)
    [span_33](start_span)await call.message.edit_text("✍️ Введите название лейбла (до 30 символов):", reply_markup=back_kb())[span_33](end_span)

@dp.message(UserStates.waiting_for_label_name)
async def proc_lbl(message: Message, state: FSMContext):
    update(message.chat.id, message.from_user.id, "label", message.text[:30])
    await state.clear()
    [span_34](start_span)await message.answer(f"✅ Теперь твой лейбл: <b>«{message.text[:30]}»</b>", reply_markup=main_kb())[span_34](end_span)

# ================== ДОХОД И БОНУС ==================
@dp.callback_query(F.data == "income")
async def get_income(call: CallbackQuery):
    u = get_user(call.message.chat.id, call.from_user)
    if u["last_income"] == str(date.today()): return await call.answer("Доход уже получен сегодня!", show_alert=True)
    inc = max(200, u["popularity"] * 150)
    add(u["chat_id"], u["user_id"], "balance", inc); update(u["chat_id"], u["user_id"], "last_income", str(date.today()))
    [span_35](start_span)await call.message.edit_text(f"💰 Ваш доход составил: +{inc} FL$", reply_markup=back_kb())[span_35](end_span)

@dp.callback_query(F.data == "bonus")
async def bonus_cmd(call: CallbackQuery):
    add(call.message.chat.id, call.from_user.id, "balance", 150)
    [span_36](start_span)await call.answer("💰 Бонус +150 FL$")[span_36](end_span)

async def main(): await dp.start_polling(bot)
if __name__ == "__main__": asyncio.run(main())
