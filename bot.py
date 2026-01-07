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
# В BotHost используется переменная BOT_API_TOKEN
BOT_TOKEN = os.getenv("BOT_API_TOKEN")

if not BOT_TOKEN:
    raise RuntimeError("❌ Не задан BOT_API_TOKEN в переменных окружения")

CHANNEL_USERNAME = "@nikkatfun"
ADMIN_ID = 985545005

# ВИЗУАЛЬНЫЙ ЛЕЙБЛ ДЛЯ ВСЕХ
VISUAL_LABEL = "SMUSIF"

DAILY_COOLDOWN = 24 * 60 * 60
ENERGY_MAX = 10
ENERGY_REGEN_SECONDS = 60 * 60
LISTEN_ENERGY_COST = 1
RELEASE_ENERGY_COST = 3
DONATE_COST = 10
PAY_MIN = 1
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
        if name and user[1] != name:
            cursor.execute("UPDATE users SET name = ? WHERE user_id = ?", (name, user_id))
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
        "/beat → /melody → /mix → /release — создать трек\n"
        "/pay @user 100 — перевод\n"
        "/shop — магазин\n"
        "/buy <artist|producer|label>\n"
        "/top — топ\n"
        "/energy — энергия\n",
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
        f"🏆 Уровень: {user[4]}\n"
        f"⚡ Энергия: {user[6]}/{ENERGY_MAX}\n"
        f"🎭 Роль: {user[9]}",
        parse_mode="Markdown"
    )

@dp.message(Command("energy"))
async def energy(message: types.Message):
    regen_energy(message.from_user.id)
    user = get_user(message.from_user.id)
    await message.answer(f"⚡ Энергия: {user[6]}/{ENERGY_MAX}")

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

# =============== СОЗДАНИЕ ТРЕКА ==============
@dp.message(Command("beat"))
async def beat(message: types.Message):
    if check_banned(message.from_user.id): return
    if is_private(message) and not await check_subscribed(message.from_user.id):
        await start(message); return

    cursor.execute("INSERT OR REPLACE INTO tracks (user_id, stage) VALUES (?, ?)",
                   (message.from_user.id, "beat"))
    save()
    await message.answer("🎼 Бит создан! Далее: /melody")

@dp.message(Command("melody"))
async def melody(message: types.Message):
    if check_banned(message.from_user.id): return
    cursor.execute("SELECT stage FROM tracks WHERE user_id = ?", (message.from_user.id,))
    t = cursor.fetchone()
    if not t or t[0] != "beat":
        await message.answer("❌ Сначала: /beat"); return

    cursor.execute("UPDATE tracks SET stage = ? WHERE user_id = ?", ("melody", message.from_user.id))
    save()
    await message.answer("🎹 Мелодия добавлена! Далее: /mix")

@dp.message(Command("mix"))
async def mix(message: types.Message):
    if check_banned(message.from_user.id): return
    cursor.execute("SELECT stage FROM tracks WHERE user_id = ?", (message.from_user.id,))
    t = cursor.fetchone()
    if not t or t[0] != "melody":
        await message.answer("❌ Сначала: /melody"); return

    cursor.execute("UPDATE tracks SET stage = ? WHERE user_id = ?", ("mix", message.from_user.id))
    save()
    await message.answer("🎛 Трек сведён! Готов к релизу: /release")

# ================== РЕЛИЗ ====================
@dp.message(Command("release"))
async def release(message: types.Message):
    if check_banned(message.from_user.id): return
    if is_private(message) and not await check_subscribed(message.from_user.id):
        await start(message); return

    ok, left = spend_energy(message.from_user.id, RELEASE_ENERGY_COST)
    if not ok:
        await message.answer(f"⚡ Недостаточно энергии. Осталось: {left}/{ENERGY_MAX}"); return

    cursor.execute("SELECT stage FROM tracks WHERE user_id = ?", (message.from_user.id,))
    t = cursor.fetchone()
    if not t or t[0] != "mix":
        await message.answer("❌ Используй: /beat → /melody → /mix"); return

    kb = InlineKeyboardMarkup(
        inline_keyboard=[[ 
            InlineKeyboardButton(text="🎧 Слушать", callback_data=f"listen_{message.from_user.id}"),
            InlineKeyboardButton(text="💸 Донат", callback_data=f"donate_{message.from_user.id}")
        ]]
    )
    await message.answer("🔥 *Новый трек выпущен!* Поддержи артиста:",
                         parse_mode="Markdown", reply_markup=kb)

# ================= КНОПКИ ===================
@dp.callback_query(lambda c: c.data.startswith("listen_"))
async def listen(call: types.CallbackQuery):
    uid = call.from_user.id
    if check_banned(uid):
        await call.answer("⛔ Ты заблокирован.", show_alert=True); return
    if call.message.chat.type == "private" and not await check_subscribed(uid):
        await call.answer("🔒 Подпишись на канал.", show_alert=True); return

    ok, _ = spend_energy(uid, LISTEN_ENERGY_COST)
    if not ok:
        await call.answer("⚡ Нет энергии.", show_alert=True); return

    artist_id = int(call.data.split("_")[1])

    fame_gain = 1
    cursor.execute("SELECT role FROM users WHERE user_id = ?", (artist_id,))
    role = cursor.fetchone()[0]
    if role == "producer":
        fame_gain = 2

    cursor.execute("UPDATE tracks SET listens = listens + 1 WHERE user_id = ?", (artist_id,))
    cursor.execute("UPDATE users SET fame = fame + ? WHERE user_id = ?", (fame_gain, artist_id))
    save()
    update_level(artist_id)
    await call.answer("🎧 Ты послушал трек!")

@dp.callback_query(lambda c: c.data.startswith("donate_"))
async def donate(call: types.CallbackQuery):
    uid = call.from_user.id
    if check_banned(uid):
        await call.answer("⛔ Ты заблокирован.", show_alert=True); return
    if call.message.chat.type == "private" and not await check_subscribed(uid):
        await call.answer("🔒 Подпишись на канал.", show_alert=True); return

    user = get_user(uid)
    if user[2] < DONATE_COST:
        await call.answer("❌ Недостаточно средств", show_alert=True); return

    artist_id = int(call.data.split("_")[1])

    give = DONATE_COST
    cursor.execute("SELECT role FROM users WHERE user_id = ?", (artist_id,))
    role = cursor.fetchone()[0]
    if role == "artist":
        give = int(DONATE_COST * 1.05)

    cursor.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (DONATE_COST, uid))
    cursor.execute("UPDATE users SET balance = balance + ?, fame = fame + 2 WHERE user_id = ?",
                   (give, artist_id))
    save()
    update_level(artist_id)
    await call.answer("💸 Донат отправлен!")

# ================= ПЕРЕВОД ==================
@dp.message(Command("pay"))
async def pay(message: types.Message):
    if check_banned(message.from_user.id): return
    if is_private(message) and not await check_subscribed(message.from_user.id):
        await start(message); return

    args = message.text.split()
    if len(args) != 3 or not message.entities:
        await message.answer("Используй: /pay @user 100"); return

    try:
        amount = int(args[2])
        if amount < PAY_MIN:
            await message.answer("❌ Сумма слишком мала."); return
    except:
        await message.answer("❌ Неверная сумма."); return

    sender = get_user(message.from_user.id)
    if sender[2] < amount:
        await message.answer("❌ Недостаточно средств."); return

    user_id = message.entities[0].user.id
    get_user(user_id)

    cursor.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?",
                   (amount, message.from_user.id))
    cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?",
                   (amount, user_id))
    save()
    await message.answer("✅ Перевод выполнен!")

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
        await message.answer("Используй: /buy artist | producer | label"); return

    item = args[1].lower()
    prices = {"artist": 500, "producer": 1000, "label": 3000}
    if item not in prices:
        await message.answer("❌ Нет такого предмета."); return

    user = get_user(message.from_user.id, message.from_user)
    if user[2] < prices[item]:
        await message.answer("❌ Недостаточно средств."); return

    cursor.execute("UPDATE users SET balance = balance - ?, role = ? WHERE user_id = ?",
                   (prices[item], item, message.from_user.id))
    save()
    await message.answer(f"✅ Ты купил роль: *{item}*", parse_mode="Markdown")

# =================== ТОП ====================
@dp.message(Command("top"))
async def top(message: types.Message):
    cursor.execute("SELECT name, balance, fame FROM users ORDER BY fame DESC LIMIT 5")
    rows = cursor.fetchall()

    text = "🏆 *ТОП АРТИСТОВ*\n\n"
    for i, r in enumerate(rows, start=1):
        text += f"{i}. {r[0]} [{VISUAL_LABEL}] — ⭐ {r[2]} | 💰 {r[1]}\n"
    await message.answer(text, parse_mode="Markdown")

# ================= АДМИН-ПАНЕЛЬ =================
@dp.message(Command("admin"))
async def admin(message: types.Message):
    if message.from_user.id != ADMIN_ID: return
    await message.answer(
        "👑 *Админ-панель*\n\n"
        "/ban @user — забанить\n"
        "/unban @user — разбанить\n"
        "/addmoney @user 1000 — выдать деньги\n"
        "/stats — статистика",
        parse_mode="Markdown"
    )

@dp.message(Command("ban"))
async def ban(message: types.Message):
    if message.from_user.id != ADMIN_ID: return
    if not message.entities:
        await message.answer("Используй: /ban @user"); return

    uid = message.entities[0].user.id
    get_user(uid)
    cursor.execute("UPDATE users SET is_banned = 1 WHERE user_id = ?", (uid,))
    save()
    await message.answer("⛔ Пользователь забанен.")

@dp.message(Command("unban"))
async def unban(message: types.Message):
    if message.from_user.id != ADMIN_ID: return
    if not message.entities:
        await message.answer("Используй: /unban @user"); return

    uid = message.entities[0].user.id
    cursor.execute("UPDATE users SET is_banned = 0 WHERE user_id = ?", (uid,))
    save()
    await message.answer("✅ Пользователь разбанен.")

@dp.message(Command("addmoney"))
async def addmoney(message: types.Message):
    if message.from_user.id != ADMIN_ID: return

    args = message.text.split()
    if len(args) != 3 or not message.entities:
        await message.answer("Используй: /addmoney @user 1000"); return

    try:
        amount = int(args[2])
    except:
        await message.answer("❌ Неверная сумма."); return

    uid = message.entities[0].user.id
    get_user(uid)
    cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?",
                   (amount, uid))
    save()
    await message.answer("💰 Баланс обновлён.")

@dp.message(Command("stats"))
async def stats(message: types.Message):
    if message.from_user.id != ADMIN_ID: return

    cursor.execute("SELECT COUNT(*) FROM users")
    users = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM tracks")
    tracks = cursor.fetchone()[0]

    await message.answer(
        f"📊 *Статистика*\n\n"
        f"👥 Пользователей: {users}\n"
        f"🎧 Треков: {tracks}",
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
