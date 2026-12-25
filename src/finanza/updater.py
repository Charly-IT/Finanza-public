"""Mises à jour, en arrière-plan : Finanza demande à GitHub (dépôt public, sans compte) s'il existe une version plus récente, la
télécharge, vérifie son empreinte, puis l'installe quand personne ne s'en sert (réglable dans Réglages › Mises à jour).
Aucune fenêtre ne s'ouvre ni ne se ferme : la page ouverte se recharge d'elle-même et montre ce qui a changé.

L'installateur sait poser une version de deux façons :
- à chaud, presque toujours : seul le code change. Il est remplacé pendant que Finanza tourne, puis le serveur passe la main à la
  nouvelle version (lanceur.py), qui rend sa place à l'ancienne si elle ne démarre pas ;
- complète, quand les bibliothèques changent : Finanza doit être fermé le temps de l'installation. C'est fait quand aucune fenêtre
  n'est ouverte, ou au moment où l'utilisateur ferme la sienne. Elle range aussi le dossier d'une installation d'avant la 1.15.1.
L'installateur doit venir des Releases du dépôt et avoir l'empreinte SHA-256 publiée par GitHub, sinon il est refusé."""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path
from typing import Callable, Optional

from . import __version__, fenetres

REPO = os.environ.get("FINANZA_REPO", "Charly-IT/Finanza-public")
NAMES = (REPO, REPO.removesuffix("-public"))      # le projet prendra ce nom : GitHub suit l'ancien partout, sauf dans l'adresse des fichiers publiés
API = f"https://api.github.com/repos/{REPO}/releases/latest"
CHECK_EVERY_S = 6 * 3600
IDLE_S = 1800
RETRY_S = 3 * 86400                               # une version qui n'a pas pu s'installer n'est retentée que trois jours après
UA = {"User-Agent": "Finanza-updater", "Accept": "application/vnd.github+json"}

MOTEUR = Path(__file__).resolve().parents[2]      # tout ce que l'installateur pose, sauf Finanza.exe : Python, icônes, langue.txt, ia.txt
RELAIS: Optional[Callable] = None                 # donné par le lanceur : arrête le serveur proprement, puis passe la main ou s'efface
POSE: Optional[Callable[[str], None]] = None      # donné par un autre lanceur que celui de Windows : pose lui-même la version publiée et redémarre
COURANT: Optional["Updater"] = None               # celui de l'app en marche, pour le lanceur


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


def a_plat() -> bool:
    """Installé par la 1.15.0 ou avant : Python est encore étalé à côté de Finanza.exe."""
    return installed() and all((Path(sys.executable).parent / f).exists() for f in ("python312._pth", "finanza.ico"))


def on_disk() -> str:
    """Version du code présent sur le disque : ce n'est plus celle qui tourne juste après une mise à jour à chaud."""
    try:
        m = re.search(r'__version__ = "(.+?)"', (Path(__file__).parent / "__init__.py").read_text(encoding="utf-8"))
        return m[1] if m else __version__
    except OSError:                                                   # dossier en train d'être remplacé
        return __version__


def latest(get: Callable = _get_json) -> dict:
    rel = get(API)
    tag = str(rel.get("tag_name") or "")
    setup = next((a for a in rel.get("assets") or [] if re.fullmatch(r"Finanza-Setup-[\w.]+\.exe", a.get("name", ""))), None)
    digest = (setup or {}).get("digest") or ""
    return {"version": tag.lstrip("v"), "notes": str(rel.get("body") or "")[:4000], "url": rel.get("html_url"),
            "published": rel.get("published_at"),
            "setup": {"name": setup["name"], "url": setup["browser_download_url"], "size": setup.get("size"),
                      "sha256": digest.split(":", 1)[1] if digest.startswith("sha256:") else None} if setup else None}


def _sha(p: Path) -> str:
    with open(p, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


class Updater:
    def __init__(self, db, get: Callable = _get_json, busy: Callable[[], bool] = lambda: False):
        self.db, self.get, self.busy = db, get, busy
        self.last_use = time.time()
        self.data = Path(db.path).parent
        self.calm = threading.RLock()             # tenu par chaque tâche de fond : le relais attend qu'aucune ne soit en cours
        self._one = threading.Lock()              # une seule mise à jour à la fois
        self._retry = 0.0                         # un téléchargement raté n'est pas repris avant une heure
        self._sure: tuple = ()                    # l'installateur déjà vérifié : inutile de le relire toutes les cinq minutes
        self.job: dict = {}                       # avancement, pour la page Réglages › Mises à jour

    def auto(self, on=None) -> bool:
        if on is not None:
            self.db.kv_set("update_auto", bool(on))
        return bool(self.db.kv_get("update_auto", True))

    def known(self) -> str:
        """La nouvelle version déjà repérée, sans rien demander à Internet."""
        v = (self.db.cache_get("update:latest", 10 ** 9) or {}).get("version") or ""
        return v if newer(v) else ""

    def status(self, force: bool = False) -> dict:
        info = self.db.cache_get("update:latest", 0 if force else CHECK_EVERY_S)
        err = None
        if info is None:
            try:
                info = latest(self.get)
                self.db.cache_set("update:latest", info)
            except Exception:                       # hors ligne, GitHub indisponible : on garde la dernière réponse
                info = self.db.cache_get("update:latest", 10 ** 9)
                err = "GitHub ne répond pas pour le moment."
                if info is None:
                    return {"current": __version__, "available": False, "error": err, "can_install": False, "auto": self.auto(), "job": self.job}
        avail = newer(info.get("version") or "")
        can = avail and (POSE is not None or installed() and bool(info.get("setup") and info["setup"].get("sha256")))
        return {"current": __version__, "latest": info.get("version"), "available": avail, "auto": self.auto(), "notes": info.get("notes"),
                "url": info.get("url"), "published": info.get("published"), "error": err, "can_install": can, "job": self.job,
                "quiet": can and self.auto() and not self._failed(info.get("version"))}      # rien à signaler : elle s'installera seule

    # --- préparer : téléchargement et vérification ------------------------------------------------------
    def prepare(self) -> Optional[dict]:
        """La nouvelle version, téléchargée et vérifiée, prête à être posée ; None s'il n'y en a pas.
        C'est celle qui tourne déjà quand il reste le dossier à ranger."""
        st = self.status()
        if not st.get("can_install") and not (st.get("latest") == __version__ and a_plat()):
            return None
        s = (self.db.cache_get("update:latest", 10 ** 9) or {}).get("setup") or {}
        if not s.get("url", "").startswith(tuple(f"https://github.com/{n}/releases/download/" for n in NAMES)) or not s.get("sha256"):
            raise ValueError("Installateur introuvable ou sans empreinte : mise à jour refusée.")
        folder = self.data / "maj"
        dest = folder / s["name"]
        if not self._ok(dest, s["sha256"]):
            folder.mkdir(parents=True, exist_ok=True)
            for old in folder.glob("Finanza-Setup-*"):                 # ceux des versions passées
                old.unlink(missing_ok=True)
            tmp = dest.with_suffix(".tmp")
            self.job = {"step": "download", "pct": 0}
            try:
                with urllib.request.urlopen(urllib.request.Request(s["url"], headers={"User-Agent": UA["User-Agent"]}), timeout=120) as r, \
                        open(tmp, "wb") as f:
                    got = 0
                    for chunk in iter(lambda: r.read(1 << 16), b""):
                        f.write(chunk)
                        got += len(chunk)
                        self.job["pct"] = min(99, round(got / (s.get("size") or 1e9) * 100))
            except OSError as e:
                raise ValueError("Le téléchargement a échoué. Vérifie ta connexion, puis réessaie.") from e
            if _sha(tmp) != s["sha256"].lower():
                tmp.unlink(missing_ok=True)
                raise ValueError("Empreinte de l'installateur incorrecte : mise à jour refusée.")
            tmp.replace(dest)
            self.job = {}
        return {"version": st["latest"], "file": dest, "sha256": s["sha256"]}

    def _ok(self, file: Path, sha256: str) -> bool:
        """Le fichier est là, entier et conforme à l'empreinte publiée."""
        if not file.exists():
            return False
        st = file.stat()
        seen = (str(file), st.st_size, st.st_mtime_ns, sha256)
        if self._sure != seen and _sha(file) == sha256.lower():
            self._sure = seen
        return self._sure == seen

    def _clean(self) -> None:
        """Les installateurs déjà passés ne servent plus."""
        for f in (self.data / "maj").glob("Finanza-Setup-*.exe"):
            v = f.stem.rsplit("-", 1)[-1]
            if not newer(v) and not (v == __version__ and a_plat()):
                f.unlink(missing_ok=True)

    # --- poser ------------------------------------------------------------------------------------------
    def _failed(self, version: str) -> bool:
        """Cette version vient d'échouer, ou l'ancienne a dû être remise parce qu'elle ne démarrait pas."""
        old = self.db.kv_get("update_started", None) or {}
        no = self.data / "maj" / "refusee.txt"
        tried = old.get("to") == version and not old.get("wait") and time.time() - old.get("at", 0) < RETRY_S
        return (tried and (version != __version__ or bool(old.get("full")))) \
            or (no.exists() and no.read_text(encoding="utf-8").strip() == version)

    def _setup(self, file: Path, *args: str) -> subprocess.Popen:
        """Lance l'installateur, invisible, sur le dossier de cette installation."""
        return subprocess.Popen([str(file), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", f"/DIR={Path(sys.executable).parent}", *args],
                                creationflags=0x00000008 | 0x00000200, close_fds=True)      # détaché : il survit à l'arrêt de Finanza

    def apply(self, ready: dict, after: str = "fond") -> str:
        """Pose la version prête : à chaud si possible, sinon complète. after : ce que l'installation complète relance
        (« fond », « fenetre » ou « non »). Rend « relais » (le nouveau code est posé : à lui de servir), « arret »
        (l'installateur attend que Finanza lui laisse la place) ou rien (ce n'est pas le moment)."""
        v = ready["version"]
        self._sure = ()                                                # relu une dernière fois, juste avant d'être lancé
        if not self._ok(ready["file"], ready["sha256"]):
            raise ValueError("Empreinte de l'installateur incorrecte : mise à jour refusée.")
        self.job = {"step": "install"}
        if v != __version__:                                           # sinon elle tourne déjà : il ne reste que le dossier à ranger
            self.db.kv_set("update_started", {"to": v, "at": time.time()})
            try:
                self._setup(ready["file"], "/NOCLOSEAPPLICATIONS", "/MAJ=chaud").wait(timeout=300)
            except subprocess.TimeoutExpired:
                return ""
            if on_disk() == v:
                return "relais"
        if after != "fenetre" and fenetres.ouvertes(self.data):       # les bibliothèques changent : à la fermeture de la fenêtre
            self.db.kv_set("update_started", {"to": v, "at": time.time(), "wait": True})
            self.job = {}
            return ""
        self.db.kv_set("update_started", {"to": v, "at": time.time(), "full": True})
        self._setup(ready["file"], "/CLOSEAPPLICATIONS", f"/RELANCE={after}")
        return "arret"

    def _pose(self, v: str) -> bool:
        """Un autre lanceur s'en charge ; s'il refuse, cette version continue."""
        with self.db.lock:
            self.db.kv_set("update_started", {"to": v, "at": time.time()})
        self.job = {"step": "install"}
        POSE(v)
        return True

    def _go(self, how: str) -> None:
        """Ce processus a fini son travail : il s'arrête, sans couper une tâche de fond ni une page en train de lire.
        On n'en revient que si la nouvelle version ne se charge pas : l'ancienne continue alors comme si de rien n'était."""
        held = self.calm.acquire(timeout=30)
        if RELAIS is None:
            os._exit(0)
        if RELAIS(how):
            threading.Event().wait()
        if held:
            self.calm.release()
        self.job = {}

    def tick(self) -> bool:
        """Tâche de fond : prépare la nouvelle version dès sa sortie, la pose quand Finanza ne sert à personne."""
        idle = time.time() - self.last_use
        if POSE is not None and self.auto() and time.time() >= self._retry and idle >= IDLE_S and not self.busy() and not self._one.locked():
            with self._one:
                st = self.status()
                try:
                    return st["available"] and not self._failed(st["latest"]) and self._pose(st["latest"])
                except Exception:
                    self.job, self._retry = {}, time.time() + 3600
                    raise
        if not installed() or self._one.locked():
            return False
        if on_disk() != __version__:                                   # posée par un autre Finanza ouvert sur ce PC
            if idle > 60:
                self._go("relais")
            return False
        self._clean()
        if not self.auto() or time.time() < self._retry:
            return False
        with self._one:
            try:
                ready = self.prepare()
            except Exception:
                self.job, self._retry = {}, time.time() + 3600
                raise
            if not ready or self._failed(ready["version"]) or idle < IDLE_S or self.busy():
                return False
            if (self.db.kv_get("update_started", None) or {}).get("wait") and fenetres.ouvertes(self.data):
                return False
            how = self.apply(ready)
        if how:
            self._go(how)
        return bool(how)

    def at_close(self) -> None:
        """L'utilisateur vient de fermer sa fenêtre et Finanza s'arrête : le meilleur moment pour poser la version prête, ou pour ranger
        le dossier après une mise à jour (même demandée à la main : c'est la fin de celle-ci)."""
        if not installed() or fenetres.session_finit() or not self._one.acquire(timeout=5):
            return
        info = self.db.cache_get("update:latest", 10 ** 9) or {}
        s, v = info.get("setup") or {}, info.get("version") or ""
        file = self.data / "maj" / (s.get("name") or "-")
        if (newer(v) and self.auto() or v == __version__ and a_plat()) and on_disk() == __version__ and not self._failed(v) \
                and self._ok(file, s.get("sha256") or ""):
            self.apply({"version": v, "file": file, "sha256": s["sha256"]}, "non")

    def install(self) -> dict:
        """Bouton « Mettre à jour » : tout de suite, en arrière-plan ; l'avancement se lit dans status()["job"]."""
        st = self.status(force=True)
        if not st["available"]:
            raise ValueError("Tu as déjà la dernière version.")
        if not installed() and POSE is None:
            raise ValueError("Mise à jour automatique réservée à la version installée : télécharge la nouvelle version sur GitHub.")
        if not self._one.locked():
            self.job = {"step": "download", "pct": 0}
            threading.Thread(target=self._install, name="finanza-maj", daemon=True).start()
        return {"ok": True, "to": st["latest"]}

    def _install(self) -> None:
        with self._one:
            try:
                if POSE is not None:
                    self._pose(self.status()["latest"])
                    return
                ready = self.prepare()
                how = self.apply(ready, "fenetre" if fenetres.ouvertes(self.data) else "fond") if ready else ""
                if how:
                    self._go(how)
                raise ValueError("La mise à jour n'a pas pu s'installer. Réessaie dans un moment.")
            except Exception as e:                                     # noqa: BLE001
                from .support import note                              # ce module lit celui-ci : importé au dernier moment
                note("mise à jour", e)
                self.job = {"step": "error", "error": str(e) if isinstance(e, ValueError) else "La mise à jour n'a pas pu s'installer. Réessaie dans un moment."}
