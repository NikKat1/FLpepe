import os, time
from pathlib import Path
from random import choice, randint
from aiohttp import web
from aiogram.utils.web_app import safe_parse_webapp_init_data

DIR = Path(__file__).parent
DAY_LIMIT = 250  # ⭐ в день с кликов

# общие для всех аккаунтов игрока
SYNC = ("click_lvl", "gear_lvl", "energy_limit", "taps", "last_tap", "last_job", "last_bonus", "last_income", "last_dick")

def act(b, user, d, chat=None):
    uid, group = user.id, bool(chat)
    chat = chat or b.home_chat(uid)
    b.get_user(uid, user); b.get_user(chat, user)  # аккаунты в лс и в чате
    q = b.cur.execute
    def share(row):
        q(f"UPDATE users SET {','.join(c + '=?' for c in row)} WHERE user_id=?", (*row.values(), uid))
    share(dict(q(f"SELECT {','.join(f'MAX({c}) AS {c}' for c in SYNC)} FROM users WHERE user_id=?", (uid,)).fetchone()))
    share(dict(q("SELECT pop_day,pop_today FROM users WHERE user_id=? ORDER BY pop_day DESC,pop_today DESC LIMIT 1", (uid,)).fetchone()))
    old = b.get_user(chat, user)
    res = one(b, user, d, chat, group)
    u = res["u"]
    dm, dp, de = (u[k] - old[k] for k in ("balance", "popularity", "energy"))
    q("UPDATE users SET balance=MAX(0,balance+?), popularity=popularity+?, dup_pop=dup_pop+?, "
      "energy=MAX(0,MIN(energy_limit,energy+?)) WHERE user_id=? AND chat_id!=?", (dm, dp, dp, de, uid, chat))
    share({c: u[c] for c in SYNC + ("pop_day", "pop_today") + (("label",) if d.get("action") == "label" else ())})
    b.con.commit()
    u["total"] = q("SELECT SUM(popularity-dup_pop) FROM users WHERE user_id=?", (uid,)).fetchone()[0]
    u["rank"], u["left"] = b.get_rank(u["total"]), max(0, DAY_LIMIT - u["pop_today"])
    return res

def one(b, user, d, chat, group):
    uid = user.id
    u = b.get_user(chat, user)
    a, out = d.get("action"), {}
    pay = lambda cost: u["balance"] >= cost and (b.add(chat, uid, "balance", -cost) or True)
    today = str(b.date.today())
    if a == "tap":
        now = time.time()
        n = max(0, min(int(d.get("n", 0)), 100000))  # без лимита кликов, только защита от переполнения
        if n:
            total = u["taps"] + n
            had = u["pop_today"] if u["pop_day"] == today else 0
            gain = max(0, min(total // 4 - u["taps"] // 4, DAY_LIMIT - had))
            b.add(chat, uid, "balance", n * u["click_lvl"]); b.add(chat, uid, "popularity", gain)
            for k, v in (("taps", total), ("last_tap", now), ("pop_day", today), ("pop_today", had + gain)):
                b.update(chat, uid, k, v)
            if gain: out["msg"] = f"⭐ Популярность +{gain}"
    elif a == "track":
        if u["energy"] <= 0: out["msg"] = "⚡ Нет энергии!"
        else:
            r = choice([30, 60, 90]); pop = r // 30; inc = int(r * 15 * (1 + u["gear_lvl"] / 10))
            b.add(chat, uid, "popularity", pop); b.add(chat, uid, "energy", -1); b.add(chat, uid, "balance", inc)
            b.cur.execute("INSERT INTO tracks VALUES(?,?,?,?,?)", (chat, uid, b.clean(d.get("title")) or "Без названия", r, int(time.time())))
            b.con.commit(); out["track"] = {"rzt": r, "pop": pop, "inc": inc}
    elif a == "buy":
        item = d.get("item")
        price = {"e": 200, "l": 600, "c": 500 * u["click_lvl"] ** 2, "g": 800 * (u["gear_lvl"] + 1)}.get(item)
        if price is None: pass
        elif (item == "l" and u["energy_limit"] >= 50) or (item == "e" and u["energy"] >= u["energy_limit"]): out["msg"] = "Уже максимум"
        elif not pay(price): out["msg"] = "Недостаточно FL$!"
        else:
            if item == "e": b.update(chat, uid, "energy", min(u["energy"] + 10, u["energy_limit"]))
            elif item == "l": b.update(chat, uid, "energy_limit", 50)
            else: b.add(chat, uid, "click_lvl" if item == "c" else "gear_lvl", 1)
            out["msg"] = f"✅ Успешно куплено! Баланс: {u['balance'] - price} FL$"
    elif a == "dick": out["msg"] = b.do_dick(user, chat, False).replace("<b>", "").replace("</b>", "")
    elif a == "job": out["msg"] = b.do_job(u)
    elif a == "bonus": out["msg"] = b.do_bonus(u)
    elif a == "income":
        if u["last_income"] == today: out["msg"] = "Доход уже получен сегодня!"
        else:
            inc = max(200, u["popularity"] * 150)
            b.add(chat, uid, "balance", inc); b.update(chat, uid, "last_income", today)
            out["msg"] = f"💰 Ваш доход составил: +{inc} FL$"
    elif a == "label":
        b.update(chat, uid, "label", b.clean(d.get("name"))); out["msg"] = "✅ Лейбл сохранён"
    elif a == "battle":
        if u["energy"] < 2: out["msg"] = "⚡ Нужно 2 энергии!"
        else:
            row = b.cur.execute("SELECT name FROM users WHERE user_id!=?" + (" AND chat_id=?" if group else "") + " ORDER BY RANDOM() LIMIT 1", (uid, chat) if group else (uid,)).fetchone()
            rounds = [[n, randint(1, 10), randint(1, 10)] for n in ("🥁 Бит", "🎤 Текст", "🎚️ Вайб")]
            b.add(chat, uid, "energy", -2)
            if sum(r[1] for r in rounds) > sum(r[2] for r in rounds): b.add(chat, uid, "popularity", 2)
            out["battle"] = {"rival": row["name"] if row else "Пепе", "rounds": rounds}
    elif a == "top":
        rows = q_top(b, chat) if d.get("scope") == "chat" else b.cur.execute(b.GLOBAL_TOP)
        out["top"] = [dict(r) for r in rows]
    u = b.get_user(chat, user)
    if u["pop_day"] != today: u["pop_today"] = 0
    u["tracks"] = [dict(r) for r in b.cur.execute("SELECT title,rzt FROM tracks WHERE user_id=? ORDER BY ts DESC LIMIT 10", (uid,))]
    return {"u": u, **out}

def q_top(b, chat):
    return b.cur.execute("SELECT name,popularity,label FROM users WHERE chat_id=? ORDER BY popularity DESC LIMIT 10", (chat,))

async def member(b, chat, uid):
    if b.cur.execute("SELECT 1 FROM users WHERE chat_id=? AND user_id=?", (chat, uid)).fetchone(): return True
    try: return (await b.bot.get_chat_member(chat, uid)).status in ("member", "administrator", "creator", "restricted")
    except Exception: return False

async def run(b):
    async def api(req):
        try:
            d = await req.json()
            init = safe_parse_webapp_init_data(b.TOKEN, d["initData"])
            assert time.time() - init.auth_date.timestamp() < 86400
            cid = int(init.start_param or d.get("chat") or 0)
            chat = cid if cid < 0 and await member(b, cid, init.user.id) else None
            return web.json_response(act(b, init.user, d, chat))
        except (ValueError, KeyError, TypeError, AssertionError):
            return web.json_response({"msg": "Открой миниапп заново из бота"}, status=403)
    app = web.Application()
    app.router.add_post("/api", api)
    app.router.add_get("/", lambda r: web.FileResponse(DIR / "index.html"))
    app.router.add_get("/pepe.webp", lambda r: web.FileResponse(DIR / "pepe.webp"))
    runner = web.AppRunner(app); await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", int(os.getenv("PORT", 3000))).start()
