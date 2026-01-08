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
ENERGY_REGEN_SECONDS = 24 * 60 * 60
RELEASE_ENERGY_COST = 3

DAILY_COOLDOWN = 24 * 60 * 60
DAILY_MIN = 100
DAILY_MAX = 300

RELEASE_REWARD = {30: 150, 60: 300, 90: 600}

# 🔧 РАЗУМНАЯ ЭКОНОМИКА МАГАЗИНА
# (ориентир: дневной бонус ~100–300, релиз до 600)
SHOP = {
    "energy":      {"name": "⚡ +5 энергии",       "price": 500,  "energy": 5},
    "energy_big":  {"name": "⚡ +10 энергии",      "price": 900,  "energy": 10},
    "fame":        {"name": "⭐ +10 популярности", "price": 800,  "fame": 10},
    "fame_big":    {"name": "🌟 +25 популярности", "price": 1800, "fame": 25},
    "artist":      {"name": "🎤 Роль Artist",      "price": 400,  "role": "artist"},
    "producer":    {"name": "🎧 Роль Producer",    "price": 800,  "role": "producer"},
    "label":       {"name": "🏷 Купить лейбл",      "price": 2500, "role": "label"},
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
def now():
    return int(time.time())

def save():
    conn.commit()

def get_name(user: types.User):
    if user is None:
        return "Без имени"
    name = (user.full_name or "").strip()
    return name if name else "Без имени"

def get_user(uid, tg_user=None):
    cursor.execute("SELECT * FROM users WHERE user_id = ?", (uid,))
    user = cursor.fetchone()

    tg_name = get_name(tg_user)

    if not user:
        cursor.execute(
            "INSERT INTO users (user_id, name, last_energy) VALUES (?, ?, ?)",
            (uid, tg_name, now())
        )
        save()
        return get_user(uid, tg_user)

    db_name = user[1]
    if (not db_name or db_name.lower() == "none") and tg_name:
        cursor.execute("UPDATE users SET name = ? WHERE user_id = ?", (tg_name, uid))
        save()
    elif tg_name and db_name != tg_name:
        cursor.execute("UPDATE users SET name = ? WHERE user_id = ?", (tg_name, uid))
        save()

    return user

def energy_max(user):
    return ENERGY_BASE + (user[9] or 0)

def regen_energy(uid):
    user = get_user(uid)
    if user[5] >= energy_max(user):
        return
    if now() - user[6] >= ENERGY_REGEN_SECONDS:
        cursor.execute(
            "UPDATE users SET energy = ?, last_energy = ? WHERE user_id = ?",
            (energy_max(user), now(), uid)
        )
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
def main_kb(uid):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎤 Профиль", callback_data=f"menu_profile:{uid}"),
         InlineKeyboardButton(text="🎵 Трек", callback_data=f"menu_track:{uid}")],
        [InlineKeyboardButton(text="🏆 Топ", callback_data=f"menu_top:{uid}"),
         InlineKeyboardButton(text="⚡ Энергия", callback_data=f"menu_energy:{uid}")],
        [InlineKeyboardButton(text="💰 Бонус", callback_data=f"menu_daily:{uid}"),
         InlineKeyboardButton(text="🛒 Магазин", callback_data=f"menu_shop:{uid}")]
    ])

def back_kb(uid):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅ Назад", callback_data=f"menu_main:{uid}")]
    ])

# 🛒 КНОПКИ МАГАЗИНА С ЦЕНАМИ
def shop_kb(uid):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"⚡ +5 энергии — {SHOP['energy']['price']} FL$", callback_data=f"shop_energy:{uid}")],
        [InlineKeyboardButton(text=f"⚡ +10 энергии — {SHOP['energy_big']['price']} FL$", callback_data=f"shop_energy_big:{uid}")],
        [InlineKeyboardButton(text=f"⭐ +10 популярности — {SHOP['fame']['price']} FL$", callback_data=f"shop_fame:{uid}")],
        [InlineKeyboardButton(text=f"🌟 +25 популярности — {SHOP['fame_big']['price']} FL$", callback_data=f"shop_fame_big:{uid}")],
        [InlineKeyboardButton(text=f"🎤 Роль Artist — {SHOP['artist']['price']} FL$", callback_data=f"shop_artist:{uid}")],
        [InlineKeyboardButton(text=f"🎧 Роль Producer — {SHOP['producer']['price']} FL$", callback_data=f"shop_producer:{uid}")],
        [InlineKeyboardButton(text=f"🏷 Купить лейбл — {SHOP['label']['price']} FL$", callback_data=f"shop_label:{uid}")],
        [InlineKeyboardButton(text="⬅ Назад", callback_data=f"menu_main:{uid}")]
    ])

def track_kb(uid):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎼 Бит", callback_data=f"track_beat:{uid}"),
         InlineKeyboardButton(text="🎤 Вокал", callback_data=f"track_vocals:{uid}")],
        [InlineKeyboardButton(text="🎼 Аранж", callback_data=f"track_arrange:{uid}"),
         InlineKeyboardButton(text="🎛 Микс", callback_data=f"track_mix:{uid}")],
        [InlineKeyboardButton(text="🖼 Обложка", callback_data=f"track_cover:{uid}"),
         InlineKeyboardButton(text="🚀 Релиз", callback_data=f"track_release:{uid}")],
        [InlineKeyboardButton(text="⬅ Назад", callback_data=f"menu_main:{uid}")]
    ])

# ================= КОМАНДЫ =================
@dp.message(Command("start"))
async def start(message: types.Message):
    uid = message.from_user.id
    get_user(uid, message.from_user)
    await message.answer("🎧 *FL ПЕПЕ — Музыкальная экономика*", parse_mode="Markdown", reply_markup=main_kb(uid))

@dp.message(Command("me"))
async def me(message: types.Message):
    uid = message.from_user.id
    u = get_user(uid, message.from_user)
    regen_energy(uid)
    text = (
        f"🎤 *Профиль*\n\n"
        f"👤 {u[1]}\n"
        f"💰 Баланс: {u[2]} FL$\n"
        f"⭐ Популярность: {u[3]}\n"
        f"⚡ Энергия: {u[5]}/{energy_max(u)}\n"
        f"🎭 Роль: {u[7]}\n"
        f"🏷 Лейбл: {u[8] or '—'}"
    )
    await message.answer(text, parse_mode="Markdown", reply_markup=main_kb(uid))

@dp.message(Command("daily"))
async def daily_cmd(message: types.Message):
    uid = message.from_user.id
    u = get_user(uid, message.from_user)
    if now() - u[4] < DAILY_COOLDOWN:
        await message.answer("⏳ Бонус уже получен сегодня")
        return
    reward = random.randint(DAILY_MIN, DAILY_MAX)
    cursor.execute(
        "UPDATE users SET balance = balance + ?, fame = fame + 1, last_daily = ? WHERE user_id = ?",
        (reward, now(), uid)
    )
    save()
    await message.answer(f"🎁 Бонус: +{reward} FL$, ⭐ +1")

@dp.message(Command("top"))
async def top_cmd(message: types.Message):
    cursor.execute("SELECT name, fame, balance FROM users ORDER BY fame DESC LIMIT 10")
    rows = cursor.fetchall()
    if not rows:
        await message.answer("🏆 Топ пуст")
        return
    text = "🏆 *ТОП АРТИСТОВ*\n\n"
    for i, (name, fame, balance) in enumerate(rows, 1):
        name = name if name and name.lower() != "none" else "Без имени"
        text += f"{i}. {name} — ⭐ {fame} | 💰 {balance} FL$\n"
    await message.answer(text, parse_mode="Markdown")

# ================= ЗАЩИТА КНОПОК =================
def check_owner(call: types.CallbackQuery):
    try:
        _, uid = call.data.split(":")
        return int(uid) == call.from_user.id
    except:
        return False

# ================= МЕНЮ =================
@dp.callback_query(lambda c: c.data.startswith("menu_"))
async def menu(call: types.CallbackQuery):
    if not check_owner(call):
        await call.answer("⛔ Это меню не для тебя", show_alert=True)
        return

    action, uid = call.data.split(":")
    uid = int(uid)
    u = get_user(uid, call.from_user)

    if action == "menu_main":
        await call.message.edit_text("🎧 Панель", reply_markup=main_kb(uid))

    elif action == "menu_profile":
        text = (
            f"🎤 *Профиль*\n\n"
            f"👤 {u[1]}\n"
            f"💰 Баланс: {u[2]} FL$\n"
            f"⭐ Популярность: {u[3]}\n"
            f"⚡ Энергия: {u[5]}/{energy_max(u)}\n"
            f"🎭 Роль: {u[7]}\n"
            f"🏷 Лейбл: {u[8] or '—'}"
        )
        await call.message.edit_text(text, parse_mode="Markdown", reply_markup=back_kb(uid))

    elif action == "menu_shop":
        await call.message.edit_text("🛒 *Магазин*", parse_mode="Markdown", reply_markup=shop_kb(uid))

    elif action == "menu_track":
        cursor.execute("SELECT stage FROM tracks WHERE user_id = ?", (uid,))
        t = cursor.fetchone()
        stage = t[0] if t else "нет проекта"
        await call.message.edit_text(
            f"🎵 *Создание трека*\n\nТекущий этап: *{stage}*",
            parse_mode="Markdown",
            reply_markup=track_kb(uid)
        )

    await call.answer()

# ================= МАГАЗИН =================
@dp.callback_query(lambda c: c.data.startswith("shop_"))
async def shop(call: types.CallbackQuery):
    if not check_owner(call):
        await call.answer("⛔ Это меню не для тебя", show_alert=True)
        return

    key, uid = call.data.split(":")
    key = key.replace("shop_", "")
    uid = int(uid)

    u = get_user(uid, call.from_user)
    item = SHOP[key]

    if u[2] < item["price"]:
        await call.message.edit_text("❌ Недостаточно средств", reply_markup=shop_kb(uid))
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

    u = get_user(uid, call.from_user)
    await call.message.edit_text(
        f"✅ Куплено: {item['name']}\n\n"
        f"💰 Баланс: {u[2]} FL$\n"
        f"⚡ Энергия: {u[5]}/{energy_max(u)}",
        reply_markup=shop_kb(uid)
    )
    await call.answer()

# ================= ТРЕК =================
@dp.callback_query(lambda c: c.data.startswith("track_"))
async def track(call: types.CallbackQuery):
    if not check_owner(call):
        await call.answer("⛔ Это меню не для тебя", show_alert=True)
        return

    action, uid = call.data.split(":")
    uid = int(uid)

    def set_stage(prev, new, ok, fail):
        cursor.execute("SELECT stage FROM tracks WHERE user_id = ?", (uid,))
        t = cursor.fetchone()
        if prev and (not t or t[0] != prev):
            return False, fail
        cursor.execute("INSERT OR REPLACE INTO tracks (user_id, stage) VALUES (?, ?)", (uid, new))
        save()
        return True, ok

    if action == "track_beat":
        cursor.execute("INSERT OR REPLACE INTO tracks (user_id, stage) VALUES (?, 'beat')", (uid,))
        save()
        text = "🎼 Бит создан"

    elif action == "track_vocals":
        _, text = set_stage("beat", "vocals", "🎤 Вокал записан", "❌ Сначала бит")

    elif action == "track_arrange":
        _, text = set_stage("vocals", "arrange", "🎼 Аранж готов", "❌ Сначала вокал")

    elif action == "track_mix":
        _, text = set_stage("arrange", "mix", "🎛 Микс готов", "❌ Сначала аранж")

    elif action == "track_cover":
        _, text = set_stage("mix", "cover", "🖼 Обложка готова", "❌ Сначала микс")

    elif action == "track_release":
        ok, left = spend_energy(uid, RELEASE_ENERGY_COST)
        if not ok:
            await call.message.edit_text(
                f"⚡ Недостаточно энергии: {left}/{energy_max(get_user(uid, call.from_user))}",
                reply_markup=track_kb(uid)
            )
            await call.answer()
            return

        cursor.execute("SELECT stage FROM tracks WHERE user_id = ?", (uid,))
        t = cursor.fetchone()
        if not t or t[0] != "cover":
            await call.message.edit_text("❌ Сначала обложка", reply_markup=track_kb(uid))
            await call.answer()
            return

        rzt = random.choice([30, 60, 90])
        reward = RELEASE_REWARD[rzt]
        cursor.execute("UPDATE tracks SET stage='released', rzt_score=? WHERE user_id=?", (rzt, uid))
        cursor.execute("UPDATE users SET balance = balance + ?, fame = fame + 3 WHERE user_id=?", (reward, uid))
        save()
        await call.message.edit_text(
            f"🚀 *Релиз!*\n\n⭐ RZT: {rzt}\n💰 +{reward} FL$\n⭐ +3",
            parse_mode="Markdown",
            reply_markup=back_kb(uid)
        )
        await call.answer()
        return
    else:
        text = "Неизвестное действие"

    await call.message.edit_text(text, reply_markup=track_kb(uid))
    await call.answer()

# ================= ЗАПУСК ==================
async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
