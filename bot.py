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

    elapsed = now() - user[7]
    if elapsed >= ENERGY_REGEN_SECONDS:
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

def check_banned(user_id):
    cursor.execute("SELECT is_banned FROM users WHERE user_id = ?", (user_id,))
    return cursor.fetchone()[0] == 1

async def check_subscribed(user_id):
    try:
        member = await bot.get_chat_member(CHANNEL_USERNAME, user_id)
        return member.status in ["member", "administrator", "creator"]
    except:
        return False

# ================= МЕНЮ ==================
def main_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🎤 Профиль", callback_data="menu_profile"),
            InlineKeyboardButton(text="🎵 Трек", callback_data="menu_track")
        ],
        [
            InlineKeyboardButton(text="⚡ Энергия", callback_data="menu_energy"),
            InlineKeyboardButton(text="🛒 Магазин", callback_data="menu_shop")
        ],
        [
            InlineKeyboardButton(text="🏷 Лейбл", callback_data="menu_label"),
            InlineKeyboardButton(text="🏆 Топ", callback_data="menu_top")
        ]
    ])

def back_btn():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅ Назад", callback_data="menu_main")]
    ])

# ================= START ====================
@dp.message(Command("start"))
async def start(message: types.Message):
    get_user(message.from_user.id, message.from_user)
    if not await check_subscribed(message.from_user.id):
        await message.answer(f"🔒 Подпишись на {CHANNEL_USERNAME} и снова напиши /start")
        return
    await message.answer("🎧 *FL ПЕПЕ*\nОткрой меню: /me", parse_mode="Markdown")

# ================= ГЛАВНОЕ МЕНЮ ====================
@dp.message(Command("me"))
async def me(message: types.Message):
    user = get_user(message.from_user.id, message.from_user)
    regen_energy(message.from_user.id)

    await message.answer(
        f"🎛 *FL ПЕПЕ — Панель управления*\n\n"
        f"👤 {user[1]}\n"
        f"💰 {user[2]} FL$ | ⭐ {user[3]} | ⚡ {user[6]}/{energy_max_for(user)}",
        parse_mode="Markdown",
        reply_markup=main_menu()
    )

# ================= CALLBACK ====================
@dp.callback_query()
async def menu(call: types.CallbackQuery):
    uid = call.from_user.id
    user = get_user(uid)

    if call.data == "menu_main":
        await call.message.edit_text(
            f"🎛 *FL ПЕПЕ — Панель управления*\n\n"
            f"👤 {user[1]}\n"
            f"💰 {user[2]} FL$ | ⭐ {user[3]} | ⚡ {user[6]}/{energy_max_for(user)}",
            parse_mode="Markdown",
            reply_markup=main_menu()
        )

    elif call.data == "menu_profile":
        await call.message.edit_text(
            f"🎤 *Профиль*\n\n"
            f"👤 {user[1]}\n"
            f"💰 Баланс: {user[2]} FL$\n"
            f"⭐ Популярность: {user[3]}\n"
            f"⚡ Энергия: {user[6]}/{energy_max_for(user)}\n"
            f"🎭 Роль: {user[9]}\n"
            f"🏷 Лейбл: {user[10] or '—'}",
            parse_mode="Markdown",
            reply_markup=back_btn()
        )

    elif call.data == "menu_energy":
        regen_energy(uid)
        user = get_user(uid)
        await call.message.edit_text(
            f"⚡ *Энергия*\n\n"
            f"Текущая: {user[6]}/{energy_max_for(user)}\n"
            f"Восстановление: раз в 24 часа",
            parse_mode="Markdown",
            reply_markup=back_btn()
        )

    elif call.data == "menu_shop":
        await call.message.edit_text(
            "🛒 *Магазин*\n\n"
            "🎤 /buy artist — 500 FL$\n"
            "🎧 /buy producer — 1000 FL$\n"
            "👑 /buy label — 3000 FL$\n"
            "⚡ /buy energy — 2000 FL$ (+5 энергии)",
            parse_mode="Markdown",
            reply_markup=back_btn()
        )

    elif call.data == "menu_label":
        await call.message.edit_text(
            f"🏷 *Лейбл*\n\n"
            f"Текущий: {user[10] or '—'}\n\n"
            "Чтобы задать свой:\n"
            "`/label MyLabel`\n"
            "Требуется роль *label*",
            parse_mode="Markdown",
            reply_markup=back_btn()
        )

    elif call.data == "menu_top":
        cursor.execute("SELECT name, fame FROM users ORDER BY fame DESC LIMIT 5")
        rows = cursor.fetchall()
        text = "🏆 *ТОП АРТИСТОВ*\n\n"
        for i, r in enumerate(rows, 1):
            text += f"{i}. {r[0]} — ⭐ {r[1]}\n"
        await call.message.edit_text(text, parse_mode="Markdown", reply_markup=back_btn())

    elif call.data == "menu_track":
        cursor.execute("SELECT stage FROM tracks WHERE user_id = ?", (uid,))
        t = cursor.fetchone()
        stage = t[0] if t else "нет проекта"
        await call.message.edit_text(
            f"🎵 *Создание трека*\n\n"
            f"Текущий этап: *{stage}*\n\n"
            "Последовательность:\n"
            "`/beat → /vocals → /arrange → /mix → /cover → /release`",
            parse_mode="Markdown",
            reply_markup=back_btn()
        )

    await call.answer()

# ================= ЗАПУСК ====================
async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
