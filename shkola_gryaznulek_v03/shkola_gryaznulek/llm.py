# -*- coding: utf-8 -*-
"""
Цепочка нейронок: giga -> pollinations -> openrouter.
Каждый провайдер - функция chat(messages, system) -> str или None.
"""
import json, time, uuid
import requests
import config

DEBUG_LAST_ERRORS = []  # для /debug

def _remember(provider, err):
    DEBUG_LAST_ERRORS.append(f"{provider}: {err}")
    del DEBUG_LAST_ERRORS[:-5]

def debug_info():
    return "\n".join(DEBUG_LAST_ERRORS) or "пока ошибок не было"

# ------------------------------------------------ GigaChat (основной)
_giga_token = {"value": None, "expires": 0}

def _giga_access_token():
    if not config.GIGA_AUTH_KEY:
        raise RuntimeError("GIGA_AUTH_KEY не задан")
    if _giga_token["value"] and time.time() < _giga_token["expires"]:
        return _giga_token["value"]
    r = requests.post(
        "https://ngw.devices.sberbank.ru:9443/api/v2/oauth",
        headers={
            "Authorization": f"Basic {config.GIGA_AUTH_KEY}",
            "RqUID": str(uuid.uuid4()),
            "Content-Type": "application/json",
        },
        json={"scope": "GIGACHAT_API_PERS"},
        timeout=15,
        verify=False,  # у Сбера свой сертификат; для теста отключаем проверку
    )
    r.raise_for_status()
    _giga_token["value"] = r.json()["access_token"]
    _giga_token["expires"] = time.time() + 25 * 60
    return _giga_token["value"]

def giga_chat(system, history, user_msg):
    token = _giga_access_token()
    msgs = [{"role": "system", "content": system}] + history + [{"role": "user", "content": user_msg}]
    r = requests.post(
        "https://gigachat.devices.sberbank.ru/api/v1/chat/completions",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        json={
            "model": config.GIGA_MODEL,
            "messages": msgs,
            "temperature": 0.9,
            "max_tokens": 150,
        },
        timeout=40,
        verify=False,
    )
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]

# ------------------------------------------------ Pollinations (резерв без ключа)
def pollinations_chat(system, history, user_msg):
    payload = {"model": config.POLLINATIONS_MODEL,
               "messages": [{"role": "system", "content": system}] + history + [{"role": "user", "content": user_msg}]}
    r = requests.post("https://text.pollinations.ai/openai",
                      json=payload, timeout=40)
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]

# ------------------------------------------------ OpenRouter (резерв)
def openrouter_chat(system, history, user_msg):
    if not config.OPENROUTER_API_KEY:
        raise RuntimeError("OPENROUTER_API_KEY не задан")
    r = requests.post(
        "https://openrouter.ai/api/v1/chat/completions",
        headers={"Authorization": f"Bearer {config.OPENROUTER_API_KEY}"},
        json={
            "model": config.OPENROUTER_MODEL,
            "messages": [{"role": "system", "content": system}] + history + [{"role": "user", "content": user_msg}],
            "max_tokens": 150,
        },
        timeout=40,
    )
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]

PROVIDERS = {"giga": giga_chat, "pollinations": pollinations_chat, "openrouter": openrouter_chat}

def chat(system, history, user_msg):
    """Пробует провайдеров по цепочке. Возвращает str или None."""
    for name in [p.strip() for p in config.LLM_PROVIDER_CHAIN]:
        fn = PROVIDERS.get(name)
        if not fn:
            continue
        try:
            return fn(system, history, user_msg)
        except Exception as e:
            _remember(name, repr(e)[:300])
    return None

def classify_offense(text):
    """Лёгкая проверка: пошлость/грубость без отдельного запроса."""
    import re
    low = text.lower()
    vulgar = ["\u043f\u0440\u043e\u0441\u0442\u0438\u0442", "сиськ", "грудь", "секс", " раздев", "интим", "нюд"]
    return any(w in low for w in vulgar) or any(b in low for b in __import__("characters").BAD_WORDS)
