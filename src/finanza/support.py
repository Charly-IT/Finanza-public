"""Signaler un problème : prépare un rapport technique que l'utilisateur relit, puis envoie lui-même sur GitHub.

Finanza n'envoie rien. Le rapport ne contient ni montant, ni nom, ni compte, ni chemin de fichier : d'une erreur, seuls le type
et l'endroit du code sont retenus, jamais le message (il pourrait citer une donnée)."""
from __future__ import annotations

import os
import platform
import sys
import time
import traceback
from collections import deque
from pathlib import Path

from . import __version__
from .updater import REPO

ISSUES = f"https://github.com/{REPO}/issues"
_HERE = Path(__file__).resolve().parent
_LOG: deque = deque(maxlen=12)                  # en mémoire seulement : vidé à chaque redémarrage


def note(where: str, exc: BaseException) -> None:
    """Retient une erreur : quand, où dans le code de Finanza, quel type."""
    spot = ""
    for f in reversed(traceback.extract_tb(exc.__traceback__)):
        try:
            spot = f"{Path(f.filename).resolve().relative_to(_HERE).as_posix()}:{f.lineno}"
            break
        except ValueError:                       # bibliothèque ou Python : on remonte jusqu'au code de Finanza
            continue
    rec = {"where": where[:60], "type": type(exc).__name__, "at": spot}
    for old in _LOG:
        if all(old[k] == v for k, v in rec.items()):
            old["n"] += 1
            old["t"] = int(time.time())
            return
    _LOG.append({**rec, "n": 1, "t": int(time.time())})


def report(ws, sources) -> dict:
    p = ws.profile()
    return {"issues": ISSUES, "version": __version__, "installed": os.environ.get("FINANZA_INSTALLED") == "1",
            "system": f"{platform.system()} {platform.release()} ({platform.version()})", "python": sys.version.split()[0],
            "lang": p["lang"], "country": p["country"],
            "sources_down": [s["id"] for s in sources.list() if s["installed"] and s["last_error"] and (s["error_at"] or 0) > (s["last_ok"] or 0)],
            "errors": list(_LOG)}
