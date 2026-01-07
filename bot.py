import asyncio
import os
import sqlite3
import random
import time
from contextlib import suppress

from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

# ================= НАСТРОЙКИ =================
BOT_TOKEN = os.getenv("BOT_API_TOKEN")
if not BOT_TOKEN:
    raise RuntimeError("❌ Не задан BOT_API_TOKEN в BotHost")

CHANNEL_USERNAME = "@nikkatfun"
ADMIN_ID = 985545005
VISUAL_LABEL = "SMUSIF"

DAILY_COOLDOWN = 24 * 60 * 60
ENERGY_MAX = 10
ENERGY_REGEN_SECONDS = 60 * 60
LISTEN_ENERGY_COST = 1
RELEASE_ENERGY_COST = 3
DONATE_COST = 10
# ============================================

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
    energy INTEGER DEFAULT 10,
    last_energy INTEGER DEFAULT 0,
    is_banned INTEGER DEFAULT 0,
    role TEXT DEFAULT 'none'
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS tracks (
    user_id INTEGER PRIMARY KEY,
    stage TEXT,
    listens INTEGER DEFAULT 0
)
""")

conn.commit()

# ================= УТИЛИТЫ ==================
def now():
    return int(time.time())

def save():
    conn.commit()

def is_private(message: types.Message):
    return message.chat.type == "private"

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

def regen_energy(user_id):
    user = get_user(user_id)
    energy, last = user[6], user[7]
    if energy >= ENERGY_MAX:
        return
    elapsed = now() - last
    gained = elapsed // ENERGY_REGEN_SECONDS
    if gained > 0:
        new_energy = min(ENERGY_MAX, energy + gained)
        cursor.execute(
            "UPDATE users SET energy = ?, last_energy = ? WHERE user_id = ?",
            (new_energy, now(), user_id)
        )
        save()

def spend_energy(user_id, amount):
    regen_energy(user_id)
    cursor.execute("SELECT energy FROM users WHERE user_id = ?", (user_id,))
    energy = cursor.fetchone()[0]
    if energy < amount:
        return False
    cursor.execute("UPDATE users SET energy = energy - ? WHERE user_id = ?", (amount, user_id))
    save()
    return True

def check_banned(user_id):
    cursor.execute("SELECT is_banned FROM users WHERE user_id = ?", (user_id,))
    return cursor.fetchone()[0] == 1

async def check_subscribed(user_id):
    try:
        member = await bot.get_chat_member(CHANNEL_USERNAME, user_id)
        return member.status in ["member", "administrator", "creator"]
    except:
        return False

# ================= ГАРАНТ СОХРАНЕНИЯ =================
@dp.message()
async def ensure_user(message: types.Message):
    get_user(message.from_user.id, message.from_user)

# ================= START ====================
@dp.message(Command("start"))
async def start(message: types.Message):
    get_user(message.from_user.id, message.from_user)

    if is_private(message) and not await check_subscribed(message.from_user.id):
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="✅ Подписаться", url=f"https://t.me/{CHANNEL_USERNAME.strip('@')}")],
                [InlineKeyboardButton(text="🔁 Проверить", callback_data="check_sub")]
            ]
        )
        await message.answer(
            "🔒 Для использования бота подпишись на канал:\n"
            f"{CHANNEL_USERNAME}\n\n"
            "После подписки нажми «Проверить».",
            reply_markup=kb
        )
        return

    await message.answer(
        "🎧 *FL ПЕПЕ — Музыкальная экономика*\n\n"
        "/me — профиль\n"
        "/daily — бонус\n"
        "/beat → /melody → /mix → /release\n"
        "/shop — магазин\n"
        "/top — топ\n",
        parse_mode="Markdown"
    )

@dp.callback_query(lambda c: c.data == "check_sub")
async def check_sub(call: types.CallbackQuery):
    if await check_subscribed(call.from_user.id):
        await call.message.edit_text("✅ Подписка подтверждена! Напиши /start")
    else:
        await call.answer("❌ Ты ещё не подписан.", show_alert=True)

# ================= ПРОФИЛЬ ==================
@dp.message(Command("me"))
async def me(message: types.Message):
    if check_banned(message.from_user.id):
        return
    user = get_user(message.from_user.id, message.from_user)
    regen_energy(message.from_user.id)

    await message.answer(
        f"🎤 *Профиль*\n\n"
        f"👤 {user[1]}\n"
        f"🏷 Лейбл: *{VISUAL_LABEL}*\n"
        f"💰 Баланс: {user[2]} FL$\n"
        f"⭐ Популярность: {user[3]}\n"
        f"⚡ Энергия: {user[6]}/{ENERGY_MAX}",
        parse_mode="Markdown"
    )

# ================= ЗАПУСК ====================
async def main():
    try:
        await dp.start_polling(bot)
    finally:
        with suppress(Exception):
            await bot.session.close()
        with suppress(Exception):
            conn.close()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        print("🛑 Bot stopped")
