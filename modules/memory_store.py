"""History, routines and schedules in one SQLite file."""

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS history (
    id INTEGER PRIMARY KEY AUTOINCREMENT, time INTEGER NOT NULL, source TEXT NOT NULL,
    command TEXT NOT NULL, success INTEGER NOT NULL, message TEXT NOT NULL, actions TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS routines (
    name TEXT PRIMARY KEY COLLATE NOCASE, steps TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, command TEXT NOT NULL, kind TEXT NOT NULL,
    value TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1, approved INTEGER NOT NULL DEFAULT 0,
    last_run INTEGER, last_success INTEGER, last_message TEXT);
"""


class MemoryStore:
    def __init__(self, path: Path, keep: int = 5000) -> None:
        self._lock = threading.Lock()
        self._keep = keep
        path.touch(mode=0o600, exist_ok=True)
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        with self._lock, self._db:
            self._db.executescript(SCHEMA)

    def _read(self, sql: str, *values: Any) -> List[Dict[str, Any]]:
        with self._lock:
            return [dict(row) for row in self._db.execute(sql, values)]

    def _write(self, sql: str, *values: Any) -> sqlite3.Cursor:
        with self._lock, self._db:
            return self._db.execute(sql, values)

    # ----- history

    def add_history(self, source: str, command: str, success: bool, message: str, actions: List[Dict[str, Any]]) -> None:
        self._write("INSERT INTO history (time, source, command, success, message, actions) VALUES (?, ?, ?, ?, ?, ?)",
                    int(time.time()), source, command[:4000], int(success), message[:4000], json.dumps(actions, default=str)[:20000])
        self._write("DELETE FROM history WHERE id <= (SELECT MAX(id) FROM history) - ?", self._keep)

    def history(self, limit: int = 50, search: str = "") -> List[Dict[str, Any]]:
        escaped = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        rows = self._read("SELECT * FROM history WHERE command LIKE ? ESCAPE '\\' ORDER BY id DESC LIMIT ?",
                          f"%{escaped}%", max(1, min(limit, 500)))
        for row in rows:
            row["success"] = bool(row["success"])
            try:
                row["actions"] = json.loads(row["actions"])
            except ValueError:
                row["actions"] = []
        return rows

    def clear_history(self) -> None:
        self._write("DELETE FROM history")

    # ----- routines

    def save_routine(self, name: str, steps: List[str]) -> None:
        self._write("INSERT INTO routines (name, steps) VALUES (?, ?) ON CONFLICT(name) DO UPDATE SET steps = excluded.steps",
                    name, json.dumps(steps))

    def routines(self) -> List[Dict[str, Any]]:
        return [{"name": r["name"], "steps": json.loads(r["steps"])} for r in self._read("SELECT * FROM routines ORDER BY name")]

    def routine(self, name: str) -> Optional[List[str]]:
        rows = self._read("SELECT steps FROM routines WHERE name = ?", name)
        return json.loads(rows[0]["steps"]) if rows else None

    def delete_routine(self, name: str) -> bool:
        return self._write("DELETE FROM routines WHERE name = ?", name).rowcount > 0

    # ----- tasks

    def add_task(self, name: str, command: str, kind: str, value: str, approved: bool) -> int:
        return int(self._write("INSERT INTO tasks (name, command, kind, value, approved) VALUES (?, ?, ?, ?, ?)",
                               name, command, kind, value, int(approved)).lastrowid or 0)

    def tasks(self) -> List[Dict[str, Any]]:
        rows = self._read("SELECT * FROM tasks ORDER BY id")
        for row in rows:
            for name in ("enabled", "approved", "last_success"):
                row[name] = None if row[name] is None else bool(row[name])
        return rows

    def task(self, task_id: int) -> Optional[Dict[str, Any]]:
        return next((t for t in self.tasks() if t["id"] == task_id), None)

    def enable_task(self, task_id: int, enabled: bool) -> None:
        self._write("UPDATE tasks SET enabled = ? WHERE id = ?", int(enabled), task_id)

    def task_ran(self, task_id: int, success: bool, message: str) -> None:
        self._write("UPDATE tasks SET last_run = ?, last_success = ?, last_message = ? WHERE id = ?",
                    int(time.time()), int(success), message[:1000], task_id)

    def delete_task(self, task_id: int) -> bool:
        return self._write("DELETE FROM tasks WHERE id = ?", task_id).rowcount > 0

    def close(self) -> None:
        with self._lock:
            self._db.close()
