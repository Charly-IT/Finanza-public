"""Base SQLite locale : une table clé-valeur (réglages, pages, dispositions) et un cache des sources."""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, value TEXT NOT NULL, stored_at REAL NOT NULL);
"""


def default_data_dir() -> Path:
    """Dossier des données : FINANZA_DATA s'il est défini, sinon ~/.finanza."""
    env = os.environ.get("FINANZA_DATA")
    return Path(env) if env else Path.home() / ".finanza"


class Database:
    def __init__(self, path: str | Path):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.executescript(SCHEMA)
            self._conn.commit()

    @contextmanager
    def _tx(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            try:
                yield self._conn
                self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def kv_get(self, key: str, default: Any = None) -> Any:
        with self._lock:
            row = self._conn.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
        return default if row is None else json.loads(row["value"])

    def kv_set(self, key: str, value: Any) -> None:
        with self._tx() as c:
            c.execute("INSERT INTO kv(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                      (key, json.dumps(value)))

    def cache_get(self, key: str, max_age_s: float) -> Optional[Any]:
        with self._lock:
            row = self._conn.execute("SELECT value, stored_at FROM cache WHERE key=?", (key,)).fetchone()
        if row is None or time.time() - row["stored_at"] > max_age_s:
            return None
        return json.loads(row["value"])

    def cache_set(self, key: str, value: Any) -> None:
        with self._tx() as c:
            c.execute("INSERT INTO cache(key,value,stored_at) VALUES(?,?,?) "
                      "ON CONFLICT(key) DO UPDATE SET value=excluded.value, stored_at=excluded.stored_at",
                      (key, json.dumps(value), time.time()))

    def cache_clear(self, prefix: str = "") -> None:
        with self._tx() as c:
            c.execute("DELETE FROM cache WHERE key LIKE ?", (prefix + "%",))

    def backup_to(self, dest: str | Path) -> None:
        """Copie cohérente de la base, même pendant qu'elle sert."""
        out = sqlite3.connect(str(dest))
        try:
            with self._lock:
                self._conn.backup(out)
        finally:
            out.close()
