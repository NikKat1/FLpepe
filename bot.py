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

RELEASE_REWARD = {30: 150, 60: 300, 90: 600}

# Баттлы
BATTLE_REWARD = 200
BATTLE_FAME = 5

# Магазин
SHOP = {
    "energy_plus": {"name": "⚡ +5 энергии (навсегда)", "price": 2000},
    "energy_plus_big": {"name": "⚡ +10 энергии (навсегда)", "price": 3500},
    "fame_boost": {"name": "⭐ +10 популярности", "price": 1500},
    "fame_big": {"name": "🌟 +25 популярности", "price": 3000},
    "artist_role": {"name": "🎤 Роль Artist", "price": 500},
    "producer_role": {"name": "🎧 Роль Producer", "price": 1000},
    "label_role": {"name": "🏷 Купить лейбл (свой бренд)", "price": 3000},
}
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
        [InlineKeyboardButton(text="⚡ +10 энергии (3500 FL$)", callback_data="shop_energy_big")],
        [InlineKeyboardButton(text="⭐ +10 популярности (1500 FL$)", callback_data="shop_fame")],
        [InlineKeyboardButton(text="🌟 +25 популярности (3000 FL$)", callback_data="shop_fame_big")],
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

    # Проверка подписки ТОЛЬКО в личных сообщениях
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

    elif call.data == "menu_profile":
        await call.message.edit_text(
            f"🎤 *Профиль*\n\n"
            f"👤 {user[1]}\n"
            f"💰 Баланс: {user[2]} FL$\n"
            f"⭐ Популярность: {user[3]}\n"
            f"⚡ Энергия: {user[6]}/{energy_max(user)}\n"
            f"🎭 Роль: {user[8]}\n"
            f"🏷 Лейбл: {user[9] or '—'}",
            parse_mode="Markdown",
            reply_markup=back_keyboard()
        )

    elif call.data == "menu_energy":
        regen_energy(uid)
        user = get_user(uid)
        await call.message.edit_text(
            f"⚡ *Энергия*\n\n{user[6]}/{energy_max(user)}\n"
            "Восстановление: 1 раз в сутки",
            parse_mode="Markdown",
            reply_markup=back_keyboard()
        )

    elif call.data == "menu_daily":
        user = get_user(uid)
        if now() - user[5] < DAILY_COOLDOWN:
            left = DAILY_COOLDOWN - (now() - user[5])
            h = left // 3600
            m = (left % 3600) // 60
            await call.message.edit_text(
                f"⏳ Бонус уже получен\n"
                f"Приходи через: {h}ч {m}м",
                parse_mode="Markdown",
                reply_markup=back_keyboard()
            )
        else:
            reward = random.randint(DAILY_MIN, DAILY_MAX)
            cursor.execute(
                "UPDATE users SET balance = balance + ?, fame = fame + 1, last_daily = ? WHERE user_id = ?",
                (reward, now(), uid)
            )
            save()
            await call.message.edit_text(
                f"🎁 *Ежедневный бонус!*\n\n"
                f"💰 +{reward} FL$\n"
                f"⭐ +1 популярности",
                parse_mode="Markdown",
                reply_markup=back_keyboard()
            )

    elif call.data == "menu_top":
        cursor.execute("SELECT name, fame, balance FROM users ORDER BY fame DESC LIMIT 10")
        rows = cursor.fetchall()
        if not rows:
            text = "🏆 *Топ пуст*"
        else:
            text = "🏆 *ТОП АРТИСТОВ*\n\n"
            for i, (name, fame, balance) in enumerate(rows, 1):
                text += f"{i}. {name} — ⭐ {fame} | 💰 {balance} FL$\n"
        await call.message.edit_text(text, parse_mode="Markdown", reply_markup=back_keyboard())

    elif call.data == "menu_track":
        cursor.execute("SELECT stage FROM tracks WHERE user_id = ?", (uid,))
        t = cursor.fetchone()
        stage = t[0] if t else "нет проекта"
        await call.message.edit_text(
            f"🎵 *Создание трека*\n\nТекущий этап: *{stage}*\n\n"
            "Используй кнопки ниже:",
            parse_mode="Markdown",
            reply_markup=track_keyboard()
        )

    elif call.data == "menu_battle":
        await call.message.edit_text(
            "🔥 *Рэп-баттлы*\n\n"
            "Вызови соперника командой:\n"
            "`/battle @username`\n\n"
            "У обоих должен быть релизнутый трек.",
            parse_mode="Markdown",
            reply_markup=back_keyboard()
        )

    elif call.data == "menu_shop":
        await call.message.edit_text(
            "🛒 *Магазин*\n\nВыбери товар:",
            parse_mode="Markdown",
            reply_markup=shop_keyboard()
        )

    # ===== ПОКУПКИ =====
    elif call.data.startswith("shop_"):
        item = call.data.replace("shop_", "")
        if item == "energy":
            price = SHOP["energy_plus"]["price"]
            if user[2] < price:
                text = "❌ Недостаточно средств"
            else:
                cursor.execute(
                    "UPDATE users SET balance = balance - ?, energy_boost = energy_boost + 5 WHERE user_id = ?",
                    (price, uid)
                )
                save()
                text = "⚡ *Покупка успешна!* Максимум энергии +5."
            await call.message.edit_text(text, parse_mode="Markdown", reply_markup=back_keyboard())

        elif item == "energy_big":
            price = SHOP["energy_plus_big"]["price"]
            if user[2] < price:
                text = "❌ Недостаточно средств"
            else:
                cursor.execute(
                    "UPDATE users SET balance = balance - ?, energy_boost = energy_boost + 10 WHERE user_id = ?",
                    (price, uid)
                )
                save()
                text = "⚡ *Покупка успешна!* Максимум энергии +10."
            await call.message.edit_text(text, parse_mode="Markdown", reply_markup=back_keyboard())

        elif item == "fame":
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

        elif item == "fame_big":
            price = SHOP["fame_big"]["price"]
            if user[2] < price:
                text = "❌ Недостаточно средств"
            else:
                cursor.execute(
                    "UPDATE users SET balance = balance - ?, fame = fame + 25 WHERE user_id = ?",
                    (price, uid)
                )
                save()
                text = "🌟 *Покупка успешна!* Популярность +25."
            await call.message.edit_text(text, parse_mode="Markdown", reply_markup=back_keyboard())

        elif item == "artist":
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

        elif item == "producer":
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

        elif item == "label":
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

    # ===== ЭТАПЫ ТРЕКА =====
    elif call.data.startswith("track_"):
        action = call.data.replace("track_", "")

        def set_stage(expected_prev, new_stage, ok_text, fail_text):
            cursor.execute("SELECT stage FROM tracks WHERE user_id = ?", (uid,))
            t = cursor.fetchone()
            if expected_prev and (not t or t[0] != expected_prev):
                return False, fail_text
            cursor.execute(
                "INSERT OR REPLACE INTO tracks (user_id, stage) VALUES (?, ?)",
                (uid, new_stage)
            )
            save()
            return True, ok_text

        if action == "beat":
            cursor.execute(
                "INSERT OR REPLACE INTO tracks (user_id, stage) VALUES (?, ?)",
                (uid, "beat")
            )
            save()
            text = "🎼 *Бит создан!*"

        elif action == "vocals":
            _, text = set_stage("beat", "vocals", "🎤 *Вокал записан!*", "❌ Сначала *Бит*")

        elif action == "arrange":
            _, text = set_stage("vocals", "arrange", "🎼 *Аранжировка готова!*", "❌ Сначала *Вокал*")

        elif action == "mix":
            _, text = set_stage("arrange", "mix", "🎛 *Сведение готово!*", "❌ Сначала *Аранж*")

        elif action == "cover":
            _, text = set_stage("mix", "cover", "🖼 *Обложка готова!*", "❌ Сначала *Микс*")

        elif action == "release":
            ok_energy, left = spend_energy(uid, RELEASE_ENERGY_COST)
            if not ok_energy:
                await call.message.edit_text(
                    f"⚡ Недостаточно энергии: {left}/{energy_max(user)}",
                    parse_mode="Markdown",
                    reply_markup=track_keyboard()
                )
                await call.answer()
                return

            cursor.execute("SELECT stage FROM tracks WHERE user_id = ?", (uid,))
            t = cursor.fetchone()
            if not t or t[0] != "cover":
                await call.message.edit_text(
                    "❌ Перед релизом нужна *Обложка*",
                    parse_mode="Markdown",
                    reply_markup=track_keyboard()
                )
                await call.answer()
                return

            rzt = random.choice([30, 60, 90])
            reward = RELEASE_REWARD[rzt]
            cursor.execute(
                "UPDATE tracks SET stage = ?, rzt_score = ? WHERE user_id = ?",
                ("released", rzt, uid)
            )
            cursor.execute(
                "UPDATE users SET balance = balance + ?, fame = fame + 3 WHERE user_id = ?",
                (reward, uid)
            )
            save()
            await call.message.edit_text(
                f"🚀 *Релиз состоялся!*\n\n"
                f"⭐ Оценка RZT: **{rzt}**\n"
                f"💰 Доход: **+{reward} FL$**\n"
                f"⭐ Популярность: +3",
                parse_mode="Markdown",
                reply_markup=back_keyboard()
            )
            await call.answer()
            return
        else:
            text = "Неизвестное действие"

        await call.message.edit_text(text, parse_mode="Markdown", reply_markup=track_keyboard())

    await call.answer()

# ================= БАТТЛ (КОМАНДА) ====================
@dp.message(Command("battle"))
async def battle(message: types.Message):
    if not message.entities or len(message.entities) == 0:
        await message.answer("Используй: /battle @username")
        return

    opponent_id = message.entities[0].user.id
    challenger_id = message.from_user.id

    if opponent_id == challenger_id:
        await message.answer("❌ Нельзя вызвать себя.")
        return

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

    await message.answer("🔥 Вызов отправлён!")
    await bot.send_message(
        opponent_id,
        "🔥 Тебя вызвали на рэп-баттл!\nПринять?",
        reply_markup=battle_keyboard(challenger_id)
    )

# ================= БАТТЛ (ОТВЕТ) ====================
@dp.callback_query(lambda c: c.data.startswith("battle_"))
async def battle_response(call: types.CallbackQuery):
    data = call.data.split("_")
    action = data[1]
    challenger_id = int(data[2])
    opponent_id = call.from_user.id

    if action == "decline":
        await call.message.edit_text("❌ Ты отказался от баттла.")
        await call.answer()
        return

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
        winner, loser = challenger_id, opponent_id
    else:
        winner, loser = opponent_id, challenger_id

    cursor.execute(
        "UPDATE users SET balance = balance + ?, fame = fame + ? WHERE user_id = ?",
        (BATTLE_REWARD, BATTLE_FAME, winner)
    )
    save()

    await call.message.edit_text("🔥 Баттл завершён!")
    await bot.send_message(
        winner,
        f"🏆 Победа!\n💰 +{BATTLE_REWARD} FL$\n⭐ +{BATTLE_FAME}"
    )
    await bot.send_message(loser, "💀 Поражение. Попробуй ещё раз!")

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
