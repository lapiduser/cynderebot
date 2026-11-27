import os

BOT_TOKEN = os.getenv("BOT_TOKEN", "СЮДА_ВСТАВЬ_ТОКЕН_ОТ_BOTFATHER")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "СЮДА_ВСТАВЬ_КЛЮЧ_ИЗ_AI_STUDIO")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
DB_PATH = os.getenv("DB_PATH", "school.db")

# Настройки игры
POINTS_TO_PASS = 10          # сколько очков нужно, чтобы пройти уровень
MAX_HISTORY = 16             # сколько последних сообщений держим в контексте
MOOD_CRITICAL = 20           # ниже этого значения девушка "закрывается"
