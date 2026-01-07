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
CHANNEL_USERNAME = "@nikkatfun"
ADMIN_ID = 985545005

DAILY_COOLDOWN = 24 * 60 * 60

# ⚡ ЭНЕРГИЯ
ENERGY_BASE = 20
ENERGY_REGEN_SECONDS = 24 * 60 * 60  # восстановление раз в сутки

LISTEN_ENERGY_COST = 1
RELEASE_ENERGY_COST = 3
DONATE_COST = 10
PAY_MIN = 1
# ============================================

if not BOT_TOKEN or "ВСТАВЬ_СЮДА" in BOT_TOKEN:
    raise RuntimeError("❌ Не задан BOT_TOKEN")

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
    level INTEGER DEFAULT 1,
    last_daily INTEGER DEFAULT 0,
    energy INTEGER DEFAULT 20,
    last_energy INTEGER DEFAULT 0,
    is_banned INTEGER DEFAULT 0,
    role TEXT DEFAULT 'none',
    label_name TEXT DEFAULT NULL,
    energy_boost INTEGER DEFAULT 0
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS tracks (
    user_id INTEGER PRIMARY KEY,
    stage TEXT,
    listens INTEGER DEFAULT 0,
    rzt_score INTEGER DEFAULT NULL
)
""")
conn.commit()

# ================= УТИЛИТЫ ==================
def now():
    return int(time.time())

def save():
    conn.commit()

def get_display_name(tg_user: types.User):
    return (tg_user.full_name or "User").strip()

def get_user(user_id, tg_user=None):
    cursor.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
    user = cursor.fetchone()
    name = get_display_name(tg_user) if tg_user else None

    if not user:
        cursor.execute(
            "INSERT INTO users (user_id, name, last_energy) VALUES (?, ?, ?)",
            (user_id, name, now())
        )
        save()
        return get_user(user_id, tg_user)
    else:
        if name and user[1] != name:
            cursor.execute("UPDATE users SET name = ? WHERE user_id = ?", (name, user_id))
            save()
        return user

def energy_max_for(user):
    boost = user[11] or 0
    role_bonus = 5 if user[9] == "label" else 0
    return ENERGY_BASE + boost + role_bonus

def regen_energy(user_id):
    user = get_user(user_id)
    max_e = energy_max_for(user)
    if user[6] >= max_e:
        return
    if now() - user[7] >= ENERGY_REGEN_SECONDS:
        cursor.execute(
            "UPDATE users SET energy = ?, last_energy = ? WHERE user_id = ?",
            (max_e, now(), user_id)
        )
        save()

def spend_energy(user_id, amount):
    regen_energy(user_id)
    cursor.execute("SELECT energy FROM users WHERE user_id = ?", (user_id,))
    energy = cursor.fetchone()[0]
    if energy < amount:
        return False, energy
    cursor.execute("UPDATE users SET energy = energy - ? WHERE user_id = ?", (amount, user_id))
    save()
    return True, energy - amount

async def check_subscribed(user_id):
    try:
        m = await bot.get_chat_member(CHANNEL_USERNAME, user_id)
        return m.status in ["member", "administrator", "creator"]
    except:
        return False

# ================= КНОПКИ (БЕЗ МЕНЮ) =================
def profile_buttons():
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🎵 Трек", callback_data="btn_track"),
            InlineKeyboardButton(text="⚡ Энергия", callback_data="btn_energy")
        ],
        [
            InlineKeyboardButton(text="🛒 Магазин", callback_data="btn_shop"),
            InlineKeyboardButton(text="🏷 Лейбл", callback_data="btn_label")
        ]
    ])

# ================= START ====================
@dp.message(Command("start"))
async def start(message: types.Message):
    get_user(message.from_user.id, message.from_user)
    if not await check_subscribed(message.from_user.id):
        await message.answer(
            f"🔒 Подпишись на {CHANNEL_USERNAME}\n"
            "После подписки напиши /start ещё раз."
        )
        return

    await message.answer(
        "🎧 *FL ПЕПЕ — Музыкальная экономика*\n\n"
        "/me — профиль\n"
        "/daily — бонус\n"
        "/energy — энергия\n\n"
        "🎵 Трек:\n"
        "/beat → /vocals → /arrange → /mix → /cover → /release\n\n"
        "/shop — магазин\n"
        "/label — лейбл\n",
        parse_mode="Markdown"
    )

# ================= ПРОФИЛЬ ====================
@dp.message(Command("me"))
async def me(message: types.Message):
    user = get_user(message.from_user.id, message.from_user)
    regen_energy(message.from_user.id)

    await message.answer(
        f"🎤 *Профиль*\n\n"
        f"👤 {user[1]}\n"
        f"💰 Баланс: {user[2]} FL$\n"
        f"⭐ Популярность: {user[3]}\n"
        f"⚡ Энергия: {user[6]}/{energy_max_for(user)}\n"
        f"🎭 Роль: {user[9]}\n"
        f"🏷 Лейбл: {user[10] or '—'}",
        parse_mode="Markdown",
        reply_markup=profile_buttons()
    )

# ================= КНОПКИ ====================
@dp.callback_query()
async def buttons(call: types.CallbackQuery):
    if call.data == "btn_track":
        await call.message.answer(
            "🎵 *Создание трека*\n\n"
            "/beat → /vocals → /arrange → /mix → /cover → /release",
            parse_mode="Markdown"
        )

    elif call.data == "btn_energy":
        user = get_user(call.from_user.id)
        await call.message.answer(
            f"⚡ Энергия: {user[6]}/{energy_max_for(user)}\n"
            "Восстановление: 1 раз в сутки"
        )

    elif call.data == "btn_shop":
        await call.message.answer(
            "🛒 *Магазин*\n\n"
            "🎤 /buy artist — 500 FL$\n"
            "🎧 /buy producer — 1000 FL$\n"
            "👑 /buy label — 3000 FL$\n"
            "⚡ /buy energy — 2000 FL$ (+5 энергии)",
            parse_mode="Markdown"
        )

    elif call.data == "btn_label":
        user = get_user(call.from_user.id)
        await call.message.answer(
            f"🏷 Текущий лейбл: {user[10] or '—'}\n\n"
            "Чтобы задать свой:\n"
            "/label MyLabel\n"
            "Нужна роль label"
        )

    await call.answer()

# ================= ЗАПУСК ====================
async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
