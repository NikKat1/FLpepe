import asyncio
import os
import sqlite3
import time
import random
from typing import Optional

from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

# ================= НАСТРОЙКИ =================
BOT_TOKEN = os.getenv("BOT_TOKEN") or "8555749676:AAEpbQjH3a7Hv8R9I5pXI2gVTyUdOtTSNQI"

ENERGY_BASE = 20
DAILY_MIN = 100
DAILY_MAX = 300
RELEASE_REWARD = {30: 150, 60: 300, 90: 600}

SHOP = {
    "energy":      {"name": "⚡ +5 энергии",        "price": 500,  "energy": 5},
    "energy_big":  {"name": "⚡ +10 энергии",       "price": 900,  "energy": 10},
    "fame":        {"name": "⭐ +10 популярности",  "price": 800,  "fame": 10},
    "fame_big":    {"name": "🌟 +25 популярности", "price": 1800, "fame": 25},
    "artist":      {"name": "🎤 Роль Artist",       "price": 400,  "role": "artist"},
    "producer":    {"name": "🎧 Роль Producer",     "price": 800,  "role": "producer"},
    "label":       {"name": "🏷 Купить лейбл",       "price": 2500, "role": "label"},
}

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# ================= БАЗА =================
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "flpepe.db")
conn = sqlite3.connect(DB_PATH, check_same_thread=False)
cursor = conn.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    name TEXT,
    username TEXT,
    balance INTEGER DEFAULT 100,
    fame INTEGER DEFAULT 0,
    energy INTEGER DEFAULT 20,
    role TEXT DEFAULT 'none',
    label_name TEXT DEFAULT NULL,
    last_daily INTEGER DEFAULT 0
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS tracks (
    user_id INTEGER PRIMARY KEY,
    stage TEXT,
    rzt_score INTEGER DEFAULT NULL
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS battles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    challenger_id INTEGER,
    opponent_id INTEGER,
    status TEXT,
    created_at INTEGER
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS transfers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sender_id INTEGER,
    receiver_id INTEGER,
    amount INTEGER,
    created_at INTEGER
)
""")

conn.commit()

# ================= УТИЛИТЫ =================
def now():
    return int(time.time())

def save():
    conn.commit()

def get_name(user: Optional[types.User]):
    if not user:
        return "Без имени"
    return user.full_name if user.full_name else "Без имени"

# ВАЖНО: БЕЗ РЕКУРСИИ
def get_user(uid, tg_user: Optional[types.User] = None):
    cursor.execute("SELECT * FROM users WHERE user_id = ?", (uid,))
    user = cursor.fetchone()

    name = get_name(tg_user)
    username = tg_user.username if tg_user and tg_user.username else None

    if not user:
        cursor.execute(
            "INSERT INTO users (user_id, name, username) VALUES (?, ?, ?)",
            (uid, name, username)
        )
        save()
        cursor.execute("SELECT * FROM users WHERE user_id = ?", (uid,))
        return cursor.fetchone()

    updated = False
    if name and user[1] != name:
        cursor.execute("UPDATE users SET name = ? WHERE user_id = ?", (name, uid))
        updated = True
    if username and user[2] != username:
        cursor.execute("UPDATE users SET username = ? WHERE user_id = ?", (username, uid))
        updated = True

    if updated:
        save()
        cursor.execute("SELECT * FROM users WHERE user_id = ?", (uid,))
        return cursor.fetchone()

    return user

def get_track(uid):
    cursor.execute("SELECT stage, rzt_score FROM tracks WHERE user_id = ?", (uid,))
    return cursor.fetchone()

# ================= ЗАЩИТА КНОПОК =================
def check_owner(call: types.CallbackQuery):
    try:
        owner_id = int(call.data.split(":")[-1])
        return call.from_user.id == owner_id
    except:
        return False

# ================= КНОПКИ =================
def main_kb(owner_id: int):
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🎤 Профиль", callback_data=f"profile:{owner_id}"),
            InlineKeyboardButton(text="🎵 Трек", callback_data=f"track:{owner_id}")
        ],
        [
            InlineKeyboardButton(text="🏆 Топ", callback_data=f"top:{owner_id}"),
            InlineKeyboardButton(text="⚡ Энергия", callback_data=f"energy:{owner_id}")
        ],
        [
            InlineKeyboardButton(text="💰 Бонус", callback_data=f"daily:{owner_id}"),
            InlineKeyboardButton(text="🛒 Магазин", callback_data=f"shop:{owner_id}")
        ],
        [
            InlineKeyboardButton(text="🔥 Баттл", callback_data=f"battle:{owner_id}")
        ]
    ])

def profile_kb(owner_id: int):
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="💸 Передать", callback_data=f"pay:{owner_id}"),
            InlineKeyboardButton(text="📜 История", callback_data=f"pay_history:{owner_id}")
        ],
        [InlineKeyboardButton(text="⬅ Назад", callback_data=f"menu:{owner_id}")]
    ])

def back_kb(owner_id: int):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅ Назад", callback_data=f"menu:{owner_id}")]
    ])

def shop_kb(owner_id: int):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"⚡ +5 энергии — {SHOP['energy']['price']} FL$", callback_data=f"buy_energy:{owner_id}")],
        [InlineKeyboardButton(text=f"⚡ +10 энергии — {SHOP['energy_big']['price']} FL$", callback_data=f"buy_energy_big:{owner_id}")],
        [InlineKeyboardButton(text=f"⭐ +10 популярности — {SHOP['fame']['price']} FL$", callback_data=f"buy_fame:{owner_id}")],
        [InlineKeyboardButton(text=f"🌟 +25 популярности — {SHOP['fame_big']['price']} FL$", callback_data=f"buy_fame_big:{owner_id}")],
        [InlineKeyboardButton(text=f"🎤 Роль Artist — {SHOP['artist']['price']} FL$", callback_data=f"buy_artist:{owner_id}")],
        [InlineKeyboardButton(text=f"🎧 Роль Producer — {SHOP['producer']['price']} FL$", callback_data=f"buy_producer:{owner_id}")],
        [InlineKeyboardButton(text=f"🏷 Купить лейбл — {SHOP['label']['price']} FL$", callback_data=f"buy_label:{owner_id}")],
        [InlineKeyboardButton(text="⬅ Назад", callback_data=f"menu:{owner_id}")]
    ])

def track_kb(owner_id: int):
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🎼 Бит", callback_data=f"track_beat:{owner_id}"),
            InlineKeyboardButton(text="🎤 Вокал", callback_data=f"track_vocals:{owner_id}")
        ],
        [
            InlineKeyboardButton(text="🎼 Аранж", callback_data=f"track_arrange:{owner_id}"),
            InlineKeyboardButton(text="🎛 Микс", callback_data=f"track_mix:{owner_id}")
        ],
        [
            InlineKeyboardButton(text="🖼 Обложка", callback_data=f"track_cover:{owner_id}"),
            InlineKeyboardButton(text="🚀 Релиз", callback_data=f"track_release:{owner_id}")
        ],
        [InlineKeyboardButton(text="⬅ Назад", callback_data=f"menu:{owner_id}")]
    ])

def battle_menu_kb(owner_id: int):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⚔ Вызвать по ID", callback_data=f"battle_invite:{owner_id}")],
        [InlineKeyboardButton(text="📥 Входящие", callback_data=f"battle_inbox:{owner_id}")],
        [InlineKeyboardButton(text="⬅ Назад", callback_data=f"menu:{owner_id}")]
    ])

# ================= КОМАНДЫ =================
@dp.message(Command("start"))
async def start(message: types.Message):
    uid = message.from_user.id
    get_user(uid, message.from_user)
    await message.answer("🎧 *FL ПЕПЕ — Музыкальная экономика*", parse_mode="Markdown", reply_markup=main_kb(uid))

@dp.message(Command("me"))
async def me(message: types.Message):
    uid = message.from_user.id
    u = get_user(uid, message.from_user)
    await message.answer(
        f"🎤 *Профиль*\n\n"
        f"👤 {u[1]}\n"
        f"💰 Баланс: {u[3]} FL$\n"
        f"⭐ Популярность: {u[4]}\n"
        f"⚡ Энергия: {u[5]}/{ENERGY_BASE}\n"
        f"🎭 Роль: {u[6]}\n"
        f"🏷 Лейбл: {u[7] or '—'}",
        parse_mode="Markdown",
        reply_markup=profile_kb(uid)
    )

# ================= CALLBACK =================
@dp.callback_query()
async def callbacks(call: types.CallbackQuery):
    if not check_owner(call):
        await call.answer("⛔ Это меню не для тебя", show_alert=True)
        return

    action, owner_id = call.data.split(":")
    owner_id = int(owner_id)
    u = get_user(owner_id, call.from_user)

    if action == "menu":
        await call.message.edit_text("🎧 Панель", reply_markup=main_kb(owner_id))

    elif action == "profile":
        await call.message.edit_text(
            f"🎤 *Профиль*\n\n"
            f"👤 {u[1]}\n"
            f"💰 Баланс: {u[3]} FL$\n"
            f"⭐ Популярность: {u[4]}\n"
            f"⚡ Энергия: {u[5]}/{ENERGY_BASE}\n"
            f"🎭 Роль: {u[6]}\n"
            f"🏷 Лейбл: {u[7] or '—'}",
            parse_mode="Markdown",
            reply_markup=profile_kb(owner_id)
        )

    elif action == "pay":
        await call.message.edit_text(
            "💸 *Перевод денег*\n\n"
            "Отправь сообщение:\n"
            "`@username сумма`\n\n"
            "Пример:\n"
            "`@nik 500`",
            parse_mode="Markdown",
            reply_markup=back_kb(owner_id)
        )

    elif action == "pay_history":
        cursor.execute("""
            SELECT sender_id, receiver_id, amount, created_at
            FROM transfers
            WHERE sender_id=? OR receiver_id=?
            ORDER BY created_at DESC
            LIMIT 10
        """, (owner_id, owner_id))
        rows = cursor.fetchall()
        text = "📜 *История переводов (последние 10)*\n\n"
        if not rows:
            text += "Пока пусто."
        else:
            for s, r, a, t in rows:
                direction = "➡" if s == owner_id else "⬅"
                text += f"{direction} {a} FL$ | {s} → {r}\n"
        await call.message.edit_text(text, parse_mode="Markdown", reply_markup=back_kb(owner_id))

    elif action == "top":
        cursor.execute("SELECT name, fame, balance FROM users ORDER BY fame DESC LIMIT 10")
        rows = cursor.fetchall()
        text = "🏆 *ТОП АРТИСТОВ*\n\n"
        if rows:
            for i, (name, fame, balance) in enumerate(rows, 1):
                nm = name if name and name.lower() != "none" else "Без имени"
                text += f"{i}. {nm} — ⭐ {fame} | 💰 {balance} FL$\n"
        else:
            text += "Пока пусто."
        await call.message.edit_text(text, parse_mode="Markdown", reply_markup=back_kb(owner_id))

    elif action == "energy":
        await call.message.edit_text(
            f"⚡ *Энергия*\n\nТекущая: {u[5]}/{ENERGY_BASE}",
            parse_mode="Markdown",
            reply_markup=back_kb(owner_id)
        )

    elif action == "daily":
        if now() - (u[8] or 0) < 24 * 3600:
            await call.answer("⏳ Бонус уже получен сегодня", show_alert=True)
            return
        reward = random.randint(DAILY_MIN, DAILY_MAX)
        cursor.execute(
            "UPDATE users SET balance = balance + ?, fame = fame + 1, last_daily = ? WHERE user_id = ?",
            (reward, now(), owner_id)
        )
        save()
        await call.message.edit_text(
            f"🎁 *Ежедневный бонус*\n\n💰 +{reward} FL$\n⭐ +1",
            parse_mode="Markdown",
            reply_markup=back_kb(owner_id)
        )

    elif action == "shop":
        await call.message.edit_text("🛒 *Магазин*", parse_mode="Markdown", reply_markup=shop_kb(owner_id))

    elif action.startswith("buy_"):
        key = action.replace("buy_", "")
        item = SHOP.get(key)
        if not item:
            await call.answer("❌ Товар не найден", show_alert=True)
            return
        if u[3] < item["price"]:
            await call.answer("❌ Недостаточно средств", show_alert=True)
            return

        cursor.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (item["price"], owner_id))
        if "energy" in item:
            cursor.execute("UPDATE users SET energy = energy + ? WHERE user_id = ?", (item["energy"], owner_id))
        if "fame" in item:
            cursor.execute("UPDATE users SET fame = fame + ? WHERE user_id = ?", (item["fame"], owner_id))
        if "role" in item:
            cursor.execute("UPDATE users SET role = ? WHERE user_id = ?", (item["role"], owner_id))
        save()

        u = get_user(owner_id, call.from_user)
        await call.message.edit_text(
            f"✅ Куплено: {item['name']}\n\n"
            f"💰 Баланс: {u[3]} FL$\n"
            f"⭐ Популярность: {u[4]}\n"
            f"⚡ Энергия: {u[5]}/{ENERGY_BASE}",
            reply_markup=shop_kb(owner_id)
        )

    elif action == "track":
        tr = get_track(owner_id)
        stage = tr[0] if tr else "нет проекта"
        await call.message.edit_text(
            f"🎵 *Создание трека*\n\nТекущий этап: *{stage}*",
            parse_mode="Markdown",
            reply_markup=track_kb(owner_id)
        )

    elif action.startswith("track_"):
        step = action.replace("track_", "")
        tr = get_track(owner_id)
        current = tr[0] if tr else None

        def set_stage(new_stage):
            cursor.execute(
                "INSERT OR REPLACE INTO tracks (user_id, stage) VALUES (?, ?)",
                (owner_id, new_stage)
            )
            save()

        ok = True
        msg = ""
        if step == "beat":
            set_stage("beat"); msg = "🎼 Бит создан"
        elif step == "vocals":
            ok = (current == "beat"); msg = "🎤 Вокал записан" if ok else "❌ Сначала бит"
            if ok: set_stage("vocals")
        elif step == "arrange":
            ok = (current == "vocals"); msg = "🎼 Аранж готов" if ok else "❌ Сначала вокал"
            if ok: set_stage("arrange")
        elif step == "mix":
            ok = (current == "arrange"); msg = "🎛 Микс готов" if ok else "❌ Сначала аранж"
            if ok: set_stage("mix")
        elif step == "cover":
            ok = (current == "mix"); msg = "🖼 Обложка готова" if ok else "❌ Сначала микс"
            if ok: set_stage("cover")
        elif step == "release":
            ok = (current == "cover")
            if not ok:
                msg = "❌ Сначала обложка"
            else:
                rzt = random.choice([30, 60, 90])
                reward = RELEASE_REWARD[rzt]
                cursor.execute(
                    "UPDATE tracks SET stage='released', rzt_score=? WHERE user_id=?",
                    (rzt, owner_id)
                )
                cursor.execute(
                    "UPDATE users SET balance = balance + ?, fame = fame + 3 WHERE user_id=?",
                    (reward, owner_id)
                )
                save()
                await call.message.edit_text(
                    f"🚀 *Релиз!*\n\n⭐ RZT: {rzt}\n💰 +{reward} FL$\n⭐ +3",
                    parse_mode="Markdown",
                    reply_markup=back_kb(owner_id)
                )
                await call.answer()
                return

        await call.message.edit_text(msg, reply_markup=track_kb(owner_id))

    elif action == "battle":
        await call.message.edit_text("🔥 *Баттлы*", parse_mode="Markdown", reply_markup=battle_menu_kb(owner_id))

    elif action == "battle_invite":
        await call.message.edit_text(
            "⚔ *Вызов на баттл*\n\n"
            "Отправь команду:\n"
            "`/battle <user_id>`",
            parse_mode="Markdown",
            reply_markup=back_kb(owner_id)
        )

    elif action == "battle_inbox":
        cursor.execute(
            "SELECT id, challenger_id FROM battles WHERE opponent_id=? AND status='pending' ORDER BY created_at DESC",
            (owner_id,)
        )
        rows = cursor.fetchall()
        if not rows:
            await call.message.edit_text("📭 Вызовов нет", reply_markup=back_kb(owner_id))
        else:
            kb = []
            for bid, challenger in rows:
                kb.append([
                    InlineKeyboardButton(
                        text=f"⚔ Принять от {challenger}",
                        callback_data=f"battle_accept_{bid}:{owner_id}"
                    )
                ])
            kb.append([InlineKeyboardButton(text="⬅ Назад", callback_data=f"menu:{owner_id}")])
            await call.message.edit_text(
                "📥 *Входящие вызовы*",
                parse_mode="Markdown",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=kb)
            )

    elif action.startswith("battle_accept_"):
        battle_id = int(action.replace("battle_accept_", ""))
        cursor.execute("SELECT challenger_id, opponent_id, status FROM battles WHERE id=?", (battle_id,))
        row = cursor.fetchone()
        if not row or row[2] != "pending":
            await call.answer("❌ Вызов недоступен", show_alert=True)
            return
        challenger_id, opponent_id, _ = row
        if opponent_id != owner_id:
            await call.answer("⛔ Это не твой вызов", show_alert=True)
            return

        def battle_score(uid):
            tr = get_track(uid)
            rzt = tr[1] if tr and tr[1] else 0
            usr = get_user(uid)
            fame = usr[4]
            return rzt + fame

        score_a = battle_score(challenger_id)
        score_b = battle_score(opponent_id)

        if score_a == score_b:
            winner = random.choice([challenger_id, opponent_id])
        else:
            winner = challenger_id if score_a > score_b else opponent_id

        win_reward = 200
        cursor.execute("UPDATE users SET balance = balance + ?, fame = fame + 2 WHERE user_id=?", (win_reward, winner))
        cursor.execute("UPDATE battles SET status='done' WHERE id=?", (battle_id,))
        save()

        await call.message.edit_text(
            f"🔥 *Баттл завершён!*\n\n"
            f"🏆 Победитель: `{winner}`\n"
            f"💰 Награда: +{win_reward} FL$\n"
            f"⭐ +2 популярности",
            parse_mode="Markdown",
            reply_markup=back_kb(owner_id)
        )

    await call.answer()

# ================= ПЕРЕВОД ПО USERNAME (БЕЗ КОМАНДЫ) =================
@dp.message()
async def pay_by_username(message: types.Message):
    if not message.text:
        return

    text = message.text.strip()
    parts = text.split()
    if len(parts) != 2:
        return

    raw_username = parts[0].lstrip("@").lower()
    amount_str = parts[1]

    if not raw_username.isalnum() or not amount_str.isdigit():
        return

    amount = int(amount_str)
    if amount <= 0:
        await message.answer("❌ Сумма должна быть больше 0")
        return

    sender_id = message.from_user.id
    sender = get_user(sender_id, message.from_user)

    cursor.execute("SELECT user_id, name FROM users WHERE LOWER(username)=?", (raw_username,))
    row = cursor.fetchone()
    if not row:
        await message.answer("❌ Пользователь не найден. Пусть он сначала напишет боту.")
        return

    receiver_id, receiver_name = row
    if sender_id == receiver_id:
        await message.answer("❌ Нельзя отправить деньги себе")
        return

    if sender[3] < amount:
        await message.answer("❌ Недостаточно средств")
        return

    cursor.execute("UPDATE users SET balance = balance - ? WHERE user_id=?", (amount, sender_id))
    cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (amount, receiver_id))
    cursor.execute(
        "INSERT INTO transfers (sender_id, receiver_id, amount, created_at) VALUES (?, ?, ?, ?)",
        (sender_id, receiver_id, amount, now())
    )
    save()

    await message.answer(
        f"💸 *Перевод выполнен!*\n\n"
        f"➡ Кому: @{raw_username}\n"
        f"💰 Сумма: {amount} FL$",
        parse_mode="Markdown"
    )

# ================= ЗАПУСК =================
async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
