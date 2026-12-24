"""Photo de fond du thème Verre, choisie par l'utilisateur (facultative).

Elle reste dans le dossier des données de ce PC : jamais envoyée, jamais synchronisée. L'interface la réduit avant de l'enregistrer,
ce qui retire aussi la date et le lieu écrits dans le fichier d'origine."""
from __future__ import annotations

import base64
import time
from pathlib import Path
from typing import Optional

from .db import Database

MAX_BYTES = 1_500_000
KINDS = {"webp": "image/webp", "jpg": "image/jpeg"}
DIM_MAX = 85                 # part de noir posée au plus sur une photo claire, en %


def _kind(raw: bytes) -> Optional[str]:
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "webp"
    return "jpg" if raw[:3] == b"\xff\xd8\xff" else None


class Backdrop:
    def __init__(self, db: Database):
        self.db = db
        self.folder = None if db.path == ":memory:" else Path(db.path).parent

    def _file(self) -> Optional[Path]:
        f = self.db.kv_get("fond", None)
        p = self.folder / f"fond-{int(f['v'])}.{f['kind']}" if f and self.folder and f.get("kind") in KINDS else None
        return p if p and p.is_file() else None

    def info(self) -> Optional[dict]:
        """Numéro de la photo (change à chaque nouvelle) et part de noir à poser dessus ; rien sans photo."""
        if not self._file():
            return None
        f = self.db.kv_get("fond", None) or {}
        return {"v": f.get("v"), "d": f.get("d", 0)}

    def get(self) -> tuple[bytes, str]:
        p = self._file()
        if not p:
            raise KeyError("fond")
        return p.read_bytes(), KINDS[p.suffix[1:]]

    def save(self, body: dict) -> Optional[dict]:
        try:
            raw = base64.b64decode(str(body.get("data") or ""), validate=True)
        except ValueError:
            raw = b""
        kind = _kind(raw)
        if not kind:
            raise ValueError("Image illisible. Choisis une photo JPG, PNG ou WebP.")
        if len(raw) > MAX_BYTES:
            raise ValueError("Cette photo est trop lourde.")
        if not self.folder:
            raise ValueError("Aucun dossier où garder la photo.")
        dim, v = min(DIM_MAX, max(0, int(body.get("dim") or 0))), int(time.time() * 1000)
        (self.folder / f"fond-{v}.{kind}").write_bytes(raw)      # le fichier d'abord : une coupure laisse l'ancienne photo en place
        with self.db.lock:
            self.db.kv_set("fond", {"v": v, "d": dim, "kind": kind})
        self._clean()
        return self.info()

    def delete(self) -> None:
        with self.db.lock:
            self.db.kv_set("fond", None)
        self._clean()

    def _clean(self) -> None:
        keep = self._file()
        for p in self.folder.glob("fond-*.*") if self.folder else ():
            if p != keep and p.suffix[1:] in KINDS and p.stem[5:].isdigit():
                try:
                    p.unlink()
                except OSError:                               # encore lue par un autre appareil : la prochaine fois
                    pass
