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

# Энергия
ENERGY_BASE = 20
ENERGY_REGEN_SECONDS = 24 * 60 * 60
RELEASE_ENERGY_COST = 3

# Экономика
DAILY_COOLDOWN = 24 * 60 * 60
DAILY_MIN = 100
DAILY_MAX = 300

RELEASE_REWARD = {
    30: 150,
    60: 300,
    90: 600
}

# Магазин
SHOP = {
    "energy_plus": {"name": "⚡ +5 энергии (навсегда)", "price": 2000},
    "fame_boost": {"name": "⭐ +10 популярности", "price": 1500},
    "artist_role": {"name": "🎤 Роль Artist", "price": 500},
    "producer_role": {"name": "🎧 Роль Producer", "price": 1000},
    "label_role": {"name": "🏷 Лейбл (свой бренд)", "price": 3000},
}

# Баттлы
BATTLE_REWARD = 200
BATTLE_FAME = 5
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

cursor.execute("""
CREATE TABLE IF NOT EXISTS battles (
    challenger INTEGER,
    opponent INTEGER,
    status TEXT
)
""")

conn.commit()

# ================= УТИЛИТЫ ==================
def now(): return int(time.time())
def save(): conn.commit()

def get_name(user: types.User):
    return (user.full_name or "User").strip()

def get_user(user_id, tg_user=None):
    cursor.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
    user = cursor.fetchone()
    name = get_name(tg_user) if tg_user else None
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

def energy_max(user):
    return ENERGY_BASE + (user[10] or 0)

def regen_energy(user_id):
    user = get_user(user_id)
    if user[6] >= energy_max(user): return
    if now() - user[7] >= ENERGY_REGEN_SECONDS:
        cursor.execute(
            "UPDATE users SET energy = ?, last_energy = ? WHERE user_id = ?",
            (energy_max(user), now(), user_id)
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

# ============ ХРАНЕНИЕ ПОСЛЕДНЕГО СООБЩЕНИЯ ============
last_message = {}

async def edit_or_send(message: types.Message, text: str, keyboard=None):
    uid = message.from_user.id
    if uid in last_message:
        try:
            await last_message[uid].edit_text(text, parse_mode="Markdown", reply_markup=keyboard)
            return
        except:
            pass
    sent = await message.answer(text, parse_mode="Markdown", reply_markup=keyboard)
    last_message[uid] = sent

# ================= КНОПКИ ==================
def main_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🎤 Профиль", callback_data="menu_profile"),
            InlineKeyboardButton(text="🎵 Трек", callback_data="menu_track")
        ],
        [
            InlineKeyboardButton(text="🔥 Баттл", callback_data="menu_battle"),
            InlineKeyboardButton(text="🏆 Топ", callback_data="menu_top")
        ],
        [
            InlineKeyboardButton(text="⚡ Энергия", callback_data="menu_energy"),
            InlineKeyboardButton(text="💰 Бонус", callback_data="menu_daily")
        ],
        [
            InlineKeyboardButton(text="🛒 Магазин", callback_data="menu_shop")
        ]
    ])

def back_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅ Назад", callback_data="menu_main")]
    ])

def track_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🎼 Бит", callback_data="track_beat"),
            InlineKeyboardButton(text="🎤 Вокал", callback_data="track_vocals")
        ],
        [
            InlineKeyboardButton(text="🎼 Аранж", callback_data="track_arrange"),
            InlineKeyboardButton(text="🎛 Микс", callback_data="track_mix")
        ],
        [
            InlineKeyboardButton(text="🖼 Обложка", callback_data="track_cover"),
            InlineKeyboardButton(text="🚀 Релиз", callback_data="track_release")
        ],
        [InlineKeyboardButton(text="⬅ Назад", callback_data="menu_main")]
    ])

def shop_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⚡ +5 энергии (2000 FL$)", callback_data="shop_energy")],
        [InlineKeyboardButton(text="⭐ +10 популярности (1500 FL$)", callback_data="shop_fame")],
        [InlineKeyboardButton(text="🎤 Роль Artist (500 FL$)", callback_data="shop_artist")],
        [InlineKeyboardButton(text="🎧 Роль Producer (1000 FL$)", callback_data="shop_producer")],
        [InlineKeyboardButton(text="🏷 Купить лейбл (3000 FL$)", callback_data="shop_label")],
        [InlineKeyboardButton(text="⬅ Назад", callback_data="menu_main")]
    ])

def battle_keyboard(challenger_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🔥 Принять", callback_data=f"battle_accept_{challenger_id}"),
            InlineKeyboardButton(text="❌ Отказаться", callback_data=f"battle_decline_{challenger_id}")
        ]
    ])

# ================= START ====================
@dp.message(Command("start"))
async def start(message: types.Message):
    get_user(message.from_user.id, message.from_user)

    # Подписка проверяется ТОЛЬКО в личных сообщениях
    if message.chat.type == "private":
        if not await check_subscribed(message.from_user.id):
            await message.answer(
                f"🔒 Подпишись на {CHANNEL_USERNAME}\n"
                "После подписки напиши /start ещё раз."
            )
            return

    await edit_or_send(
        message,
        "🎧 *FL ПЕПЕ — Музыкальная экономика*\n\n"
        "Открой панель ниже 👇",
        keyboard=main_keyboard()
    )

# ================= ПРОФИЛЬ ====================
@dp.message(Command("me"))
async def me(message: types.Message):
    user = get_user(message.from_user.id, message.from_user)
    regen_energy(message.from_user.id)
    await edit_or_send(
        message,
        f"🎤 *Профиль*\n\n"
        f"👤 {user[1]}\n"
        f"💰 Баланс: {user[2]} FL$\n"
        f"⭐ Популярность: {user[3]}\n"
        f"⚡ Энергия: {user[6]}/{energy_max(user)}\n"
        f"🎭 Роль: {user[8]}\n"
        f"🏷 Лейбл: {user[9] or '—'}",
        keyboard=main_keyboard()
    )

# ================= CALLBACK МЕНЮ ====================
@dp.callback_query()
async def menu(call: types.CallbackQuery):
    uid = call.from_user.id
    user = get_user(uid)

    if call.data == "menu_main":
        await call.message.edit_text(
            "🎧 *FL ПЕПЕ — Панель*\nВыбери раздел:",
            parse_mode="Markdown",
            reply_markup=main_keyboard()
        )

    elif call.data == "menu_shop":
        await call.message.edit_text(
            "🛒 *Магазин*\n\nВыбери товар:",
            parse_mode="Markdown",
            reply_markup=shop_keyboard()
        )

    elif call.data == "shop_energy":
        price = SHOP["energy_plus"]["price"]
        if user[2] < price:
            text = "❌ Недостаточно средств"
        else:
            cursor.execute(
                "UPDATE users SET balance = balance - ?, energy_boost = energy_boost + 5 WHERE user_id = ?",
                (price, uid)
            )
            save()
            text = "⚡ *Покупка успешна!* Максимум энергии увеличен."
        await call.message.edit_text(text, parse_mode="Markdown", reply_markup=back_keyboard())

    elif call.data == "shop_fame":
        price = SHOP["fame_boost"]["price"]
        if user[2] < price:
            text = "❌ Недостаточно средств"
        else:
            cursor.execute(
                "UPDATE users SET balance = balance - ?, fame = fame + 10 WHERE user_id = ?",
                (price, uid)
            )
            save()
            text = "⭐ *Покупка успешна!* Популярность +10."
        await call.message.edit_text(text, parse_mode="Markdown", reply_markup=back_keyboard())

    elif call.data == "shop_artist":
        price = SHOP["artist_role"]["price"]
        if user[2] < price:
            text = "❌ Недостаточно средств"
        else:
            cursor.execute(
                "UPDATE users SET balance = balance - ?, role = 'artist' WHERE user_id = ?",
                (price, uid)
            )
            save()
            text = "🎤 *Теперь ты Artist!*"
        await call.message.edit_text(text, parse_mode="Markdown", reply_markup=back_keyboard())

    elif call.data == "shop_producer":
        price = SHOP["producer_role"]["price"]
        if user[2] < price:
            text = "❌ Недостаточно средств"
        else:
            cursor.execute(
                "UPDATE users SET balance = balance - ?, role = 'producer' WHERE user_id = ?",
                (price, uid)
            )
            save()
            text = "🎧 *Теперь ты Producer!*"
        await call.message.edit_text(text, parse_mode="Markdown", reply_markup=back_keyboard())

    elif call.data == "shop_label":
        price = SHOP["label_role"]["price"]
        if user[2] < price:
            await call.message.edit_text(
                "❌ Недостаточно средств",
                parse_mode="Markdown",
                reply_markup=back_keyboard()
            )
        else:
            cursor.execute(
                "UPDATE users SET balance = balance - ?, role = 'label' WHERE user_id = ?",
                (price, uid)
            )
            save()
            await call.message.edit_text(
                "🏷 *Лейбл куплен!*\n\nТеперь напиши:\n`/label Название`",
                parse_mode="Markdown",
                reply_markup=back_keyboard()
            )

    await call.answer()

# ================= КОМАНДА ДЛЯ ИМЕНИ ЛЕЙБЛА ====================
@dp.message(Command("label"))
async def set_label(message: types.Message):
    user = get_user(message.from_user.id, message.from_user)
    if user[8] != "label":
        await message.answer("❌ У тебя нет лейбла. Купи его в магазине.")
        return

    args = message.text.split(maxsplit=1)
    if len(args) < 2:
        await message.answer("✏ Используй: /label НазваниеЛейбла")
        return

    label_name = args[1][:30]
    cursor.execute(
        "UPDATE users SET label_name = ? WHERE user_id = ?",
        (label_name, message.from_user.id)
    )
    save()

    await message.answer(f"🏷 Лейбл успешно назван: *{label_name}*", parse_mode="Markdown")

# ================= ЗАПУСК ====================
async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
