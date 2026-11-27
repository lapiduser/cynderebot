# -*- coding: utf-8 -*-
"""Клиент Google Gemini (AI Studio). Использует только aiohttp — без лишних зависимостей."""
import json
import logging

import aiohttp

from config import GEMINI_API_KEY, GEMINI_MODEL

log = logging.getLogger("gemini")
API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"

SYSTEM_JSON = (
    "Формат ответа СТРОГО такой JSON, без markdown и пояснений:\n"
    '{"reply": "твой ответ в роли", "mood_delta": число от -10 до 10}\n'
    "mood_delta показывает, как слова пользователя повлияли на твоё настроение: "
    "плюс за вежливость, юмор, интерес; минус за грубость, скуку, пошлость, игнор твоих вопросов. "
    "0 — нейтрально."
)


async def ask(system_prompt: str, history: list[dict], extra_note: str = "") -> dict:
    """Возвращает {"reply": str, "mood_delta": int}. При ошибке возвращает reply=None."""
    if not GEMINI_API_KEY or GEMINI_API_KEY.startswith("СЮДА"):
        return {"reply": None, "mood_delta": 0}

    contents = []
    for msg in history:
        role = "user" if msg["role"] == "user" else "model"
        contents.append({"role": role, "parts": [{"text": msg["text"]}]})

    if extra_note:
        contents.append({"role": "user", "parts": [{"text": extra_note}]})

    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt + "\n" + SYSTEM_JSON}]},
        "contents": contents,
        "generationConfig": {
            "temperature": 1.0,
            "maxOutputTokens": 300,
            "responseMimeType": "application/json",
        },
    }
    url = API_URL.format(model=GEMINI_MODEL, key=GEMINI_API_KEY)

    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=45)) as resp:
                data = await resp.json()
                if resp.status != 200:
                    log.error("Gemini error %s: %s", resp.status, data)
                    return {"reply": None, "mood_delta": 0}
                text = data["candidates"][0]["content"]["parts"][0]["text"]
                return _parse_json(text)
    except Exception as e:  # noqa: BLE001
        log.exception("Gemini request failed: %s", e)
        return {"reply": None, "mood_delta": 0}


def _parse_json(text: str) -> dict:
    try:
        data = json.loads(text)
        reply = str(data.get("reply", "")).strip()
        delta = int(data.get("mood_delta", 0))
        delta = max(-10, min(10, delta))
        return {"reply": reply or None, "mood_delta": delta}
    except (ValueError, TypeError):
        # если модель ответила не JSON — используем текст как реплику
        clean = text.strip().strip("`").replace("json\n", "").strip()
        return {"reply": clean or None, "mood_delta": 0}


REVIEW_PROMPT = """
Ты — тренер по общению из «Школы Грязнулек». Проанализируй диалог пользователя с девушкой.
Оцени: искренность, юмор, умение слушать, реакцию на настроение, грубость и шаблонность.
Дай разбор на 3-5 коротких пунктов с эмодзи: что сделано хорошо, что испортило моменты,
и один конкретный совет. Пиши на русском, живо, без воды. Обращайся к пользователю на «вы».
"""

async def ask_review(system_prompt: str, history: list[dict]) -> str | None:
    """Итоговый разбор диалога — обычный текст, без JSON."""
    if not GEMINI_API_KEY or GEMINI_API_KEY.startswith("СЮДА"):
        return None
    contents = []
    for msg in history:
        role = "user" if msg["role"] == "user" else "model"
        contents.append({"role": role, "parts": [{"text": msg["text"]}]})
    contents.append({"role": "user", "parts": [{"text": "Дай итоговый разбор диалога."}]})

    payload = {
        "systemInstruction": {"parts": [{"text": REVIEW_PROMPT}]},
        "contents": contents,
        "generationConfig": {"temperature": 0.8, "maxOutputTokens": 400},
    }
    url = API_URL.format(model=GEMINI_MODEL, key=GEMINI_API_KEY)
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=45)) as resp:
                data = await resp.json()
                if resp.status != 200:
                    log.error("Gemini review error %s: %s", resp.status, data)
                    return None
                return data["candidates"][0]["content"]["parts"][0]["text"].strip()
    except Exception as e:  # noqa: BLE001
        log.exception("Gemini review failed: %s", e)
        return None
