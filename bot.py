import os
import shutil
import sqlite3
import random
from datetime import datetime
from aiogram import Bot, Dispatcher, types
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils import executor

# ====== НАСТРОЙКИ ======
TOKEN = os.getenv("TOKEN")

# ====== ЗАЩИТА БАЗЫ ======
BASE_DIR = "/data"
DB_PATH = os.path.join(BASE_DIR, "flpepe.db")
BACKUP_DIR = os.path.join(BASE_DIR, "backup")

def ensure_database():
    if not os.path.exists(BASE_DIR):
        os.makedirs(BASE_DIR)
    if not os.path.exists(BACKUP_DIR):
        os.makedirs(BACKUP_DIR)
    if not os.path.exists(DB_PATH):
        open(DB_PATH, "w").close()
    try:
        if os.path.getsize(DB_PATH) > 0:
            ts = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
            shutil.copy(DB_PATH, os.path.join(BACKUP_DIR, f"flpepe_backup_{ts}.db"))
    except Exception:
        pass

ensure_database()

conn = sqlite3.connect(DB_PATH, check_same_thread=False)
cursor = conn.cursor()

# ====== ТАБЛИЦЫ ======
cursor.execute("""
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    name TEXT,
    balance INTEGER DEFAULT 100,
    popularity INTEGER DEFAULT 0,
    energy INTEGER DEFAULT 20,
    role TEXT DEFAULT 'none',
    label TEXT DEFAULT '',
    bit INTEGER DEFAULT 0,
    vocal INTEGER DEFAULT 0,
    aranj INTEGER DEFAULT 0,
    mix INTEGER DEFAULT 0,
    cover INTEGER DEFAULT 0
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS releases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    rzt INTEGER,
    income INTEGER,
    popularity INTEGER,
    created_at TEXT
)
""")

conn.commit()

# ====== BOT ======
bot = Bot(token=TOKEN)
dp = Dispatcher(bot)

# ====== ВСПОМОГАТЕЛЬНОЕ ======
def get_name(user: types.User):
    return user.full_name if user.full_name else "Без имени"

def ensure_user(uid: int, tg_user: types.User):
    cursor.execute("SELECT 1 FROM users WHERE user_id=?", (uid,))
    if not cursor.fetchone():
        cursor.execute("INSERT INTO users (user_id, name) VALUES (?, ?)", (uid, get_name(tg_user)))
        conn.commit()

def get_user(uid):
    cursor.execute("SELECT * FROM users WHERE user_id=?", (uid,))
    return cursor.fetchone()

def get_last_release(uid):
    cursor.execute("SELECT rzt, popularity FROM releases WHERE user_id=? ORDER BY id DESC LIMIT 1", (uid,))
    return cursor.fetchone()

# ====== КНОПКИ ======
def main_kb():
    kb = InlineKeyboardMarkup(row_width=2)
    kb.add(
        InlineKeyboardButton("🎤 Профиль", callback_data="profile"),
        InlineKeyboardButton("🎵 Трек", callback_data="track"),
        InlineKeyboardButton("⚔ Баттл", callback_data="battle"),
        InlineKeyboardButton("🏷 Лейбл", callback_data="label"),
        InlineKeyboardButton("🏆 Топ", callback_data="top"),
        InlineKeyboardButton("⚡ Энергия", callback_data="energy"),
        InlineKeyboardButton("💰 Бонус", callback_data="bonus"),
        InlineKeyboardButton("📈 Доход", callback_data="income"),
        InlineKeyboardButton("🛒 Магазин", callback_data="shop"),
    )
    return kb

def back_kb():
    return InlineKeyboardMarkup().add(InlineKeyboardButton("⬅ Назад", callback_data="back"))

def track_kb():
    kb = InlineKeyboardMarkup(row_width=2)
    kb.add(
        InlineKeyboardButton("🎼 Бит", callback_data="bit"),
        InlineKeyboardButton("🎤 Вокал", callback_data="vocal"),
        InlineKeyboardButton("🎼 Аранж", callback_data="aranj"),
        InlineKeyboardButton("🎚 Микс", callback_data="mix"),
        InlineKeyboardButton("🖼 Обложка", callback_data="cover"),
        InlineKeyboardButton("🚀 Релиз", callback_data="release"),
        InlineKeyboardButton("⬅ Назад", callback_data="back")
    )
    return kb

def shop_kb():
    kb = InlineKeyboardMarkup(row_width=1)
    kb.add(
        InlineKeyboardButton("⚡ +5 энергии — 50 FL$", callback_data="buy_energy5"),
        InlineKeyboardButton("⚡ +10 энергии — 90 FL$", callback_data="buy_energy10"),
        InlineKeyboardButton("⭐ +10 популярности — 100 FL$", callback_data="buy_pop10"),
        InlineKeyboardButton("⭐ +25 популярности — 200 FL$", callback_data="buy_pop25"),
        InlineKeyboardButton("🏷 Купить лейбл — 500 FL$", callback_data="buy_label"),
        InlineKeyboardButton("⬅ Назад", callback_data="back")
    )
    return kb

def battle_kb():
    kb = InlineKeyboardMarkup(row_width=1)
    kb.add(
        InlineKeyboardButton("⚔ Найти соперника", callback_data="battle_find"),
        InlineKeyboardButton("⬅ Назад", callback_data="back")
    )
    return kb

# ====== КОМАНДЫ ======
@dp.message_handler(commands=["start"])
async def start(message: types.Message):
    ensure_user(message.from_user.id, message.from_user)
    await message.answer("🎧 *FL ПЕПЕ — Музыкальная экономика*\nВыбери действие:", parse_mode="Markdown", reply_markup=main_kb())

# ====== CALLBACK ======
@dp.callback_query_handler(lambda c: True)
async def callbacks(call: types.CallbackQuery):
    uid = call.from_user.id
    ensure_user(uid, call.from_user)
    user = get_user(uid)

    if call.data == "profile":
        text = (
            f"🎤 *Профиль*\n"
            f"👤 {user[1]}\n"
            f"💰 Баланс: {user[2]} FL$\n"
            f"⭐ Популярность: {user[3]}\n"
            f"⚡ Энергия: {user[4]}/20\n"
            f"🎭 Роль: {user[5]}\n"
            f"🏷 Лейбл: {user[6] if user[6] else '—'}"
        )
        await call.message.edit_text(text, parse_mode="Markdown", reply_markup=back_kb())

    elif call.data == "track":
        await call.message.edit_text("🎵 *Создание трека*", parse_mode="Markdown", reply_markup=track_kb())

    elif call.data in ["bit", "vocal", "aranj", "mix", "cover"]:
        if user[4] <= 0:
            await call.answer("⚡ Нет энергии")
            return
        cursor.execute(f"UPDATE users SET {call.data}=1, energy=energy-1 WHERE user_id=?", (uid,))
        conn.commit()
        await call.answer("✅ Этап выполнен")

    elif call.data == "release":
        if all(user[i] == 1 for i in range(7, 12)):
            rzt = random.choice([30, 60, 90])
            income = rzt * 10
            pop = rzt // 3
            cursor.execute("INSERT INTO releases (user_id, rzt, income, popularity, created_at) VALUES (?, ?, ?, ?, ?)",
                           (uid, rzt, income, pop, datetime.now().isoformat()))
            cursor.execute("""
                UPDATE users SET balance=balance+?, popularity=popularity+?,
                bit=0, vocal=0, aranj=0, mix=0, cover=0 WHERE user_id=?
            """, (income, pop, uid))
            conn.commit()
            await call.message.edit_text(
                f"🚀 *Релиз состоялся!*\n\n🎧 RZT: {rzt}\n💰 Доход: {income} FL$\n⭐ Популярность: +{pop}",
                parse_mode="Markdown", reply_markup=back_kb()
            )
        else:
            await call.answer("❌ Не все этапы выполнены")

    elif call.data == "battle":
        await call.message.edit_text("⚔ *Баттлы по последнему релизу*\nУчитываются: RZT + популярность.",
                                     parse_mode="Markdown", reply_markup=battle_kb())

    elif call.data == "battle_find":
        # Ищем случайного соперника с релизом
        cursor.execute("""
            SELECT DISTINCT u.user_id FROM users u
            JOIN releases r ON r.user_id = u.user_id
            WHERE u.user_id != ?
            ORDER BY RANDOM() LIMIT 1
        """, (uid,))
        row = cursor.fetchone()
        if not row:
            await call.answer("❌ Нет соперников с релизами")
            return

        enemy_id = row[0]
        my_rel = get_last_release(uid)
        en_rel = get_last_release(enemy_id)
        if not my_rel or not en_rel:
            await call.answer("❌ У кого-то нет релиза")
            return

        my_score = my_rel[0] + my_rel[1]
        en_score = en_rel[0] + en_rel[1]

        if my_score > en_score:
            win = True
            reward = 100
            cursor.execute("UPDATE users SET balance=balance+100, popularity=popularity+5 WHERE user_id=?", (uid,))
        elif my_score < en_score:
            win = False
            reward = 0
        else:
            win = None
            reward = 50
            cursor.execute("UPDATE users SET balance=balance+50 WHERE user_id=?", (uid,))

        conn.commit()

        if win is True:
            text = f"🏆 *Победа в баттле!*\nТвоя оценка: {my_score}\nСоперник: {en_score}\n💰 +{reward} FL$\n⭐ +5"
        elif win is False:
            text = f"❌ *Поражение*\nТвоя оценка: {my_score}\nСоперник: {en_score}"
        else:
            text = f"🤝 *Ничья*\nТвоя оценка: {my_score}\nСоперник: {en_score}\n💰 +{reward} FL$"

        await call.message.edit_text(text, parse_mode="Markdown", reply_markup=back_kb())

    elif call.data == "label":
        if user[6]:
            await call.message.edit_text(f"🏷 *Твой лейбл:* {user[6]}", parse_mode="Markdown", reply_markup=back_kb())
        else:
            await call.message.edit_text("🏷 *У тебя нет лейбла.*\nКупи его в магазине.", parse_mode="Markdown", reply_markup=back_kb())

    elif call.data == "shop":
        await call.message.edit_text("🛒 *Магазин*", parse_mode="Markdown", reply_markup=shop_kb())

    elif call.data.startswith("buy_"):
        ok = False
        if call.data == "buy_energy5" and user[2] >= 50:
            cursor.execute("UPDATE users SET balance=balance-50, energy=energy+5 WHERE user_id=?", (uid,))
            ok = True
        elif call.data == "buy_energy10" and user[2] >= 90:
            cursor.execute("UPDATE users SET balance=balance-90, energy=energy+10 WHERE user_id=?", (uid,))
            ok = True
        elif call.data == "buy_pop10" and user[2] >= 100:
            cursor.execute("UPDATE users SET balance=balance-100, popularity=popularity+10 WHERE user_id=?", (uid,))
            ok = True
        elif call.data == "buy_pop25" and user[2] >= 200:
            cursor.execute("UPDATE users SET balance=balance-200, popularity=popularity+25 WHERE user_id=?", (uid,))
            ok = True
        elif call.data == "buy_label" and user[2] >= 500 and not user[6]:
            cursor.execute("UPDATE users SET balance=balance-500, label='Мой лейбл' WHERE user_id=?", (uid,))
            ok = True

        if not ok:
            await call.answer("❌ Недостаточно средств или уже куплено")
            return

        conn.commit()
        await call.answer("✅ Покупка успешна")

    elif call.data == "energy":
        await call.answer(f"⚡ Энергия: {user[4]}/20")

    elif call.data == "bonus":
        cursor.execute("UPDATE users SET balance=balance+50 WHERE user_id=?", (uid,))
        conn.commit()
        await call.answer("💰 +50 FL$")

    elif call.data == "income":
        cursor.execute("SELECT SUM(income) FROM releases WHERE user_id=?", (uid,))
        total = cursor.fetchone()[0] or 0
        await call.message.edit_text(f"📈 *Доход всего:* {total} FL$", parse_mode="Markdown", reply_markup=back_kb())

    elif call.data == "top":
        cursor.execute("SELECT name, popularity FROM users ORDER BY popularity DESC LIMIT 5")
        top = cursor.fetchall()
        text = "🏆 *Топ артистов:*\n"
        for i, u in enumerate(top, 1):
            text += f"{i}. {u[0]} — ⭐ {u[1]}\n"
        await call.message.edit_text(text, parse_mode="Markdown", reply_markup=back_kb())

    elif call.data == "back":
        await call.message.edit_text("🎧 *FL ПЕПЕ — Музыкальная экономика*", parse_mode="Markdown", reply_markup=main_kb())

    await call.answer()

# ====== ЗАПУСК ======
if __name__ == "__main__":
    executor.start_polling(dp, skip_updates=True)
