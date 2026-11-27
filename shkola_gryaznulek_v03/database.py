# -*- coding: utf-8 -*-
import sqlite3, json, threading

_lock = threading.Lock()

def _db():
    conn = sqlite3.connect("game.db", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init():
    with _lock:
        conn = _db()
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            name TEXT DEFAULT '',
            current_level INTEGER DEFAULT 1,
            charm INTEGER DEFAULT 0,
            wins INTEGER DEFAULT 0,
            fails INTEGER DEFAULT 0
        );
        """)
        conn.commit()
        conn.close()

def get_user(user_id):
    with _lock:
        conn = _db()
        row = conn.execute("SELECT * FROM users WHERE user_id=?", (user_id,)).fetchone()
        conn.close()
        return dict(row) if row else None

def ensure_user(user_id):
    with _lock:
        conn = _db()
        conn.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
        conn.commit()
        conn.close()

def update_user(user_id, **fields):
    with _lock:
        conn = _db()
        sets = ", ".join(f"{k}=?" for k in fields)
        conn.execute(f"UPDATE users SET {sets} WHERE user_id=?", (*fields.values(), user_id))
        conn.commit()
        conn.close()
