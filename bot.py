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

ENERGY_BASE = 20
ENERGY_REGEN_SECONDS = 24 * 60 * 60
RELEASE_ENERGY_COST = 3

DAILY_COOLDOWN = 24 * 60 * 60
DAILY_MIN = 100
DAILY_MAX = 300

RELEASE_REWARD = {30: 150, 60: 300, 90: 600}

BATTLE_REWARD = 200
BATTLE_FAME = 5

SHOP = {
    "energy": {"name": "⚡ +5 энергии", "price": 2000, "energy": 5},
    "energy_big": {"name": "⚡ +10 энергии", "price": 3500, "energy": 10},
    "fame": {"name": "⭐ +10 популярности", "price": 1500, "fame": 10},
    "fame_big": {"name": "🌟 +25 популярности", "price": 3000, "fame": 25},
    "artist": {"name": "🎤 Роль Artist", "price": 500, "role": "artist"},
    "producer": {"name": "🎧 Роль Producer", "price": 1000, "role": "producer"},
    "label": {"name": "🏷 Купить лейбл", "price": 3000, "role": "label"},
}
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
    last_daily INTEGER DEFAULT 0,
    energy INTEGER DEFAULT 20,
    last_energy INTEGER DEFAULT 0,
    role TEXT DEFAULT 'none',
    label_name TEXT DEFAULT NULL,
    energy_boost INTEGER DEFAULT 0
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS tracks (
    user_id INTEGER PRIMARY KEY,
    stage TEXT,
    rzt_score INTEGER DEFAULT NULL
)
""")

conn.commit()

# ================= УТИЛИТЫ ==================
def now(): return int(time.time())
def save(): conn.commit()

def get_name(user: types.User):
    return (user.full_name or "User").strip()

def get_user(uid, tg_user=None):
    cursor.execute("SELECT * FROM users WHERE user_id = ?", (uid,))
    user = cursor.fetchone()
    name = get_name(tg_user) if tg_user else None
    if not user:
        cursor.execute("INSERT INTO users (user_id, name, last_energy) VALUES (?, ?, ?)",
                       (uid, name, now()))
        save()
        return get_user(uid, tg_user)
    if name and user[1] != name:
        cursor.execute("UPDATE users SET name = ? WHERE user_id = ?", (name, uid))
        save()
    return user

def energy_max(user):
    return ENERGY_BASE + (user[9] or 0)

def regen_energy(uid):
    user = get_user(uid)
    if user[5] >= energy_max(user): return
    if now() - user[6] >= ENERGY_REGEN_SECONDS:
        cursor.execute("UPDATE users SET energy = ?, last_energy = ? WHERE user_id = ?",
                       (energy_max(user), now(), uid))
        save()

def spend_energy(uid, amount):
    regen_energy(uid)
    cursor.execute("SELECT energy FROM users WHERE user_id = ?", (uid,))
    energy = cursor.fetchone()[0]
    if energy < amount:
        return False, energy
    cursor.execute("UPDATE users SET energy = energy - ? WHERE user_id = ?", (amount, uid))
    save()
    return True, energy - amount

# ================= КНОПКИ ==================
def main_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎤 Профиль", callback_data="menu_profile"),
         InlineKeyboardButton(text="🎵 Трек", callback_data="menu_track")],
        [InlineKeyboardButton(text="🔥 Баттл", callback_data="menu_battle"),
         InlineKeyboardButton(text="🏆 Топ", callback_data="menu_top")],
        [InlineKeyboardButton(text="⚡ Энергия", callback_data="menu_energy"),
         InlineKeyboardButton(text="💰 Бонус", callback_data="menu_daily")],
        [InlineKeyboardButton(text="🛒 Магазин", callback_data="menu_shop")]
    ])

def back_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅ Назад", callback_data="menu_main")]
    ])

def shop_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⚡ +5 энергии", callback_data="shop_energy")],
        [InlineKeyboardButton(text="⚡ +10 энергии", callback_data="shop_energy_big")],
        [InlineKeyboardButton(text="⭐ +10 популярности", callback_data="shop_fame")],
        [InlineKeyboardButton(text="🌟 +25 популярности", callback_data="shop_fame_big")],
        [InlineKeyboardButton(text="🎤 Роль Artist", callback_data="shop_artist")],
        [InlineKeyboardButton(text="🎧 Роль Producer", callback_data="shop_producer")],
        [InlineKeyboardButton(text="🏷 Купить лейбл", callback_data="shop_label")],
        [InlineKeyboardButton(text="⬅ Назад", callback_data="menu_main")]
    ])

# ================= КОМАНДЫ ==================
@dp.message(Command("start"))
async def start(message: types.Message):
    get_user(message.from_user.id, message.from_user)
    await message.answer("🎧 *FL ПЕПЕ — Музыкальная экономика*", parse_mode="Markdown", reply_markup=main_kb())

@dp.message(Command("me"))
async def me(message: types.Message):
    u = get_user(message.from_user.id, message.from_user)
    regen_energy(message.from_user.id)
    await message.answer(
        f"🎤 *Профиль*\n\n"
        f"👤 {u[1]}\n💰 {u[2]} FL$\n⭐ {u[3]}\n⚡ {u[5]}/{energy_max(u)}\n"
        f"🎭 {u[7]}\n🏷 {u[8] or '—'}",
        parse_mode="Markdown", reply_markup=main_kb()
    )

@dp.message(Command("shop"))
async def shop_cmd(message: types.Message):
    await message.answer("🛒 *Магазин*\nВыбери товар:", parse_mode="Markdown", reply_markup=shop_kb())

@dp.message(Command("energy"))
async def energy_cmd(message: types.Message):
    u = get_user(message.from_user.id)
    await message.answer(f"⚡ Энергия: {u[5]}/{energy_max(u)}")

@dp.message(Command("daily"))
async def daily_cmd(message: types.Message):
    uid = message.from_user.id
    u = get_user(uid)
    if now() - u[3] < DAILY_COOLDOWN:
        await message.answer("⏳ Бонус уже получен")
        return
    reward = random.randint(DAILY_MIN, DAILY_MAX)
    cursor.execute("UPDATE users SET balance = balance + ?, fame = fame + 1, last_daily = ? WHERE user_id = ?",
                   (reward, now(), uid))
    save()
    await message.answer(f"🎁 Бонус: +{reward} FL$, ⭐ +1")

# ================= МЕНЮ ==================
@dp.callback_query(lambda c: c.data.startswith("menu_"))
async def menu(call: types.CallbackQuery):
    if call.data == "menu_main":
        await call.message.edit_text("🎧 Панель", reply_markup=main_kb())
    elif call.data == "menu_shop":
        await call.message.edit_text("🛒 Магазин", reply_markup=shop_kb())
    elif call.data == "menu_profile":
        u = get_user(call.from_user.id)
        await call.message.edit_text(f"🎤 {u[1]}\n💰 {u[2]} FL$", reply_markup=back_kb())
    await call.answer()

# ================= МАГАЗИН ==================
@dp.callback_query(lambda c: c.data.startswith("shop_"))
async def shop(call: types.CallbackQuery):
    uid = call.from_user.id
    u = get_user(uid)
    key = call.data.replace("shop_", "")
    item = SHOP[key]

    if u[2] < item["price"]:
        await call.message.edit_text("❌ Недостаточно средств", reply_markup=shop_kb())
        await call.answer()
        return

    cursor.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (item["price"], uid))

    if "energy" in item:
        cursor.execute("UPDATE users SET energy_boost = energy_boost + ? WHERE user_id = ?", (item["energy"], uid))
    if "fame" in item:
        cursor.execute("UPDATE users SET fame = fame + ? WHERE user_id = ?", (item["fame"], uid))
    if "role" in item:
        cursor.execute("UPDATE users SET role = ? WHERE user_id = ?", (item["role"], uid))

    save()

    u = get_user(uid)
    await call.message.edit_text(
        f"✅ Куплено: {item['name']}\n\n"
        f"💰 Баланс: {u[2]} FL$\n"
        f"⚡ Энергия: {u[5]}/{energy_max(u)}",
        reply_markup=shop_kb()
    )
    await call.answer()

# ================= ЗАПУСК ==================
async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
