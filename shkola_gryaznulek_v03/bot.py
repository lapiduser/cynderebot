# -*- coding: utf-8 -*-
import asyncio, json, logging, os, re
from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import Command, CommandStart
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
import config, characters, database
from llm import chat, debug_info, classify_offense

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("bot")

bot = Bot(config.BOT_TOKEN)
dp = Dispatcher()

if not config.BOT_TOKEN:
    raise SystemExit("Задай переменную окружения BOT_TOKEN")

# ---------- состояния игры (в памяти) ----------
state = {}  # user_id -> {"char_id": int, "history": [...], "mood": int, "offended": bool}

def get_char(cid):
    return next(c for c in characters.CHARACTERS if c["id"] == cid)

def mood_bar(m):
    m = max(0, min(10, m))
    return "\U0001F495" * m + "\u25FB\uFE0F" * (10 - m)

def start_menu():
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="\u25B6\uFE0F Играть", callback_data="play"),
        InlineKeyboardButton(text="\U0001F3CB Мои успехи", callback_data="profile"),
    ],[
        InlineKeyboardButton(text="\U0001F553 Как играть", callback_data="help"),
        InlineKeyboardButton(text="\u2744 Лидеры", callback_data="top"),
    ]])
    return kb

def level_kb(cid):
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="\u2B07 Закончить диалог", callback_data=f"end_{cid}"),
        InlineKeyboardButton(text="\U0001F52A Меню", callback_data="menu"),
    ]])

@dp.message(CommandStart())
async def cmd_start(m: types.Message):
    database.ensure_user(m.from_user.id)
    database.update_user(m.from_user.id, name=m.from_user.first_name or "")
    text = (
        "«\U0001F3EB Школа Грязнулек» —\n"
        "тренажёр общения для тех, кто тупит в переписке\n\n"
        "\U0001F338 Три девушки-персонажа, три уровня сложности.\n"
        "Каждая со своим характером и терпением.\n"
        "Обидишь — придётся извиняться. По-настоящему.\n\n"
        "За обаятельные ответы — очки. Набрал норму — уровень пройден."
    )
    await m.answer(text, reply_markup=start_menu())

@dp.message(Command("debug"))
async def cmd_debug(m: types.Message):
    info = debug_info()
    text = "\U0001FA7A Статус нейронок:\n" + (info or "пока ошибок не было")
    prov = ",".join(config.LLM_PROVIDER_CHAIN)
    text += f"\nЦепочка: {prov}"
    if config.GIGA_AUTH_KEY: text += "\n\u2705 GigaChat ключ задан"
    else: text += "\n\u274C GIGA_AUTH_KEY не задан"
    await m.answer(text)

@dp.callback_query(F.data == "menu")
async def cb_menu(c: types.CallbackQuery):
    await c.message.edit_text("«\U0001F3EB Школа Грязнулек»\nГлавное меню.", reply_markup=start_menu())
    await c.answer()

@dp.callback_query(F.data == "help")
async def cb_help(c: types.CallbackQuery):
    await c.message.edit_text(
        "\U0001F553 Как играть:\n\n"
        "1. Выбирай уровень и девушку.\n"
        "2. Общайся как в жизни — цель: выжать максимум обаяния.\n"
        "3. Если она обиделась — сразу извиняйся. Серьёзно и умно.\n"
        "4. Собери нужное число очков — откроется следующий уровень.\n\n"
        "Совет: пошлость, грубость и банальности типа «привет как дела» работают плохо."
    , reply_markup=start_menu())
    await c.answer()

@dp.callback_query(F.data == "play")
async def cb_play(c: types.CallbackQuery):
    u = database.get_user(c.from_user.id) or {}
    cur = u.get("current_level", 1)
    rows = []
    for ch in characters.CHARACTERS:
        locked = ch["id"] > cur
        label = f"{ch['emoji']} Ур.{ch['id']}: {ch['name']} — {ch['title']}" + (" \U0001F512" if locked else "")
        rows.append([InlineKeyboardButton(text=label, callback_data="locked" if locked else f"char_{ch['id']}")])
    await c.message.edit_text("Выбирай, с кем тренируемся:", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
    await c.answer()

@dp.callback_query(F.data == "profile")
async def cb_profile(c: types.CallbackQuery):
    u = database.get_user(c.from_user.id) or {}
    await c.message.edit_text(
        f"\U0001F3CB Твой профиль:\n\n"
        f"\u2728 Открытый уровень: {u.get('current_level', 1)}\n"
        f"\U0001F3C6 Побед: {u.get('wins', 0)}\n"
        f"\U0001F4A9 Провалов: {u.get('fails', 0)}\n\n"
        "Открой все три уровня — и ты легенда «Школы Грязнулек»."
    , reply_markup=start_menu())
    await c.answer()

@dp.callback_query(F.data == "top")
async def cb_top(c: types.CallbackQuery):
    await c.message.edit_text("\u2744 Пока лидеров нет — стань первым!", reply_markup=start_menu())
    await c.answer()

@dp.callback_query(F.data == "locked")
async def cb_locked(c: types.CallbackQuery):
    await c.answer("\U0001F512 Сначала пройди предыдущий уровень!", show_alert=True)

@dp.callback_query(F.data.startswith("char_"))
async def cb_char(c: types.CallbackQuery):
    cid = int(c.data.split("_")[1])
    ch = get_char(cid)
    state[c.from_user.id] = {"char_id": cid, "history": [], "mood": 10, "offended": False}
    text = (f"{ch['emoji']} {ch['name']}\n«{ch['title']}»\n\n"
            f"{ch['intro']}\n\n"
            f"Настроение: {mood_bar(10)}\n"
            f"Обаяние: 0/{ch['points_to_win']}\n\n"
            "Пиши ей — она ответит.")
    await c.message.edit_text(text, reply_markup=level_kb(cid))
    await c.answer()

@dp.callback_query(F.data.startswith("end_"))
async def cb_end(c: types.CallbackQuery):
    uid = c.from_user.id
    s = state.pop(uid, None)
    if s:
        u = database.get_user(uid) or {}
        need = get_char(s["char_id"])["points_to_win"]
        if u.get("charm", 0) >= need:
            database.update_user(uid, charm=0)
        else:
            database.update_user(uid, charm=0, fails=u.get("fails", 0) + 1)
        await c.message.edit_text("Диалог закончен. Обаяние сброшено. Попробуй ещё раз — теперь ты знаешь её характер \U0001F60F", reply_markup=start_menu())
    await c.answer()

@dp.message(Command("menu"))
async def cmd_menu(m: types.Message):
    state.pop(m.from_user.id, None)
    await m.answer("Главное меню «Школы Грязнулек».", reply_markup=start_menu())

APOLOGIES = ["извин", "прост", "сорри", "сорян", "прости", "виноват", "не хотел"]

@dp.message(F.text & ~Command(["start", "menu", "debug"]))
async def on_message(m: types.Message):
    uid = m.from_user.id
    s = state.get(uid)
    if not s:
        await m.answer("Сначала выбери девушку: \U0001F3CB /start → Играть")
        return
    ch = get_char(s["char_id"])
    text = m.text.strip()

    # Грубость — мгновенная реакция без нейронки
    if classify_offense(text):
        s["mood"] = max(0, s["mood"] - 3)
        s["offended"] = True
        await m.answer(f"{ch['emoji']} Ой... Это было грубо. {ch['name']} отворачивается.\n{mood_bar(s['mood'])}\n\nИзвинись — только искренне.")
        return

    if s["offended"]:
        if any(a in text.lower() for a in APOLOGIES):
            accepted = len(text) > 12
            if accepted:
                s["offended"] = False
                s["mood"] = min(10, s["mood"] + 4)
                await m.answer(f"{ch['emoji']} {ch['name']} оттаяла... Ну так и быть.\n{mood_bar(s['mood'])}\n\nПродолжай, но аккуратнее.")
            else:
                await m.answer(f"{ch['emoji']} «сорян» за такое? Не смешно. Извинись нормально, словами, а не одним словом.")
        else:
            await m.answer(f"{ch['emoji']} {ch['name']} молчит и не смотрит в твою сторону \U0001F644\n{mood_bar(s['mood'])}\n\nПока она обижена, принимает только извинения.")
        return

    # Обычный ход — зовём нейронку
    reply = chat(ch["system_prompt"], s["history"][-6:], text)
    if reply is None:
        await m.answer(f"{ch['emoji']} Хм, у меня тут технологический сбой. Жми /debug и глянь, что там.")
        return

    s["history"].append({"role": "user", "content": text})
    s["history"].append({"role": "assistant", "content": reply})

    # Очки: длинный осмысленный ответ, вопрос, не банальность
    charm = 0
    if len(text.split()) >= 3: charm += 1
    if "?" in text: charm += 1
    if any(w in text.lower() for w in ["расскаж", "привет", "как ты", "что любишь", "а ты", "интересно"]): charm += 1
    s["mood"] = max(0, min(10, s["mood"] + (1 if charm >= 2 else 0)))

    u = database.get_user(uid)
    new_charm = (u.get("charm", 0) if u else 0) + charm

    mood_line = mood_bar(s["mood"])
    charm_line = f"\u2728 Обаяние: {new_charm}/{ch['points_to_win']}"

    if new_charm >= ch["points_to_win"]:
        wins = (u.get("wins", 0) if u else 0) + 1
        nxt = min(3, s["char_id"] + 1)
        database.update_user(uid, current_level=max(u.get("current_level", 1), nxt), wins=wins, charm=0)
        await m.answer(f"{ch['emoji']} {reply}\n\n{mood_line}\n{charm_line}\n\n"
                       f"\U0001F3C6 УРОВЕНЬ ПРОЙДЕН! {ch['name']} впечатлена. "
                       + ("Открыт следующий уровень!" if s["char_id"] < 3 else "Ты прошёл ВСЁ. Ты — мастер «Школы Грязнулек» \U0001F3C6"))
        state.pop(uid, None)
        return

    database.update_user(uid, charm=new_charm)
    await m.answer(f"{ch['emoji']} {reply}\n\n{mood_line}\n{charm_line}")

async def main():
    database.init()
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
