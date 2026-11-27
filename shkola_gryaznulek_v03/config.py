# -*- coding: utf-8 -*-
import os

BOT_TOKEN = os.getenv("BOT_TOKEN", "")

# Цепочка нейронок: пробуем по порядку, если одна не отвечает.
# GigaChat - основной (365 млн токенов бесплатно на год для физлиц).
LLM_PROVIDER_CHAIN = os.getenv("LLM_PROVIDER_CHAIN", "giga,pollinations,openrouter").split(",")

# GigaChat (developers.sber.ru -> создать ключ -> скопировать Authorization key)
GIGA_AUTH_KEY = os.getenv("GIGA_AUTH_KEY", "")
GIGA_MODEL = os.getenv("GIGA_MODEL", "GigaChat-2")

# OpenRouter (openrouter.ai -> Keys)
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "google/gemma-3-27b-it:free")

# Pollinations - без ключа, резерв
POLLINATIONS_MODEL = os.getenv("POLLINATIONS_MODEL", "openai")

# Данные
DB_PATH = os.getenv("DB_PATH", "game.db")
