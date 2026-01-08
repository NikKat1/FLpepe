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
conn = sqlite3.connect("flpepe.db", check_same_thread=False)
cursor = conn.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    name TEXT,
    balance INTEGER DEFAULT 100,
    fame INTEGER DEFAULT 0,
    energy INTEGER DEFAULT 20,
    role TEXT DEFAULT 'none'
)
""")
conn.commit()

# ================= УТИЛИТЫ ==================
def save():
    conn.commit()

def get_name(user: types.User):
    if not user:
        return "Без имени"
    return user.full_name if user.full_name else "Без имени"

def get_user(uid, tg_user=None):
    cursor.execute("SELECT * FROM users WHERE user_id = ?", (uid,))
    user = cursor.fetchone()
    name = get_name(tg_user)

    if not user:
        cursor.execute(
            "INSERT INTO users (user_id, name) VALUES (?, ?)",
            (uid, name)
        )
        save()
        return get_user(uid, tg_user)

    if name and user[1] != name:
        cursor.execute("UPDATE users SET name = ? WHERE user_id = ?", (name, uid))
        save()

    return user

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
            InlineKeyboardButton(text="🛒 Магазин", callback_data=f"shop:{owner_id}")
        ]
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
    uid = message.from_user.id
    user = get_user(uid, message.from_user)

    await message.answer(
        "🎧 *FL ПЕПЕ — Музыкальная экономика*",
        parse_mode="Markdown",
        reply_markup=main_kb(uid)
    )

@dp.message(Command("me"))
async def me(message: types.Message):
    uid = message.from_user.id
    u = get_user(uid, message.from_user)

    await message.answer(
        f"🎤 *Профиль*\n\n"
        f"👤 {u[1]}\n"
        f"💰 Баланс: {u[2]} FL$\n"
        f"⭐ Популярность: {u[3]}\n"
        f"⚡ Энергия: {u[4]}/{ENERGY_BASE}\n"
        f"🎭 Роль: {u[5]}",
        parse_mode="Markdown",
        reply_markup=main_kb(uid)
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

    if action == "profile":
        await call.message.edit_text(
            f"🎤 *Профиль*\n\n"
            f"👤 {u[1]}\n"
            f"💰 Баланс: {u[2]} FL$\n"
            f"⭐ Популярность: {u[3]}\n"
            f"⚡ Энергия: {u[4]}/{ENERGY_BASE}\n"
            f"🎭 Роль: {u[5]}",
            parse_mode="Markdown",
            reply_markup=back_kb(owner_id)
        )

    elif action == "shop":
        await call.message.edit_text(
            "🛒 *Магазин*",
            parse_mode="Markdown",
            reply_markup=shop_kb(owner_id)
        )

    elif action == "menu":
        await call.message.edit_text(
            "🎧 Панель",
            reply_markup=main_kb(owner_id)
        )

    elif action.startswith("buy_"):
        key = action.replace("buy_", "")
        item = SHOP.get(key)

        if not item:
            await call.answer("❌ Товар не найден", show_alert=True)
            return

        if u[2] < item["price"]:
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
            f"💰 Баланс: {u[2]} FL$\n"
            f"⭐ Популярность: {u[3]}\n"
            f"⚡ Энергия: {u[4]}/{ENERGY_BASE}",
            reply_markup=shop_kb(owner_id)
        )

    await call.answer()

# ================= ЗАПУСК =================
async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
