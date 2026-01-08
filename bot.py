import asyncio
import os
import sqlite3
import random
import time

from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

# ================= НАСТРОЙКИ =================
BOT_TOKEN = os.getenv("BOT_TOKEN") or "8555749676:AAEpbQjH3a7Hv8R9I5pXI2gVTyUdOtTSNQI"

ENERGY_BASE = 20
ENERGY_REGEN_SECONDS = 24 * 60 * 60
RELEASE_ENERGY_COST = 3

DAILY_COOLDOWN = 24 * 60 * 60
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

# ================= БАЗА =====================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "flpepe.db")

conn = sqlite3.connect(DB_PATH, check_same_thread=False)
cursor = conn.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    name TEXT,
    balance INTEGER DEFAULT 100,
    fame INTEGER DEFAULT 0,
    last_daily INTEGER DEFAULT 0,
    energy INTEGER DEFAULT 20,
    last_energy INTEGER DEFAULT 0,
    role TEXT DEFAULT 'none',
    label_name TEXT DEFAULT NULL,
    energy_boost INTEGER DEFAULT 0
)
""")

conn.commit()

# ================= УТИЛИТЫ ==================
def now(): return int(time.time())
def save(): conn.commit()

def get_name(user: types.User):
    if not user:
        return "Без имени"
    name = (user.full_name or "").strip()
    return name if name else "Без имени"

def get_user(uid, tg_user=None):
    cursor.execute("SELECT * FROM users WHERE user_id = ?", (uid,))
    user = cursor.fetchone()
    name = get_name(tg_user)

    if not user:
        cursor.execute(
            "INSERT INTO users (user_id, name, last_energy) VALUES (?, ?, ?)",
            (uid, name, now())
        )
        save()
        return get_user(uid, tg_user)

    if name and user[1] != name:
        cursor.execute("UPDATE users SET name = ? WHERE user_id = ?", (name, uid))
        save()

    return user

def energy_max(user):
    return ENERGY_BASE + (user[9] or 0)

# ================= ПРОВЕРКА ВЛАДЕЛЬЦА =================
def check_owner(call: types.CallbackQuery):
    try:
        owner_id = int(call.data.split(":")[-1])
        return call.from_user.id == owner_id
    except:
        return False

# ================= КНОПКИ =================
def main_kb(owner_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton("🎤 Профиль", callback_data=f"profile:{owner_id}"),
         InlineKeyboardButton("🎵 Трек", callback_data=f"track:{owner_id}")],
        [InlineKeyboardButton("🏆 Топ", callback_data=f"top:{owner_id}"),
         InlineKeyboardButton("⚡ Энергия", callback_data=f"energy:{owner_id}")],
        [InlineKeyboardButton("💰 Бонус", callback_data=f"daily:{owner_id}"),
         InlineKeyboardButton("🛒 Магазин", callback_data=f"shop:{owner_id}")]
    ])

def back_kb(owner_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton("⬅ Назад", callback_data=f"menu:{owner_id}")]
    ])

def shop_kb(owner_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(f"⚡ +5 энергии — {SHOP['energy']['price']} FL$", callback_data=f"buy_energy:{owner_id}")],
        [InlineKeyboardButton(f"⚡ +10 энергии — {SHOP['energy_big']['price']} FL$", callback_data=f"buy_energy_big:{owner_id}")],
        [InlineKeyboardButton(f"⭐ +10 популярности — {SHOP['fame']['price']} FL$", callback_data=f"buy_fame:{owner_id}")],
        [InlineKeyboardButton(f"🌟 +25 популярности — {SHOP['fame_big']['price']} FL$", callback_data=f"buy_fame_big:{owner_id}")],
        [InlineKeyboardButton(f"🎤 Роль Artist — {SHOP['artist']['price']} FL$", callback_data=f"buy_artist:{owner_id}")],
        [InlineKeyboardButton(f"🎧 Роль Producer — {SHOP['producer']['price']} FL$", callback_data=f"buy_producer:{owner_id}")],
        [InlineKeyboardButton(f"🏷 Купить лейбл — {SHOP['label']['price']} FL$", callback_data=f"buy_label:{owner_id}")],
        [InlineKeyboardButton("⬅ Назад", callback_data=f"menu:{owner_id}")]
    ])

# ================= КОМАНДЫ =================
@dp.message(Command("start"))
async def start(message: types.Message):
    uid = message.from_user.id
    get_user(uid, message.from_user)
    await message.answer("🎧 *FL ПЕПЕ — Музыкальная экономика*", parse_mode="Markdown", reply_markup=main_kb(uid))

# ================= ОБРАБОТКА КНОПОК =================
@dp.callback_query()
async def callbacks(call: types.CallbackQuery):
    if not check_owner(call):
        await call.answer("⛔ Это меню не для тебя", show_alert=True)
        return

    action, owner_id = call.data.split(":")
    owner_id = int(owner_id)
    user = get_user(owner_id, call.from_user)

    if action == "profile":
        await call.message.edit_text(
            f"🎤 *Профиль*\n\n"
            f"👤 {user[1]}\n"
            f"💰 Баланс: {user[2]} FL$\n"
            f"⭐ Популярность: {user[3]}\n"
            f"⚡ Энергия: {user[5]}/{energy_max(user)}\n"
            f"🎭 Роль: {user[7]}\n"
            f"🏷 Лейбл: {user[8] or '—'}",
            parse_mode="Markdown",
            reply_markup=back_kb(owner_id)
        )

    elif action == "shop":
        await call.message.edit_text("🛒 *Магазин*", parse_mode="Markdown", reply_markup=shop_kb(owner_id))

    elif action == "menu":
        await call.message.edit_text("🎧 Панель", reply_markup=main_kb(owner_id))

    await call.answer()

# ================= ЗАПУСК ==================
async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
