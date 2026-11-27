# -*- coding: utf-8 -*-
"""Простое хранилище прогресса в SQLite."""
import sqlite3

from config import DB_PATH


def init() -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                unlocked_level INTEGER DEFAULT 1,
                total_points INTEGER DEFAULT 0,
                wins INTEGER DEFAULT 0
            )"""
        )


def get_user(user_id: int) -> dict:
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute(
            "SELECT unlocked_level, total_points, wins FROM users WHERE user_id = ?", (user_id,)
        ).fetchone()
    if row:
        return {"unlocked_level": row[0], "total_points": row[1], "wins": row[2]}
    return {"unlocked_level": 1, "total_points": 0, "wins": 0}


def save_points(user_id: int, points: int) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """INSERT INTO users (user_id, total_points) VALUES (?, ?)
               ON CONFLICT(user_id) DO UPDATE SET total_points = total_points + ?""",
            (user_id, points, points),
        )
        conn.commit()


def unlock_level(user_id: int, level: int) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """INSERT INTO users (user_id, unlocked_level) VALUES (?, ?)
               ON CONFLICT(user_id) DO UPDATE SET unlocked_level = MAX(unlocked_level, ?)""",
            (user_id, level, level),
        )
        conn.commit()


def add_win(user_id: int) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """INSERT INTO users (user_id, wins) VALUES (?, 1)
               ON CONFLICT(user_id) DO UPDATE SET wins = wins + 1""",
            (user_id,),
        )
        conn.commit()
