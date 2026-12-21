"""Mises à jour : Finanza demande à GitHub (dépôt public, sans compte) s'il existe une version plus récente.

L'utilisateur est prévenu dans l'app. Mise à jour automatique (réglable dans Réglages › Mises à jour) : elle s'installe
quand Finanza n'a pas servi depuis 30 minutes, jamais pendant qu'on l'utilise. L'installateur téléchargé doit venir des
Releases du dépôt et avoir l'empreinte SHA-256 publiée par GitHub, sinon il est refusé."""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Callable, Optional

from . import __version__

REPO = os.environ.get("FINANZA_REPO", "Charly-IT/Finanza-public")
API = f"https://api.github.com/repos/{REPO}/releases/latest"
CHECK_EVERY_S = 6 * 3600
IDLE_S = 1800
UA = {"User-Agent": "Finanza-updater", "Accept": "application/vnd.github+json"}


def parse_version(v: str) -> tuple[int, ...]:
    m = re.match(r"^v?(\d+)\.(\d+)\.(\d+)", str(v or "").strip())
    return tuple(int(x) for x in m.groups()) if m else (0, 0, 0)


def newer(remote: str, local: str = __version__) -> bool:
    return parse_version(remote) > parse_version(local)


def _get_json(url: str):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=15) as r:
        return json.loads(r.read().decode("utf-8"))


def installed() -> bool:
    """Vrai pour une installation faite par l'installateur Windows (le lanceur le signale)."""
    return os.environ.get("FINANZA_INSTALLED") == "1" and sys.platform == "win32"


def latest(get: Callable = _get_json) -> dict:
    rel = get(API)
    tag = str(rel.get("tag_name") or "")
    setup = next((a for a in rel.get("assets") or [] if re.fullmatch(r"Finanza-Setup-[\w.]+\.exe", a.get("name", ""))), None)
    digest = (setup or {}).get("digest") or ""
    return {"version": tag.lstrip("v"), "notes": str(rel.get("body") or "")[:4000], "url": rel.get("html_url"),
            "published": rel.get("published_at"),
            "setup": {"name": setup["name"], "url": setup["browser_download_url"], "size": setup.get("size"),
                      "sha256": digest.split(":", 1)[1] if digest.startswith("sha256:") else None} if setup else None}


class Updater:
    def __init__(self, db, get: Callable = _get_json):
        self.db, self.get = db, get
        self.last_use = time.time()

    def auto(self, on=None) -> bool:
        if on is not None:
            self.db.kv_set("update_auto", bool(on))
        return bool(self.db.kv_get("update_auto", True))

    def tick(self) -> bool:
        """Tâche de fond : installe la nouvelle version si Finanza n'est pas utilisé. Une version qui a échoué n'est retentée que 3 jours après."""
        if not installed() or not self.auto() or time.time() - self.last_use < IDLE_S:
            return False
        st = self.status()
        old = self.db.kv_get("update_started", None) or {}
        if not st.get("can_install") or (old.get("to") == st["latest"] and time.time() - old.get("at", 0) < 3 * 86400):
            return False
        self.install()
        return True

    def status(self, force: bool = False) -> dict:
        info = self.db.cache_get("update:latest", 0 if force else CHECK_EVERY_S)
        err = None
        if info is None:
            try:
                info = latest(self.get)
                self.db.cache_set("update:latest", info)
            except Exception as exc:                    # hors ligne, GitHub indisponible : on garde la dernière réponse
                info = self.db.cache_get("update:latest", 10 ** 9)
                err = "GitHub ne répond pas pour le moment."
                if info is None:
                    return {"current": __version__, "available": False, "error": err, "can_install": False}
        avail = newer(info.get("version") or "")
        return {"current": __version__, "latest": info.get("version"), "available": avail, "auto": self.auto(), "notes": info.get("notes"),
                "url": info.get("url"), "published": info.get("published"), "error": err,
                "can_install": avail and installed() and bool(info.get("setup") and info["setup"].get("sha256"))}

    def install(self) -> dict:
        """Télécharge l'installateur, vérifie son empreinte, le lance, puis Finanza s'arrête pour le laisser travailler."""
        st = self.status(force=True)
        if not st["available"]:
            raise ValueError("Tu as déjà la dernière version.")
        if not installed():
            raise ValueError("Mise à jour automatique réservée à la version installée : télécharge la nouvelle version sur GitHub.")
        info = self.db.cache_get("update:latest", 10 ** 9) or {}
        s = info.get("setup") or {}
        prefix = f"https://github.com/{REPO}/releases/download/"
        if not s.get("url", "").startswith(prefix) or not s.get("sha256"):
            raise ValueError("Installateur introuvable ou sans empreinte : mise à jour refusée.")
        dest = Path(tempfile.gettempdir()) / s["name"]
        h = hashlib.sha256()
        with urllib.request.urlopen(urllib.request.Request(s["url"], headers={"User-Agent": UA["User-Agent"]}), timeout=120) as r, \
                open(dest, "wb") as f:
            for chunk in iter(lambda: r.read(1 << 16), b""):
                h.update(chunk)
                f.write(chunk)
        if h.hexdigest() != s["sha256"].lower():
            dest.unlink(missing_ok=True)
            raise ValueError("Empreinte de l'installateur incorrecte : mise à jour refusée.")
        flags = 0x00000008 | 0x00000200          # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
        subprocess.Popen([str(dest), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS"], creationflags=flags, close_fds=True)
        self.db.kv_set("update_started", {"to": st["latest"], "at": time.time()})
        return {"ok": True, "to": st["latest"]}
