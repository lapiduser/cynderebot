# -*- coding: utf-8 -*-
"""Школа Грязнулек — тренажёр общения. Версия 0.1 (тест)."""
import asyncio
import logging

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

import database as db
from characters import APOLOGY_WORDS, BAD_WORDS, CHARACTERS
from config import BOT_TOKEN, MOOD_CRITICAL, POINTS_TO_PASS
from gemini import ask, ask_review

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("bot")


# ---------- клавиатуры ----------

def main_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎮 Играть", callback_data="play")],
        [InlineKeyboardButton(text="📈 Мои успехи", callback_data="stats")],
        [InlineKeyboardButton(text="📖 Правила", callback_data="rules")],
    ])


def chars_kb(unlocked: int) -> InlineKeyboardMarkup:
    rows = []
    for char in CHARACTERS.values():
        if char["level"] <= unlocked:
            rows.append([InlineKeyboardButton(
                text=f'{char["emoji"]} Ур. {char["level"]}: {char["name"]} — {char["title"]}',
                callback_data=f"char:{char['level']}",
            )])
        else:
            rows.append([InlineKeyboardButton(
                text=f"🔒 Ур. {char['level']}: ??? (пройди предыдущий)",
                callback_data="locked",
            )])
    rows.append([InlineKeyboardButton(text="⬅️ Меню", callback_data="menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def back_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ Меню", callback_data="menu")],
    ])


def quit_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🏳️ Сдаться и выйти", callback_data="menu")],
    ])


# ---------- настроение ----------

def mood_emoji(mood: int) -> str:
    if mood >= 80:
        return "🥰"
    if mood >= 60:
        return "😊"
    if mood >= 40:
        return "🙂"
    if mood >= MOOD_CRITICAL:
        return "😕"
    return "😤"


# ---------- FSM ----------

class Game(StatesGroup):
    playing = State()


games: dict[int, dict] = {}


def new_game(char: dict) -> dict:
    return {"char": char, "mood": 70, "score": 0, "history": [], "closed": False}


# ---------- тексты ----------

WELCOME = (
    "🔥 <b>ШКОЛА ГРЯЗНУЛЕК</b> 🔥\n\n"
    "Тут из одного смущения в глазах делают оружие обаяния.\n\n"
    "<b>Как это работает:</b>\n"
    "🗣️ Каждая практика — живой диалог с виртуальной девушкой\n"
    "😌 У неё есть настроение: говоришь красиво — теплеет, несёшь чушь — остывает\n"
    "😤 Обидишь — придётся извиняться, и не по шаблону\n"
    "🏆 Наберёшь очки — открывается следующий уровень, а характеры всё строже\n\n"
    "Жми «Играть» и начинай. Только помни: Марго на «как дела?» отвечала ядом ещё в 2023-м."
)

RULES = (
    "📖 <b>Правила школы</b>\n\n"
    "1. Пиши ей как живому человеку. Шаблоны она вычисляет мгновенно.\n"
    "2. Следи за настроением: 😤 — значит, ты что-то натворил. Придётся извиниться.\n"
    "3. Грубость и пошлость — мгновенный минус. На последних уровнях — сразу холодная война.\n"
    "4. Набери очков за диалог — уровень пройден, открывается новый персонаж.\n"
    "5. В конце получишь разбор: что было топ, а где ты испортил момент.\n\n"
    "Команды: /menu — меню, /progress — прогресс, /quit — закончить диалог."
)


# ---------- обработчики ----------

async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    games.pop(message.from_user.id, None)
    await message.answer(WELCOME, reply_markup=main_menu_kb())


async def cmd_menu(message: Message, state: FSMContext) -> None:
    await state.clear()
    games.pop(message.from_user.id, None)
    await message.answer("🏠 <b>Главное меню</b>\nВыбирай:", reply_markup=main_menu_kb())


async def cmd_progress(message: Message) -> None:
    u = db.get_user(message.from_user.id)
    await message.answer(
        f"📈 <b>Твой прогресс</b>\n\n"
        f"🔓 Открыт уровень: <b>{u['unlocked_level']}</b>\n"
        f"🏅 Очков обаяния: <b>{u['total_points']}</b>\n"
        f"🏆 Пройдено уровней: <b>{u['wins']}</b>",
        reply_markup=back_kb(),
    )


async def cmd_quit(message: Message, state: FSMContext) -> None:
    games.pop(message.from_user.id, None)
    await state.clear()
    await message.answer(
        "Тренировка окончена. Навыки обаяния сами себя не натренируют 💪",
        reply_markup=main_menu_kb(),
    )


async def cb_menu(cb: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    games.pop(cb.from_user.id, None)
    await cb.message.edit_text("🏠 <b>Главное меню</b>\nВыбирай:", reply_markup=main_menu_kb())
    await cb.answer()


async def cb_locked(cb: CallbackQuery) -> None:
    await cb.answer("🔒 Сначала пройди предыдущий уровень!", show_alert=True)


async def cb_play(cb: CallbackQuery) -> None:
    u = db.get_user(cb.from_user.id)
    await cb.message.edit_text("🎭 <b>Выбери испытание:</b>", reply_markup=chars_kb(u["unlocked_level"]))
    await cb.answer()


async def cb_stats(cb: CallbackQuery) -> None:
    u = db.get_user(cb.from_user.id)
    await cb.answer()
    await cb.message.answer(
        f"📈 <b>Твой прогресс</b>\n\n"
        f"🔓 Открыт уровень: <b>{u['unlocked_level']}</b>\n"
        f"🏅 Очков обаяния: <b>{u['total_points']}</b>\n"
        f"🏆 Пройдено уровней: <b>{u['wins']}</b>"
    )


async def cb_rules(cb: CallbackQuery) -> None:
    await cb.answer()
    await cb.message.answer(RULES, reply_markup=back_kb())


async def cb_char(cb: CallbackQuery, state: FSMContext) -> None:
    level = int(cb.data.split(":")[1])
    u = db.get_user(cb.from_user.id)
    if level > u["unlocked_level"]:
        await cb.answer("🔒 Ещё не открыт!", show_alert=True)
        return
    char = next(c for c in CHARACTERS.values() if c["level"] == level)
    games[cb.from_user.id] = new_game(char)
    await state.set_state(Game.playing)
    await cb.message.edit_text(
        f'{char["emoji"]} <b>{char["name"]}</b> — {char["title"]}\n'
        f'<i>{char["desc"]}</i>\n\n'
        f"Напиши ей первое сообщение. Она ждёт 😉",
        reply_markup=quit_kb(),
    )
    await cb.answer()


def context_for(g: dict) -> str:
    return (
        f"[СИСТЕМА: настроение {g['mood']}/100, очки собеседника {g['score']}/{POINTS_TO_PASS}. "
        f"{'Собеседник только что извинился — реши, искреннее ли оно, исходя из контекста.' if g['closed'] else ''}]"
    )


async def game_message(message: Message, state: FSMContext) -> None:
    uid = message.from_user.id
    g = games.get(uid)
    if not g:
        await message.answer("Игра не активна. Жми /menu и выбирай персонажа 🎮", reply_markup=main_menu_kb())
        return

    text = message.text or ""
    char = g["char"]
    lowered = text.lower()

    # 1. Мгновенная проверка на грубость — без нейронки
    if any(w in lowered for w in BAD_WORDS):
        g["mood"] = max(0, g["mood"] - 25)
        g["closed"] = True
        g["history"].append({"role": "user", "text": "(грубо высказался)"})
        await message.answer(
            f"{char['emoji']} Ой-ой. Так с {char['name']} не разговаривают. "
            f"Настроение: {mood_emoji(g['mood'])} ({g['mood']}/100).\n"
            "Немедленно извиняйся — и так, чтобы было похоже на правду.",
        )
        return

    # 2. Если она закрылась — ждём извинения
    if g["closed"]:
        if not any(w in lowered for w in APOLOGY_WORDS):
            await message.answer(
                f"{char['emoji']} *молчание и взгляд в стену*\n"
                f"Настроение: {mood_emoji(g['mood'])} ({g['mood']}/100). Сначала извини.",
            )
            return
        extra_note = context_for(g)
    else:
        extra_note = context_for(g)

    # 3. Запрос к нейронке
    result = await ask(char["prompt"], g["history"][-16:], extra_note)
    reply, delta = result["reply"], result["mood_delta"]
    if reply is None:
        await message.answer(f"{char['emoji']} (на секунду отвлеклась, повтори сообщение)")
        return

    g["history"].append({"role": "user", "text": text})
    g["history"].append({"role": "model", "text": reply})

    if g["closed"] and delta > 0:
        g["closed"] = False  # приняла извинения

    g["mood"] = max(0, min(100, g["mood"] + delta))
    if delta > 0:
        g["score"] += delta
        db.save_points(uid, delta)

    mood_line = f'\n{mood_emoji(g["mood"])} Настроение: {g["mood"]}/100 • 🏅 Очки: {g["score"]}/{POINTS_TO_PASS}'
    await message.answer(reply + mood_line)

    # 4. Прохождение уровня / полный провал
    if g["score"] >= POINTS_TO_PASS:
        review = await finish_level(message, uid, g)
        games.pop(uid, None)
        await state.clear()
    elif g["mood"] <= 5:
        await message.answer(
            f"❌ {char['name']} окончательно разочарована. Диалог провален.\n"
            "Не беда — даже профи обжигались. Жми /menu и пробуй заново.",
        )
        games.pop(uid, None)
        await state.clear()


async def finish_level(message: Message, uid: int, g: dict) -> None:
    char = g["char"]
    u = db.get_user(uid)
    db.add_win(uid)
    next_level = char["level"] + 1
    levels = [c["level"] for c in CHARACTERS.values()]
    if next_level in levels and next_level > u["unlocked_level"]:
        db.unlock_level(uid, next_level)
        unlocked_text = f"\n🔓 <b>Открыт уровень {next_level}!</b> Возвращайся в меню."
    elif next_level not in levels:
        unlocked_text = "\n👑 Это был последний уровень — ты выпускник Школы Грязнулек!"
    else:
        unlocked_text = ""

    review = await ask_review(char["prompt"], g["history"])
    head = (
        f"🏆 <b>Уровень {char['level']} пройден!</b>\n"
        f'{char["emoji"]} {char["name"]} растаяла. Очки за диалог: {g["score"]}\n'
        f"{unlocked_text}"
    )
    await message.answer(head + "\n\n📋 <b>Разбор от тренера:</b>\n" + (review or "Разбор не готов, но ты молодец!"), reply_markup=back_kb())


async def main() -> None:
    db.init()
    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()

    dp.message.register(cmd_start, CommandStart())
    dp.message.register(cmd_menu, Command("menu"))
    dp.message.register(cmd_progress, Command("progress"))
    dp.message.register(cmd_quit, Command("quit"))

    dp.callback_query.register(cb_menu, F.data == "menu")
    dp.callback_query.register(cb_play, F.data == "play")
    dp.callback_query.register(cb_stats, F.data == "stats")
    dp.callback_query.register(cb_rules, F.data == "rules")
    dp.callback_query.register(cb_locked, F.data == "locked")
    dp.callback_query.register(cb_char, F.data.startswith("char:"))

    dp.message.register(game_message, Game.playing)

    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)
    log.info("Бот запущен")


if __name__ == "__main__":
    asyncio.run(main())
