"""Base SQLite locale : une table clé-valeur (réglages, pages, dispositions) et un cache des sources."""
from __future__ import annotations

import functools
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
PRIVATE = ("sec_", "sync_", "watch_paie", "ia_tried", "auto_refresh_at", "backup_")              # jamais exportés ni écrasés par une restauration
LOCAL = PRIVATE + ("watch", "data_rev", "sources", "alerts", "onboarding", "update_", "coin_ids", "bank", "ia", "veille_", "simu_", "idees", "plan_base", "fond")   # réglages et suivi propres à ce PC


def atomic(fn):
    """Lire, modifier puis écrire d'un seul tenant. Sans cela, une page ouverte et une tâche de fond qui enregistrent en même temps
    effacent l'une le changement de l'autre. Pas de réseau ni de fichier à lire dans une méthode ainsi protégée : toute l'app attendrait."""
    @functools.wraps(fn)
    def run(self, *a, **k):
        with self.db.lock:
            return fn(self, *a, **k)
    return run


def default_data_dir() -> Path:
    """Dossier des données : FINANZA_DATA s'il est défini, sinon ~/.finanza."""
    env = os.environ.get("FINANZA_DATA")
    return Path(env) if env else Path.home() / ".finanza"


class Database:
    def __init__(self, path: str | Path):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.lock = self._lock = threading.RLock()        # le même fil peut le reprendre : une méthode protégée en appelle d'autres
        self.rev = int(time.time())                       # numéro des données : grandit à chaque changement, pour que les pages ouvertes se mettent à jour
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
        raw = json.dumps(value)
        with self._tx() as c:
            if not key.startswith(LOCAL):
                old = c.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
                if old is None or old["value"] != raw:
                    self.rev += 1
            c.execute("INSERT INTO kv(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, raw))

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

    def cache_purge(self) -> None:
        """Oublie les réponses des sources qui ne servent plus : la base grossirait sans fin."""
        now = time.time()
        with self._tx() as c:
            c.execute("DELETE FROM cache WHERE (stored_at < ? AND key LIKE 'an:%') OR (stored_at < ? AND key LIKE 'avis:%') OR (stored_at < ? AND key LIKE 'src:%')",
                      (now - 2 * 86400, now - 8 * 86400, now - 32 * 86400))

    def backup_to(self, dest: str | Path) -> None:
        """Copie cohérente de la base, même pendant qu'elle sert."""
        out = sqlite3.connect(str(dest))
        try:
            with self._lock:
                self._conn.backup(out)
        finally:
            out.close()
