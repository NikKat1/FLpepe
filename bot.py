# -*- coding: utf-8 -*-
import asyncio
import os
import sqlite3
import time
import random
from typing import Optional

from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

# ================= НАСТРОЙКИ =================
BOT_TOKEN = os.getenv("BOT_TOKEN") or "8555749676:AAEpbQjH3a7Hv8R9I5pXI2gVTyUdOtTSNQI"

ENERGY_BASE = 20
DAILY_MIN = 100
DAILY_MAX = 300

PASSIVE_INCOME_PER_FAME = 2     # доход за 1 популярность в день
LEVEL_STEP = 20                # каждые 20 популярности = новый уровень

# ЦЕНЫ МАГАЗИНА (РАЗУМНАЯ ЭКОНОМИКА)
SHOP = {
    "energy_5":   {"title": "⚡ +5 энергии",       "price": 500,  "energy": 5},
    "energy_10":  {"title": "⚡ +10 энергии",      "price": 900,  "energy": 10},
    "fame_10":    {"title": "⭐ +10 популярности", "price": 800,  "fame": 10},
    "fame_25":    {"title": "🌟 +25 популярности", "price": 1800, "fame": 25},
    "role_artist":   {"title": "🎤 Роль Artist",   "price": 2000, "role": "artist"},
    "role_producer": {"title": "🎧 Роль Producer", "price": 2000, "role": "producer"},
    "label":      {"title": "🏷 Купить лейбл",     "price": 5000, "label": True}
}

# ================= ИНИЦИАЛИЗАЦИЯ =================
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# ================= БАЗА =================
DB_DIR = "/data"
DB_PATH = f"{DB_DIR}/flpepe.db"
os.makedirs(DB_DIR, exist_ok=True)

conn = sqlite3.connect(DB_PATH, check_same_thread=False)
cursor = conn.cursor()

# ================= ТАБЛИЦЫ =================
cursor.execute("""
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    name TEXT,
    username TEXT,
    balance INTEGER DEFAULT 100,
    fame INTEGER DEFAULT 0,
    energy INTEGER DEFAULT 20,
    role TEXT DEFAULT 'none',
    label_name TEXT DEFAULT NULL,
    last_daily INTEGER DEFAULT 0,
    last_income INTEGER DEFAULT 0
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS tracks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    beat INTEGER DEFAULT 0,
    vocal INTEGER DEFAULT 0,
    arrange INTEGER DEFAULT 0,
    mix INTEGER DEFAULT 0,
    cover INTEGER DEFAULT 0,
    released INTEGER DEFAULT 0,
    rzt INTEGER DEFAULT 0,
    created_at INTEGER
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS battles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user1 INTEGER,
    user2 INTEGER,
    winner INTEGER,
    created_at INTEGER
)
""")

conn.commit()

# ================= УТИЛИТЫ =================
def now():
    return int(time.time())

def save():
    conn.commit()

def get_name(user: Optional[types.User]):
    if not user:
        return "Без имени"
    return user.full_name if user.full_name else "Без имени"

def get_level(fame: int):
    return fame // LEVEL_STEP + 1

# ================= ПОЛЬЗОВАТЕЛИ =================
def get_user(uid, tg_user: Optional[types.User] = None):
    cursor.execute("SELECT * FROM users WHERE user_id = ?", (uid,))
    user = cursor.fetchone()

    name = get_name(tg_user)
    username = tg_user.username if tg_user and tg_user.username else None

    if not user:
        cursor.execute(
            "INSERT INTO users (user_id, name, username) VALUES (?, ?, ?)",
            (uid, name, username)
        )
        save()
        cursor.execute("SELECT * FROM users WHERE user_id = ?", (uid,))
        return cursor.fetchone()

    updated = False
    if name and user[1] != name:
        cursor.execute("UPDATE users SET name = ? WHERE user_id = ?", (name, uid))
        updated = True
    if username and user[2] != username:
        cursor.execute("UPDATE users SET username = ? WHERE user_id = ?", (username, uid))
        updated = True

    if updated:
        save()
        cursor.execute("SELECT * FROM users WHERE user_id = ?", (uid,))
        return cursor.fetchone()

    return user

# ================= ТРЕКИ =================
def create_new_track(uid):
    cursor.execute("""
        INSERT INTO tracks (user_id, created_at)
        VALUES (?, ?)
    """, (uid, now()))
    save()

def get_current_track(uid):
    cursor.execute("""
        SELECT * FROM tracks
        WHERE user_id=? ORDER BY id DESC LIMIT 1
    """, (uid,))
    track = cursor.fetchone()
    if not track:
        create_new_track(uid)
        cursor.execute("""
            SELECT * FROM tracks
            WHERE user_id=? ORDER BY id DESC LIMIT 1
        """, (uid,))
        return cursor.fetchone()
    return track

# ================= ЗАЩИТА КНОПОК =================
def check_owner(call: types.CallbackQuery):
    try:
        owner_id = int(call.data.split(":")[-1])
        # если нажимает пользователь — проверяем
        if call.from_user and call.from_user.id == owner_id:
            return True
        # если сообщение отправлено от имени чата/канала — разрешаем
        if call.message and call.message.sender_chat:
            return True
        return False
    except:
        return False

# ================= КНОПКИ =================
def main_kb(owner_id: int):
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🎤 Профиль", callback_data=f"profile:{owner_id}"),
            InlineKeyboardButton(text="🎵 Трек", callback_data=f"track:{owner_id}")
        ],
        [
            InlineKeyboardButton(text="⚔ Баттл", callback_data=f"battle:{owner_id}"),
            InlineKeyboardButton(text="🏷 Лейбл", callback_data=f"label:{owner_id}")
        ],
        [
            InlineKeyboardButton(text="🏆 Топ", callback_data=f"top:{owner_id}"),
            InlineKeyboardButton(text="⚡ Энергия", callback_data=f"energy:{owner_id}")
        ],
        [
            InlineKeyboardButton(text="💰 Бонус", callback_data=f"daily:{owner_id}"),
            InlineKeyboardButton(text="📈 Доход", callback_data=f"income:{owner_id}")
        ],
        [
            InlineKeyboardButton(text="🛒 Магазин", callback_data=f"shop:{owner_id}")
        ]
    ])

def back_kb(owner_id: int):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅ Назад", callback_data=f"menu:{owner_id}")]
    ])

def track_kb(owner_id: int):
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🎼 Бит", callback_data=f"beat:{owner_id}"),
            InlineKeyboardButton(text="🎤 Вокал", callback_data=f"vocal:{owner_id}")
        ],
        [
            InlineKeyboardButton(text="🎼 Аранж", callback_data=f"arrange:{owner_id}"),
            InlineKeyboardButton(text="🎚 Микс", callback_data=f"mix:{owner_id}")
        ],
        [
            InlineKeyboardButton(text="🖼 Обложка", callback_data=f"cover:{owner_id}"),
            InlineKeyboardButton(text="🚀 Релиз", callback_data=f"release:{owner_id}")
        ],
        [
            InlineKeyboardButton(text="📜 История релизов", callback_data=f"releases:{owner_id}")
        ],
        [InlineKeyboardButton(text="⬅ Назад", callback_data=f"menu:{owner_id}")]
    ])

def shop_kb(owner_id: int):
    kb = []
    for key, item in SHOP.items():
        kb.append([
            InlineKeyboardButton(
                text=f"{item['title']} — {item['price']} FL$",
                callback_data=f"buy:{key}:{owner_id}"
            )
        ])
    kb.append([InlineKeyboardButton(text="⬅ Назад", callback_data=f"menu:{owner_id}")])
    return InlineKeyboardMarkup(inline_keyboard=kb)

# ================= КОМАНДЫ =================
@dp.message(Command("start"))
async def start(message: types.Message):
    owner_id = message.sender_chat.id if message.sender_chat else message.from_user.id
    get_user(message.from_user.id, message.from_user)
    await message.answer(
        "🎧 *FL ПЕПЕ — Музыкальная экономика*",
        parse_mode="Markdown",
        reply_markup=main_kb(owner_id)
    )

# ================= CALLBACK =================
@dp.callback_query()
async def callbacks(call: types.CallbackQuery):
    if not check_owner(call):
        await call.answer("⛔ Это не твоя кнопка", show_alert=True)
        return

    data = call.data.split(":")
    action = data[0]
    owner_id = int(data[-1])
    uid = call.from_user.id
    u = get_user(uid, call.from_user)

    # Главное меню
    if action == "menu":
        await call.message.edit_text("🎧 Панель", reply_markup=main_kb(owner_id))

    # Профиль
    elif action == "profile":
        level = get_level(u[4])
        await call.message.edit_text(
            f"🎤 *Профиль*\n\n"
            f"👤 {u[1]}\n"
            f"🎮 Уровень: {level}\n"
            f"💰 Баланс: {u[3]} FL$\n"
            f"⭐ Популярность: {u[4]}\n"
            f"⚡ Энергия: {u[5]}/{ENERGY_BASE}\n"
            f"🎭 Роль: {u[6]}\n"
            f"🏷 Лейбл: {u[7] or '—'}",
            parse_mode="Markdown",
            reply_markup=back_kb(owner_id)
        )

    # МАГАЗИН
    elif action == "shop":
        await call.message.edit_text(
            "🛒 *Магазин*\n\nВыбери улучшение:",
            parse_mode="Markdown",
            reply_markup=shop_kb(owner_id)
        )

    # ПОКУПКА
    elif action == "buy":
        item_key = data[1]
        item = SHOP.get(item_key)
        if not item:
            await call.answer("❌ Товар не найден", show_alert=True)
            return

        if u[3] < item["price"]:
            await call.answer("❌ Недостаточно средств", show_alert=True)
            return

        # Списываем деньги
        cursor.execute("UPDATE users SET balance = balance - ? WHERE user_id=?", (item["price"], uid))

        # Эффекты покупки
        if "energy" in item:
            cursor.execute("UPDATE users SET energy = energy + ? WHERE user_id=?", (item["energy"], uid))
        if "fame" in item:
            cursor.execute("UPDATE users SET fame = fame + ? WHERE user_id=?", (item["fame"], uid))
        if "role" in item:
            cursor.execute("UPDATE users SET role = ? WHERE user_id=?", (item["role"], uid))
        if "label" in item:
            # помечаем, что лейбл куплен, но имени пока нет
            cursor.execute("UPDATE users SET label_name = '' WHERE user_id=?", (uid,))

        save()

        await call.answer("✅ Покупка успешна!", show_alert=True)
        await call.message.edit_text(
            "🛒 *Магазин*\n\nПокупка совершена.",
            parse_mode="Markdown",
            reply_markup=shop_kb(owner_id)
        )

    # ЛЕЙБЛ
    elif action == "label":
        if u[7] is None:
            await call.message.edit_text(
                "🏷 *Лейбл*\n\nУ тебя ещё нет лейбла.\nКупи его в магазине.",
                parse_mode="Markdown",
                reply_markup=back_kb(owner_id)
            )
        elif u[7] == "":
            await call.message.edit_text(
                "🏷 *Лейбл куплен!*\n\nТеперь напиши название лейбла в ответ на это сообщение.",
                parse_mode="Markdown",
                reply_markup=back_kb(owner_id)
            )
        else:
            await call.message.edit_text(
                f"🏷 *Твой лейбл*\n\nНазвание: {u[7]}",
                parse_mode="Markdown",
                reply_markup=back_kb(owner_id)
            )

    # ТРЕК
    elif action == "track":
        await call.message.edit_text(
            "🎵 *Создание трека*\n\nБит → Вокал → Аранж → Микс → Обложка → Релиз",
            parse_mode="Markdown",
            reply_markup=track_kb(owner_id)
        )

    # ЭТАПЫ ТРЕКА
    elif action in ["beat", "vocal", "arrange", "mix", "cover"]:
        track = get_current_track(uid)
        stage_index = {"beat": 2, "vocal": 3, "arrange": 4, "mix": 5, "cover": 6}
        idx = stage_index[action]

        if idx > 2 and track[idx - 1] == 0:
            await call.answer("⚠ Сначала предыдущий этап", show_alert=True)
            return

        if track[idx] == 1:
            await call.answer("✅ Уже выполнено", show_alert=True)
            return

        cursor.execute(f"UPDATE tracks SET {action}=1 WHERE id=?", (track[0],))
        save()

        await call.message.edit_text(
            f"✅ Этап *{action.upper()}* завершён!",
            parse_mode="Markdown",
            reply_markup=track_kb(owner_id)
        )

    # РЕЛИЗ
    elif action == "release":
        track = get_current_track(uid)
        if not all([track[2], track[3], track[4], track[5], track[6]]):
            await call.answer("⚠ Пройди все этапы", show_alert=True)
            return

        if track[7] == 1:
            await call.answer("🚀 Уже выпущено", show_alert=True)
            return

        rzt = random.choice([30, 60, 90])
        fame_add = rzt // 3
        money_add = rzt * 10

        cursor.execute("UPDATE tracks SET released=1, rzt=? WHERE id=?", (rzt, track[0]))
        cursor.execute(
            "UPDATE users SET fame = fame + ?, balance = balance + ? WHERE user_id=?",
            (fame_add, money_add, uid)
        )
        save()

        await call.message.edit_text(
            f"🚀 *Релиз трека!*\n\n"
            f"🎧 RZT: *{rzt}*\n"
            f"⭐ Популярность: +{fame_add}\n"
            f"💰 Доход: +{money_add} FL$",
            parse_mode="Markdown",
            reply_markup=back_kb(owner_id)
        )

    # ИСТОРИЯ РЕЛИЗОВ
    elif action == "releases":
        cursor.execute("""
            SELECT rzt, created_at FROM tracks
            WHERE user_id=? AND released=1
            ORDER BY id DESC LIMIT 10
        """, (uid,))
        rows = cursor.fetchall()
        text = "📜 *История релизов*\n\n"
        if not rows:
            text += "Пока нет релизов."
        else:
            for i, (rzt, t) in enumerate(rows, 1):
                text += f"{i}. RZT {rzt} | {time.strftime('%d.%m.%Y', time.localtime(t))}\n"
        await call.message.edit_text(text, parse_mode="Markdown", reply_markup=back_kb(owner_id))

    # БАТТЛ
    elif action == "battle":
        cursor.execute("""
            SELECT user_id, fame FROM users
            WHERE user_id != ?
            ORDER BY RANDOM() LIMIT 1
        """, (uid,))
        enemy = cursor.fetchone()
        if not enemy:
            await call.answer("❌ Нет соперников", show_alert=True)
            return

        enemy_id, enemy_fame = enemy
        cursor.execute("""
            SELECT rzt FROM tracks
            WHERE user_id=? AND released=1
            ORDER BY id DESC LIMIT 1
        """, (uid,))
        my_rzt = cursor.fetchone()
        my_rzt = my_rzt[0] if my_rzt else 0

        my_score = u[4] + my_rzt
        enemy_score = enemy_fame + random.randint(0, 100)

        if my_score >= enemy_score:
            winner = uid
            reward = 500
            cursor.execute("UPDATE users SET balance = balance + ?, fame = fame + 5 WHERE user_id=?", (reward, uid))
            result = "🏆 Ты победил!"
        else:
            winner = enemy_id
            reward = 200
            cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (reward, enemy_id))
            result = "💀 Ты проиграл"

        cursor.execute("""
            INSERT INTO battles (user1, user2, winner, created_at)
            VALUES (?, ?, ?, ?)
        """, (uid, enemy_id, winner, now()))
        save()

        await call.message.edit_text(
            f"⚔ *Баттл треков*\n\n"
            f"{result}\n"
            f"🎧 Твой счёт: {my_score}\n"
            f"🎵 Соперник: {enemy_score}\n"
            f"💰 Награда победителю: {reward} FL$",
            parse_mode="Markdown",
            reply_markup=back_kb(owner_id)
        )

    # ТОП
    elif action == "top":
        cursor.execute("SELECT name, fame, balance FROM users ORDER BY fame DESC LIMIT 10")
        rows = cursor.fetchall()
        text = "🏆 *ТОП АРТИСТОВ*\n\n"
        for i, (name, fame, balance) in enumerate(rows, 1):
            nm = name if name and name.lower() != "none" else "Без имени"
            text += f"{i}. {nm} — ⭐ {fame} | 💰 {balance} FL$\n"
        await call.message.edit_text(text, parse_mode="Markdown", reply_markup=back_kb(owner_id))

    # БОНУС
    elif action == "daily":
        if now() - (u[8] or 0) < 24 * 3600:
            await call.answer("⏳ Бонус уже получен сегодня", show_alert=True)
            return
        reward = random.randint(DAILY_MIN, DAILY_MAX)
        cursor.execute(
            "UPDATE users SET balance = balance + ?, fame = fame + 1, last_daily = ? WHERE user_id = ?",
            (reward, now(), uid)
        )
        save()
        await call.message.edit_text(
            f"🎁 *Ежедневный бонус*\n\n💰 +{reward} FL$\n⭐ +1",
            parse_mode="Markdown",
            reply_markup=back_kb(owner_id)
        )

    # ПАССИВНЫЙ ДОХОД
    elif action == "income":
        if now() - (u[9] or 0) < 24 * 3600:
            await call.answer("⏳ Доход уже получен сегодня", show_alert=True)
            return
        income = u[4] * PASSIVE_INCOME_PER_FAME
        cursor.execute(
            "UPDATE users SET balance = balance + ?, last_income=? WHERE user_id=?",
            (income, now(), uid)
        )
        save()
        await call.message.edit_text(
            f"📈 *Пассивный доход*\n\n💰 +{income} FL$ за популярность",
            parse_mode="Markdown",
            reply_markup=back_kb(owner_id)
        )

    # ЭНЕРГИЯ
    elif action == "energy":
        await call.message.edit_text(
            f"⚡ *Энергия*\n\nТекущая: {u[5]}/{ENERGY_BASE}",
            parse_mode="Markdown",
            reply_markup=back_kb(owner_id)
        )

    await call.answer()

# ================= ОБРАБОТКА ИМЕНИ ЛЕЙБЛА =================
@dp.message()
async def set_label_name(message: types.Message):
    uid = message.from_user.id
    u = get_user(uid, message.from_user)
    if u[7] == "":
        label_name = message.text.strip()
        if len(label_name) < 2:
            await message.answer("❌ Слишком короткое название.")
            return
        cursor.execute("UPDATE users SET label_name=? WHERE user_id=?", (label_name, uid))
        save()
        await message.answer(f"🏷 Лейбл создан: *{label_name}*", parse_mode="Markdown")

# ================= ЗАПУСК =================
async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
