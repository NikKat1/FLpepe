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

DAILY_COOLDOWN = 24 * 60 * 60

# ⚡ ЭНЕРГИЯ
ENERGY_BASE = 20
ENERGY_REGEN_SECONDS = 24 * 60 * 60

RELEASE_ENERGY_COST = 3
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
    label_name TEXT DEFAULT NULL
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
def now():
    return int(time.time())

def save():
    conn.commit()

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

def regen_energy(user_id):
    user = get_user(user_id)
    if user[6] >= ENERGY_BASE:
        return
    if now() - user[7] >= ENERGY_REGEN_SECONDS:
        cursor.execute(
            "UPDATE users SET energy = ?, last_energy = ? WHERE user_id = ?",
            (ENERGY_BASE, now(), user_id)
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

# ================= КНОПКИ ==================
def profile_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🎵 Трек", callback_data="btn_track"),
            InlineKeyboardButton(text="⚡ Энергия", callback_data="btn_energy")
        ],
        [
            InlineKeyboardButton(text="🔥 Баттл", callback_data="btn_battle"),
            InlineKeyboardButton(text="🏷 Лейбл", callback_data="btn_label")
        ]
    ])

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

    await edit_or_send(
        message,
        "🎧 *FL ПЕПЕ — Музыкальная экономика*\n\n"
        "Команды:\n"
        "/me — профиль\n\n"
        "🎵 Трек:\n"
        "/beat → /vocals → /arrange → /mix → /cover → /release\n\n"
        "🔥 Баттлы:\n"
        "/battle @user\n",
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
        f"⚡ Энергия: {user[6]}/{ENERGY_BASE}\n"
        f"🏷 Лейбл: {user[9] or '—'}",
        keyboard=profile_keyboard()
    )

# ================= КНОПКИ ====================
@dp.callback_query()
async def buttons(call: types.CallbackQuery):
    uid = call.from_user.id

    if call.data == "btn_track":
        await call.message.edit_text(
            "🎵 *Создание трека*\n\n"
            "/beat → /vocals → /arrange → /mix → /cover → /release",
            parse_mode="Markdown",
            reply_markup=profile_keyboard()
        )

    elif call.data == "btn_energy":
        user = get_user(uid)
        await call.message.edit_text(
            f"⚡ *Энергия*\n\n"
            f"{user[6]}/{ENERGY_BASE}\n"
            "Восстановление: 1 раз в сутки",
            parse_mode="Markdown",
            reply_markup=profile_keyboard()
        )

    elif call.data == "btn_battle":
        await call.message.edit_text(
            "🔥 *Рэп-баттлы*\n\n"
            "Пригласи участника:\n"
            "/battle @username\n\n"
            "У обоих должен быть релизнутый трек!",
            parse_mode="Markdown",
            reply_markup=profile_keyboard()
        )

    elif call.data == "btn_label":
        user = get_user(uid)
        await call.message.edit_text(
            f"🏷 *Лейбл*\n\n"
            f"Текущий: {user[9] or '—'}\n\n"
            "Чтобы задать:\n"
            "/label MyLabel",
            parse_mode="Markdown",
            reply_markup=profile_keyboard()
        )

    await call.answer()

# ================= ТРЕК ====================
@dp.message(Command("beat"))
async def beat(message: types.Message):
    cursor.execute(
        "INSERT OR REPLACE INTO tracks (user_id, stage) VALUES (?, ?)",
        (message.from_user.id, "beat")
    )
    save()
    await edit_or_send(message, "🎼 *Бит создан!*\n\nДалее: /vocals")

@dp.message(Command("vocals"))
async def vocals(message: types.Message):
    cursor.execute("SELECT stage FROM tracks WHERE user_id = ?", (message.from_user.id,))
    t = cursor.fetchone()
    if not t or t[0] != "beat":
        await edit_or_send(message, "❌ Сначала /beat")
        return

    cursor.execute("UPDATE tracks SET stage = ? WHERE user_id = ?", ("vocals", message.from_user.id))
    save()
    await edit_or_send(message, "🎤 *Вокал записан!*\n\nДалее: /arrange")

@dp.message(Command("arrange"))
async def arrange(message: types.Message):
    cursor.execute("SELECT stage FROM tracks WHERE user_id = ?", (message.from_user.id,))
    t = cursor.fetchone()
    if not t or t[0] != "vocals":
        await edit_or_send(message, "❌ Сначала /vocals")
        return

    cursor.execute("UPDATE tracks SET stage = ? WHERE user_id = ?", ("arrange", message.from_user.id))
    save()
    await edit_or_send(message, "🎼 *Аранжировка готова!*\n\nДалее: /mix")

@dp.message(Command("mix"))
async def mix(message: types.Message):
    cursor.execute("SELECT stage FROM tracks WHERE user_id = ?", (message.from_user.id,))
    t = cursor.fetchone()
    if not t or t[0] != "arrange":
        await edit_or_send(message, "❌ Сначала /arrange")
        return

    cursor.execute("UPDATE tracks SET stage = ? WHERE user_id = ?", ("mix", message.from_user.id))
    save()
    await edit_or_send(message, "🎛 *Сведение готово!*\n\nДалее: /cover")

@dp.message(Command("cover"))
async def cover(message: types.Message):
    cursor.execute("SELECT stage FROM tracks WHERE user_id = ?", (message.from_user.id,))
    t = cursor.fetchone()
    if not t or t[0] != "mix":
        await edit_or_send(message, "❌ Сначала /mix")
        return

    cursor.execute("UPDATE tracks SET stage = ? WHERE user_id = ?", ("cover", message.from_user.id))
    save()
    await edit_or_send(message, "🖼 *Обложка готова!*\n\nДалее: /release")

@dp.message(Command("release"))
async def release(message: types.Message):
    ok, left = spend_energy(message.from_user.id, RELEASE_ENERGY_COST)
    if not ok:
        await edit_or_send(message, f"⚡ Недостаточно энергии: {left}/{ENERGY_BASE}")
        return

    rzt = random.choice([30, 60, 90])
    cursor.execute(
        "UPDATE tracks SET stage = ?, rzt_score = ? WHERE user_id = ?",
        ("released", rzt, message.from_user.id)
    )
    save()

    await edit_or_send(
        message,
        f"🚀 *Релиз состоялся!*\n\n"
        f"⭐ Оценка от RZT: *{rzt}*\n\n"
        "Команды:\n"
        "/me /battle @user"
    )

# ================= БАТТЛ ====================
@dp.message(Command("battle"))
async def battle(message: types.Message):
    args = message.text.split()
    if len(args) != 2 or not message.entities:
        await message.answer("Используй: /battle @username")
        return

    opponent_id = message.entities[0].user.id
    challenger_id = message.from_user.id

    if opponent_id == challenger_id:
        await message.answer("❌ Нельзя вызвать себя.")
        return

    # Проверка релиза
    cursor.execute("SELECT stage FROM tracks WHERE user_id = ?", (challenger_id,))
    t1 = cursor.fetchone()
    cursor.execute("SELECT stage FROM tracks WHERE user_id = ?", (opponent_id,))
    t2 = cursor.fetchone()

    if not t1 or t1[0] != "released":
        await message.answer("❌ У тебя нет релизнутого трека.")
        return
    if not t2 or t2[0] != "released":
        await message.answer("❌ У соперника нет релизнутого трека.")
        return

    cursor.execute("INSERT INTO battles (challenger, opponent, status) VALUES (?, ?, ?)",
                   (challenger_id, opponent_id, "pending"))
    save()

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🔥 Принять баттл", callback_data=f"battle_accept_{challenger_id}"),
            InlineKeyboardButton(text="❌ Отказаться", callback_data=f"battle_decline_{challenger_id}")
        ]
    ])

    await message.answer("🔥 Ты вызвал участника на рэп-баттл!")
    await bot.send_message(
        opponent_id,
        f"🔥 Тебя вызвали на рэп-баттл!\n\nПринять вызов?",
        reply_markup=kb
    )

@dp.callback_query(lambda c: c.data.startswith("battle_"))
async def battle_response(call: types.CallbackQuery):
    data = call.data.split("_")
    action = data[1]
    challenger_id = int(data[2])
    opponent_id = call.from_user.id

    if action == "decline":
        await call.message.edit_text("❌ Ты отказался от баттла.")
        return

    # Получаем данные
    cursor.execute("SELECT rzt_score FROM tracks WHERE user_id = ?", (challenger_id,))
    rzt1 = cursor.fetchone()[0]
    cursor.execute("SELECT rzt_score FROM tracks WHERE user_id = ?", (opponent_id,))
    rzt2 = cursor.fetchone()[0]

    cursor.execute("SELECT fame FROM users WHERE user_id = ?", (challenger_id,))
    fame1 = cursor.fetchone()[0]
    cursor.execute("SELECT fame FROM users WHERE user_id = ?", (opponent_id,))
    fame2 = cursor.fetchone()[0]

    score1 = rzt1 + fame1 + random.randint(0, 20)
    score2 = rzt2 + fame2 + random.randint(0, 20)

    if score1 > score2:
        winner = challenger_id
        loser = opponent_id
    else:
        winner = opponent_id
        loser = challenger_id

    cursor.execute("UPDATE users SET balance = balance + ?, fame = fame + ? WHERE user_id = ?",
                   (BATTLE_REWARD, BATTLE_FAME, winner))
    save()

    await call.message.edit_text("🔥 Баттл завершён!")
    await bot.send_message(
        winner,
        f"🏆 Ты победил в баттле!\n💰 +{BATTLE_REWARD} FL$\n⭐ +{BATTLE_FAME} популярности"
    )
    await bot.send_message(loser, "💀 Ты проиграл баттл. Попробуй снова!")

# ================= ЗАПУСК ====================
async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
