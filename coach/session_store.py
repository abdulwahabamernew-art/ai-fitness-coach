"""SQLite persistence for workout sessions."""

from __future__ import annotations

import sqlite3
import threading
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any


class SessionStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._lock, closing(self._connect()) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    exercise TEXT NOT NULL,
                    exercise_name_ar TEXT NOT NULL,
                    reps INTEGER NOT NULL,
                    avg_form_score REAL NOT NULL,
                    calories REAL NOT NULL,
                    duration_sec INTEGER NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def add_session(
        self,
        exercise: str,
        exercise_name_ar: str,
        reps: int,
        avg_form_score: float,
        calories: float,
        duration_sec: int,
    ) -> dict[str, Any]:
        created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._lock, closing(self._connect()) as conn:
            cur = conn.execute(
                """
                INSERT INTO sessions (exercise, exercise_name_ar, reps, avg_form_score, calories, duration_sec, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    exercise,
                    exercise_name_ar,
                    int(reps),
                    round(float(avg_form_score), 1),
                    round(float(calories), 2),
                    int(duration_sec),
                    created_at,
                ),
            )
            conn.commit()
            row_id = cur.lastrowid
        return {
            "id": row_id,
            "exercise": exercise,
            "exercise_name_ar": exercise_name_ar,
            "reps": int(reps),
            "avg_form_score": round(float(avg_form_score), 1),
            "calories": round(float(calories), 2),
            "duration_sec": int(duration_sec),
            "created_at": created_at,
        }

    def list_sessions(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._lock, closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT * FROM sessions ORDER BY id DESC LIMIT ?",
                (max(1, min(200, int(limit))),),
            ).fetchall()
        return [dict(r) for r in rows]

    def clear_sessions(self) -> int:
        with self._lock, closing(self._connect()) as conn:
            cur = conn.execute("DELETE FROM sessions")
            conn.commit()
            return int(cur.rowcount or 0)
