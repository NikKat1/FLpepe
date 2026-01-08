import asyncio
import logging
import sqlite3
import os
from datetime import datetime, timedelta
from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command

TOKEN = os.getenv("TOKEN") or "8555749676:AAEpbQjH3a7Hv8R9I5pXI2gVTyUdOtTSNQI"
DB_PATH = "data/flpepe.db"

logging.basicConfig(level=logging.INFO)

# --- БАЗА ДАННЫХ ---
os.makedirs("data", exist_ok=True)
conn = sqlite3.connect(DB_PATH, check_same_thread=False)
cursor = conn.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    username TEXT,
    name TEXT,
    balance INTEGER DEFAULT 100,
    popularity INTEGER DEFAULT 1,
    energy INTEGER DEFAULT 20,
    max_energy INTEGER DEFAULT 20,
    label TEXT DEFAULT NULL,
    last_bonus TEXT DEFAULT NULL
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS tracks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    step TEXT,
    released INTEGER DEFAULT 0
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS battles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user1 INTEGER,
    user2 INTEGER,
    winner INTEGER
)
""")

conn.commit()

# --- ВСПОМОГАТЕЛЬНЫЕ ---
def get_name(user):
    return user.full_name or user.username or "Без имени"

def get_user(uid, tg_user=None):
    cursor.execute("SELECT * FROM users WHERE user_id=?", (uid,))
    user = cursor.fetchone()
    if not user:
        name = get_name(tg_user) if tg_user else "Без имени"
        username = tg_user.username if tg_user else None
        cursor.execute(
            "INSERT INTO users (user_id, name, username) VALUES (?, ?, ?)",
            (uid, name, username)
        )
        conn.commit()
        return get_user(uid)
    return user

def update_energy(uid, amount):
    cursor.execute("UPDATE users SET energy = energy + ? WHERE user_id=?", (amount, uid))
    conn.commit()

def spend_energy(uid, amount):
    cursor.execute("SELECT energy FROM users WHERE user_id=?", (uid,))
    e = cursor.fetchone()[0]
    if e < amount:
        return False
    cursor.execute("UPDATE users SET energy = energy - ? WHERE user_id=?", (amount, uid))
    conn.commit()
    return True

# --- КНОПКИ ---
def main_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🎤 Профиль", callback_data="profile"),
            InlineKeyboardButton(text="🎵 Трек", callback_data="track")
        ],
        [
            InlineKeyboardButton(text="⚔ Баттл", callback_data="battle"),
            InlineKeyboardButton(text="🏷 Лейбл", callback_data="label")
        ],
        [
            InlineKeyboardButton(text="🏆 Топ", callback_data="top"),
            InlineKeyboardButton(text="⚡ Энергия", callback_data="energy")
        ],
        [
            InlineKeyboardButton(text="💰 Бонус", callback_data="bonus"),
            InlineKeyboardButton(text="📈 Доход", callback_data="income")
        ],
        [
            InlineKeyboardButton(text="🛒 Магазин", callback_data="shop")
        ]
    ])

def back_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅ Назад", callback_data="back")]
    ])

# --- БОТ ---
bot = Bot(TOKEN)
dp = Dispatcher()

# --- START ---
@dp.message(Command("start"))
async def start(message: Message):
    get_user(message.from_user.id, message.from_user)
    await message.answer(
        "🎧 *FL ПЕПЕ — Музыкальная экономика*\n\nВыбирай действие:",
        reply_markup=main_kb(),
        parse_mode="Markdown"
    )

# --- ПРОФИЛЬ ---
@dp.callback_query(F.data == "profile")
async def profile(call: CallbackQuery):
    u = get_user(call.from_user.id, call.from_user)
    text = (
        f"🎤 *Профиль*\n\n"
        f"👤 {u[2]}\n"
        f"💰 Баланс: {u[3]} FL$\n"
        f"⭐ Популярность: {u[4]}\n"
        f"⚡ Энергия: {u[5]}/{u[6]}\n"
        f"🏷 Лейбл: {u[7] if u[7] else '—'}"
    )
    await call.message.edit_text(text, reply_markup=back_kb(), parse_mode="Markdown")

# --- ТРЕК ---
@dp.callback_query(F.data == "track")
async def track_menu(call: CallbackQuery):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🎼 Бит", callback_data="track_beat"),
            InlineKeyboardButton(text="🎤 Вокал", callback_data="track_vocal")
        ],
        [
            InlineKeyboardButton(text="🎹 Аранж", callback_data="track_arrange"),
            InlineKeyboardButton(text="🎛 Микс", callback_data="track_mix")
        ],
        [
            InlineKeyboardButton(text="🖼 Обложка", callback_data="track_cover"),
            InlineKeyboardButton(text="🚀 Релиз", callback_data="track_release")
        ],
        [InlineKeyboardButton(text="⬅ Назад", callback_data="back")]
    ])
    await call.message.edit_text("🎵 *Создание трека*", reply_markup=kb, parse_mode="Markdown")

async def track_step(call: CallbackQuery, step):
    if not spend_energy(call.from_user.id, 1):
        await call.answer("⚡ Недостаточно энергии", show_alert=True)
        return
    cursor.execute("INSERT INTO tracks (user_id, step) VALUES (?, ?)", (call.from_user.id, step))
    conn.commit()
    await call.answer(f"{step} готово!")

@dp.callback_query(F.data.startswith("track_"))
async def handle_track(call: CallbackQuery):
    step = call.data.replace("track_", "")
    if step == "release":
        cursor.execute("UPDATE tracks SET released=1 WHERE user_id=? AND released=0", (call.from_user.id,))
        cursor.execute("UPDATE users SET balance = balance + 100, popularity = popularity + 5 WHERE user_id=?", (call.from_user.id,))
        conn.commit()
        await call.answer("🚀 Релиз успешен! +100 FL$ и +5 популярности", show_alert=True)
    else:
        await track_step(call, step)

# --- БАТТЛ ---
@dp.callback_query(F.data == "battle")
async def battle(call: CallbackQuery):
    await call.message.edit_text(
        "⚔ *Баттл треков*\n\nОтправь: `/battle @username`",
        parse_mode="Markdown",
        reply_markup=back_kb()
    )

@dp.message(F.text.startswith("/battle"))
async def battle_cmd(message: Message):
    parts = message.text.split()
    if len(parts) < 2:
        await message.answer("Используй: /battle @username")
        return
    opponent = parts[1].replace("@", "")
    cursor.execute("SELECT user_id, popularity FROM users WHERE username=?", (opponent,))
    opp = cursor.fetchone()
    if not opp:
        await message.answer("❌ Пользователь не найден в базе")
        return

    u1 = get_user(message.from_user.id, message.from_user)
    u2 = opp
    winner = message.from_user.id if u1[4] >= u2[1] else u2[0]

    cursor.execute("INSERT INTO battles (user1, user2, winner) VALUES (?, ?, ?)", (u1[0], u2[0], winner))
    cursor.execute("UPDATE users SET popularity = popularity + 3 WHERE user_id=?", (winner,))
    conn.commit()

    await message.answer("⚔ Баттл завершён! Победитель получил +3 популярности")

# --- ЛЕЙБЛ ---
@dp.callback_query(F.data == "label")
async def label(call: CallbackQuery):
    u = get_user(call.from_user.id, call.from_user)
    if u[7]:
        await call.message.edit_text(f"🏷 Твой лейбл: *{u[7]}*", parse_mode="Markdown", reply_markup=back_kb())
    else:
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🏷 Купить лейбл (500 FL$)", callback_data="buy_label")],
            [InlineKeyboardButton(text="⬅ Назад", callback_data="back")]
        ])
        await call.message.edit_text("🏷 У тебя ещё нет лейбла", reply_markup=kb)

@dp.callback_query(F.data == "buy_label")
async def buy_label(call: CallbackQuery):
    u = get_user(call.from_user.id, call.from_user)
    if u[3] < 500:
        await call.answer("❌ Недостаточно средств", show_alert=True)
        return
    cursor.execute("UPDATE users SET balance = balance - 500 WHERE user_id=?", (u[0],))
    conn.commit()
    await call.message.edit_text("✍ Напиши название лейбла:")

@dp.message(F.text)
async def set_label(message: Message):
    cursor.execute("SELECT label FROM users WHERE user_id=?", (message.from_user.id,))
    if cursor.fetchone()[0] is None:
        cursor.execute("UPDATE users SET label=? WHERE user_id=?", (message.text, message.from_user.id))
        conn.commit()
        await message.answer(f"🏷 Лейбл *{message.text}* создан!", parse_mode="Markdown")

# --- МАГАЗИН ---
@dp.callback_query(F.data == "shop")
async def shop(call: CallbackQuery):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="⚡ +5 энергии (50 FL$)", callback_data="buy_energy_5"),
            InlineKeyboardButton(text="⭐ +10 популярности (100 FL$)", callback_data="buy_pop_10")
        ],
        [InlineKeyboardButton(text="⬅ Назад", callback_data="back")]
    ])
    await call.message.edit_text("🛒 *Магазин*", reply_markup=kb, parse_mode="Markdown")

@dp.callback_query(F.data == "buy_energy_5")
async def buy_energy(call: CallbackQuery):
    u = get_user(call.from_user.id, call.from_user)
    if u[3] < 50:
        await call.answer("❌ Недостаточно средств", show_alert=True)
        return
    cursor.execute("UPDATE users SET balance = balance - 50, energy = energy + 5 WHERE user_id=?", (u[0],))
    conn.commit()
    await call.answer("⚡ Энергия пополнена!", show_alert=True)

@dp.callback_query(F.data == "buy_pop_10")
async def buy_pop(call: CallbackQuery):
    u = get_user(call.from_user.id, call.from_user)
    if u[3] < 100:
        await call.answer("❌ Недостаточно средств", show_alert=True)
        return
    cursor.execute("UPDATE users SET balance = balance - 100, popularity = popularity + 10 WHERE user_id=?", (u[0],))
    conn.commit()
    await call.answer("⭐ Популярность увеличена!", show_alert=True)

# --- ТОП ---
@dp.callback_query(F.data == "top")
async def top(call: CallbackQuery):
    cursor.execute("SELECT name, popularity FROM users ORDER BY popularity DESC LIMIT 10")
    rows = cursor.fetchall()
    text = "🏆 *Топ артистов:*\n\n"
    for i, r in enumerate(rows, 1):
        text += f"{i}. {r[0]} — ⭐ {r[1]}\n"
    await call.message.edit_text(text, parse_mode="Markdown", reply_markup=back_kb())

# --- БОНУС ---
@dp.callback_query(F.data == "bonus")
async def bonus(call: CallbackQuery):
    u = get_user(call.from_user.id, call.from_user)
    now = datetime.now()
    last = u[8]
    if last:
        last = datetime.fromisoformat(last)
        if now - last < timedelta(days=1):
            await call.answer("⏳ Бонус уже получен сегодня", show_alert=True)
            return
    cursor.execute("UPDATE users SET balance = balance + 100, last_bonus=? WHERE user_id=?", (now.isoformat(), u[0]))
    conn.commit()
    await call.answer("💰 +100 FL$ получено!", show_alert=True)

# --- ЭНЕРГИЯ ---
@dp.callback_query(F.data == "energy")
async def energy(call: CallbackQuery):
    u = get_user(call.from_user.id, call.from_user)
    await call.message.edit_text(
        f"⚡ Энергия: {u[5]}/{u[6]}",
        reply_markup=back_kb()
    )

# --- ДОХОД ---
@dp.callback_query(F.data == "income")
async def income(call: CallbackQuery):
    await call.message.edit_text("📈 Доход формируется с релизов и баттлов", reply_markup=back_kb())

# --- НАЗАД ---
@dp.callback_query(F.data == "back")
async def back(call: CallbackQuery):
    await call.message.edit_text("🎧 *FL ПЕПЕ — Музыкальная экономика*", reply_markup=main_kb(), parse_mode="Markdown")

# --- ЗАПУСК ---
async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
