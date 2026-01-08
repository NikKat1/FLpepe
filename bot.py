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

# ================= БАЗА (ПОСТОЯННОЕ ХРАНИЛИЩЕ BOTHOST) =================
DB_DIR = "/data"
DB_PATH = f"{DB_DIR}/flpepe.db"

# гарантируем, что папка существует
os.makedirs(DB_DIR, exist_ok=True)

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

# БЕЗ РЕКУРСИИ — данные не слетают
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

# ================= ЗАЩИТА КНОПОК (ПОЛЬЗОВАТЕЛЬ ИЛИ ЧАТ/КАНАЛ) =================
def check_owner(call: types.CallbackQuery):
    try:
        owner_id = int(call.data.split(":")[-1])

        # 1) если нажал сам пользователь
        if call.from_user and call.from_user.id == owner_id:
            return True

        # 2) если сообщение отправлено от имени группы/канала
        if call.message and call.message.sender_chat:
            if call.message.sender_chat.id == owner_id:
                return True

        return False
    except:
        return False

# ================= КНОПКИ =================
def main_kb(owner_id: int):
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🎤 Профиль", callback_data=f"profile:{owner_id}"),
            InlineKeyboardButton(text="🛒 Магазин", callback_data=f"shop:{owner_id}")
        ],
        [
            InlineKeyboardButton(text="🏆 Топ", callback_data=f"top:{owner_id}"),
            InlineKeyboardButton(text="⚡ Энергия", callback_data=f"energy:{owner_id}")
        ],
        [
            InlineKeyboardButton(text="💰 Бонус", callback_data=f"daily:{owner_id}")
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

# ================= КОМАНДЫ =================
@dp.message(Command("start"))
async def start(message: types.Message):
    owner_id = message.sender_chat.id if message.sender_chat else message.from_user.id
    get_user(message.from_user.id, message.from_user)
    await message.answer("🎧 *FL ПЕПЕ — Музыкальная экономика*", parse_mode="Markdown", reply_markup=main_kb(owner_id))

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

    # профиль всегда берём реального пользователя
    u = get_user(call.from_user.id, call.from_user)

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

        cursor.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (item["price"], u[0]))
        if "energy" in item:
            cursor.execute("UPDATE users SET energy = energy + ? WHERE user_id = ?", (item["energy"], u[0]))
        if "fame" in item:
            cursor.execute("UPDATE users SET fame = fame + ? WHERE user_id = ?", (item["fame"], u[0]))
        if "role" in item:
            cursor.execute("UPDATE users SET role = ? WHERE user_id = ?", (item["role"], u[0]))
        save()

        u = get_user(call.from_user.id, call.from_user)
        await call.message.edit_text(
            f"✅ Куплено: {item['name']}\n\n"
            f"💰 Баланс: {u[3]} FL$\n"
            f"⭐ Популярность: {u[4]}\n"
            f"⚡ Энергия: {u[5]}/{ENERGY_BASE}",
            reply_markup=shop_kb(owner_id)
        )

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
            (reward, now(), u[0])
        )
        save()
        await call.message.edit_text(
            f"🎁 *Ежедневный бонус*\n\n💰 +{reward} FL$\n⭐ +1",
            parse_mode="Markdown",
            reply_markup=back_kb(owner_id)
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
        """, (u[0], u[0]))
        rows = cursor.fetchall()
        text = "📜 *История переводов (последние 10)*\n\n"
        if not rows:
            text += "Пока пусто."
        else:
            for s, r, a, t in rows:
                direction = "➡" if s == u[0] else "⬅"
                text += f"{direction} {a} FL$ | {s} → {r}\n"
        await call.message.edit_text(text, parse_mode="Markdown", reply_markup=back_kb(owner_id))

    await call.answer()

# ================= ПЕРЕВОД ПО USERNAME (БЕЗ КОМАНДЫ) =================
@dp.message()
async def pay_by_username(message: types.Message):
    if not message.text or not message.from_user:
        return

    parts = message.text.strip().split()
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

    sender = get_user(message.from_user.id, message.from_user)

    cursor.execute("SELECT user_id FROM users WHERE LOWER(username)=?", (raw_username,))
    row = cursor.fetchone()
    if not row:
        await message.answer("❌ Пользователь не найден. Пусть он сначала напишет боту.")
        return

    receiver_id = row[0]
    if sender[0] == receiver_id:
        await message.answer("❌ Нельзя отправить деньги себе")
        return

    if sender[3] < amount:
        await message.answer("❌ Недостаточно средств")
        return

    cursor.execute("UPDATE users SET balance = balance - ? WHERE user_id=?", (amount, sender[0]))
    cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (amount, receiver_id))
    cursor.execute(
        "INSERT INTO transfers (sender_id, receiver_id, amount, created_at) VALUES (?, ?, ?, ?)",
        (sender[0], receiver_id, amount, now())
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
