"""Sauvegardes : une copie automatique par jour (les 30 dernières gardées), des copies à la demande, l'export
dans un fichier pour changer de PC, et la restauration. Avant toute restauration, l'état actuel est sauvegardé.

Les réglages de sécurité (code, appareils, sessions) ne voyagent jamais : chaque PC garde les siens."""
from __future__ import annotations

import datetime as dt
import json
import re
import sqlite3
from pathlib import Path
from typing import Optional

from . import __version__
from .db import Database

KEEP_AUTO = 30
NAME_RE = re.compile(r"finanza-\d{4}-\d{2}-\d{2}(-\d{6})?(-manuel|-avant-restauration)?\.db")
PRIVATE = ("sec_", "sync_", "watch_paie", "ia_tried", "auto_refresh_at", "backup_")              # jamais exportés ni écrasés par une restauration
KINDS = {"": "Automatique", "-manuel": "Manuelle", "-avant-restauration": "Avant restauration"}


def _private(key: str) -> bool:
    return key.startswith(PRIVATE)


class Backups:
    def __init__(self, db: Database, folder: Optional[Path] = None):
        self.db = db
        self.folder = Path(folder) if folder else (Path(db.path).parent / "sauvegardes" if db.path != ":memory:" else None)

    def _dir(self) -> Path:
        if not self.folder:
            raise ValueError("Pas de dossier de sauvegarde.")
        self.folder.mkdir(parents=True, exist_ok=True)
        return self.folder

    # --- copies de la base ------------------------------------------------------------------------
    def _make(self, suffix: str) -> dict:
        now = dt.datetime.now()
        stamp = now.strftime("%Y-%m-%d") if not suffix else now.strftime("%Y-%m-%d-%H%M%S")
        path = self._dir() / f"finanza-{stamp}{suffix}.db"
        tmp = path.with_suffix(".tmp")
        self.db.backup_to(tmp)
        tmp.replace(path)
        return self._info(path)

    def auto(self) -> Optional[dict]:
        """Copie du jour si elle n'existe pas encore, puis ménage (30 copies automatiques au plus)."""
        if not self.folder:
            return None
        today = dt.date.today().isoformat()
        if (self._dir() / f"finanza-{today}.db").exists():
            return None
        info = self._make("")
        autos = sorted(p for p in self._dir().glob("finanza-????-??-??.db"))
        for old in autos[:-KEEP_AUTO]:
            old.unlink(missing_ok=True)
        return info

    def create(self) -> dict:
        return self._make("-manuel")

    def _info(self, p: Path) -> dict:
        m = NAME_RE.fullmatch(p.name)
        st = p.stat()
        return {"name": p.name, "size": st.st_size, "at": int(st.st_mtime), "kind": KINDS.get(m.group(2) or "", "") if m else ""}

    def list(self) -> dict:
        items = []
        if self.folder and self.folder.exists():
            items = sorted((self._info(p) for p in self.folder.glob("finanza-*.db") if NAME_RE.fullmatch(p.name)),
                           key=lambda x: x["at"], reverse=True)
        return {"folder": str(self.folder or ""), "keep": KEEP_AUTO, "items": items}

    def _path(self, name: str) -> Path:
        if not NAME_RE.fullmatch(name or ""):
            raise ValueError("Nom de sauvegarde invalide.")
        p = self._dir() / name
        if not p.exists():
            raise KeyError(name)
        return p

    def delete(self, name: str) -> dict:
        self._path(name).unlink()
        return self.list()

    # --- export / restauration -----------------------------------------------------------------------
    def _rows(self) -> dict:
        with self.db._lock:
            rows = self.db._conn.execute("SELECT key, value FROM kv").fetchall()
        return {r["key"]: json.loads(r["value"]) for r in rows if not _private(r["key"])}

    def export(self) -> dict:
        return {"app": "Finanza", "format": 1, "version": __version__,
                "exported": dt.datetime.now().isoformat(timespec="seconds"), "data": self._rows()}

    def _replace(self, data: dict) -> int:
        if not isinstance(data, dict) or not data:
            raise ValueError("Ce fichier ne contient aucune donnée Finanza.")
        self._make("-avant-restauration")
        with self.db._tx() as c:
            for (k,) in c.execute("SELECT key FROM kv").fetchall():
                if not _private(k):
                    c.execute("DELETE FROM kv WHERE key=?", (k,))
            for k, v in data.items():
                if isinstance(k, str) and not _private(k):
                    c.execute("INSERT INTO kv(key,value) VALUES(?,?)", (k, json.dumps(v)))
            c.execute("DELETE FROM cache")
        return len(data)

    def import_(self, doc) -> dict:
        if not isinstance(doc, dict) or doc.get("app") != "Finanza" or not isinstance(doc.get("data"), dict):
            raise ValueError("Ce fichier n'est pas un export Finanza.")
        if int(doc.get("format", 0)) > 1:
            raise ValueError("Cet export vient d'une version plus récente de Finanza : mets Finanza à jour d'abord.")
        n = self._replace(doc["data"])
        return {"restored": n, "from": doc.get("exported")}

    def restore(self, name: str) -> dict:
        p = self._path(name)
        src = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
        try:
            rows = src.execute("SELECT key, value FROM kv").fetchall()
        except sqlite3.DatabaseError:
            raise ValueError("Cette sauvegarde est illisible.")
        finally:
            src.close()
        n = self._replace({k: json.loads(v) for k, v in rows if not _private(k)})
        return {"restored": n, "from": name}
