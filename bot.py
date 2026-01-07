import asyncio
import os
import sqlite3
import random
import time

from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

# ================= НАСТРОЙКИ =================
BOT_TOKEN = os.getenv("8555749676:AAEpbQjH3a7Hv8R9I5pXI2gVTyUdOtTSNQI") or "8555749676:AAEpbQjH3a7Hv8R9I5pXI2gVTyUdOtTSNQI"
CHANNEL_USERNAME = "@nikkatfun"
ADMIN_ID = 985545005

DAILY_COOLDOWN = 24 * 60 * 60
ENERGY_MAX = 10
ENERGY_REGEN_SECONDS = 60 * 60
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
conn = sqlite3.connect("flpepe.db", check_same_thread=False)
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

def get_display_name(tg_user: types.User):
    # 👤 Только имя, БЕЗ @
    return tg_user.full_name.strip()

def get_user(user_id, tg_user=None):
    cursor.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
    user = cursor.fetchone()

    name = None
    if tg_user:
        name = get_display_name(tg_user)

    if not user:
        cursor.execute(
            "INSERT INTO users (user_id, name, last_energy) VALUES (?, ?, ?)",
            (user_id, name, now())
        )
        save()
        return get_user(user_id, tg_user)
    else:
        # 🔄 Обновляем имя, если пользователь его изменил
        if name and user[1] != name:
            cursor.execute(
                "UPDATE users SET name = ? WHERE user_id = ?",
                (name, user_id)
            )
            save()
        return user

def update_level(user_id):
    cursor.execute("SELECT fame FROM users WHERE user_id = ?", (user_id,))
    fame = cursor.fetchone()[0]
    level = 1
    if fame >= 50: level = 2
    if fame >= 200: level = 3
    if fame >= 500: level = 4
    if fame >= 1500: level = 5
    cursor.execute("UPDATE users SET level = ? WHERE user_id = ?", (level, user_id))
    save()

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

# ================= START ====================
@dp.message(Command("start"))
async def start(message: types.Message):
    get_user(message.from_user.id, message.from_user)

    if not await check_subscribed(message.from_user.id):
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
        "/beat → /melody → /mix → /release — трек\n"
        "/shop — магазин\n"
        "/buy <artist|producer|label>\n"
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
        f"💰 Баланс: {user[2]} FL$\n"
        f"⭐ Популярность: {user[3]}\n"
        f"🏆 Уровень: {user[4]}\n"
        f"⚡ Энергия: {user[6]}/{ENERGY_MAX}\n"
        f"🎭 Роль: {user[9]}",
        parse_mode="Markdown"
    )

# ================= DAILY ====================
@dp.message(Command("daily"))
async def daily(message: types.Message):
    if check_banned(message.from_user.id): 
        return

    user = get_user(message.from_user.id, message.from_user)

    if now() - user[5] < DAILY_COOLDOWN:
        await message.answer("⏳ Бонус уже получен.")
        return

    base = random.randint(50, 150)
    bonus = 1.1 if user[9] == "label" else 1
    reward = int(base * bonus)

    cursor.execute(
        "UPDATE users SET balance = balance + ?, last_daily = ? WHERE user_id = ?",
        (reward, now(), message.from_user.id)
    )
    save()

    await message.answer(f"🎁 Ты получил {reward} FL$!")

# ================= МАГАЗИН ==================
@dp.message(Command("shop"))
async def shop(message: types.Message):
    await message.answer(
        "🛒 *Магазин FL Пепе*\n\n"
        "🎤 /buy artist — 500 FL$ (донаты +5%)\n"
        "🎧 /buy producer — 1000 FL$ (прослушивания дают больше ⭐)\n"
        "👑 /buy label — 3000 FL$ (daily +10%)",
        parse_mode="Markdown"
    )

@dp.message(Command("buy"))
async def buy(message: types.Message):
    args = message.text.split()
    if len(args) != 2:
        await message.answer("Используй: /buy artist | producer | label")
        return

    item = args[1].lower()
    prices = {"artist": 500, "producer": 1000, "label": 3000}

    if item not in prices:
        await message.answer("❌ Нет такого предмета.")
        return

    user = get_user(message.from_user.id, message.from_user)

    if user[2] < prices[item]:
        await message.answer("❌ Недостаточно средств.")
        return

    cursor.execute(
        "UPDATE users SET balance = balance - ?, role = ? WHERE user_id = ?",
        (prices[item], item, message.from_user.id)
    )
    save()

    await message.answer(f"✅ Ты купил роль: *{item}*", parse_mode="Markdown")

# ================= ТОП ====================
@dp.message(Command("top"))
async def top(message: types.Message):
    cursor.execute("SELECT name, balance, fame FROM users ORDER BY fame DESC LIMIT 5")
    rows = cursor.fetchall()

    text = "🏆 *ТОП АРТИСТОВ*\n\n"
    for i, r in enumerate(rows, start=1):
        text += f"{i}. {r[0]} — ⭐ {r[2]} | 💰 {r[1]}\n"

    await message.answer(text, parse_mode="Markdown")

# ================= ЗАПУСК ====================
async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
