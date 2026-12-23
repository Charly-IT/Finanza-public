"""IA locale (Ollama, gratuit) : tourne sur ce PC, rien ne part sur internet.

Finanza l'installe et la règle à la demande : téléchargement officiel, signature numérique vérifiée, installation, puis
modèle adapté à la mémoire du PC. Elle sert à classer les opérations sans catégorie et à résumer la veille du jour, seule,
en arrière-plan. Sans elle, Finanza marche pareil, avec ses règles."""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path
from typing import Callable, Optional

from .db import atomic
from .updater import MOTEUR

HOST = "http://127.0.0.1:11434"
SETUP = "https://ollama.com/download/OllamaSetup.exe"
SIGNER = "Ollama Inc."
MODELS = (("qwen2.5:1.5b", 0, 1.0), ("qwen2.5:3b", 7, 1.9), ("qwen2.5:7b", 30, 4.7))       # (modèle, mémoire minimale en Go, taille en Go)
NEED_GB = 12                                       # place à garder libre pour installer
HINTS = {"Logement": "loyer, énergie, eau, assurance habitation", "Courses": "supermarché, épicerie, magasin bio, boulangerie, marché",
         "Transports": "carburant, station-service, train, péage, parking, taxi, garage", "Restaurants": "restaurant, café, bar, livraison de repas",
         "Loisirs": "cinéma, salle de sport, fitness, jeux, spectacle, voyage, hôtel", "Santé": "pharmacie, médecin, dentiste, opticien, laboratoire, mutuelle",
         "Abonnements": "téléphone, internet, streaming, logiciel", "Shopping": "vêtements, électronique, bricolage, meubles, achats en ligne",
         "Impôts et taxes": "impôts, amende, taxe", "Divers": "frais bancaires, autre", "Salaire": "paie versée par un employeur"}
SHOTS = (("CB FITNESS PARK", "salle de sport", "Loisirs"), ("CB GRAND OPTICAL", "opticien, lunettes", "Santé"), ("PRLV TOTAL DIRECT ENERGIE", "fournisseur d'électricité", "Logement"),
         ("CB NATURALIA", "magasin d'alimentation bio", "Courses"), ("PRLV ORANGE", "opérateur de téléphone", "Abonnements"), ("CB OUIGO", "billets de train", "Transports"),
         ("CB CASTORAMA", "magasin de bricolage", "Shopping"), ("CB BRASSERIE DU PARC", "restaurant", "Restaurants"), ("VIR MME MARTIN", "inconnue", "Inconnu"), ("CB QZT 41", "inconnue", "Inconnu"))
NAMES = {"fr": "français", "en": "English", "es": "español", "de": "Deutsch", "it": "italiano", "pt": "português", "nl": "Nederlands"}


def memory_gb() -> float:
    if sys.platform != "win32":
        try:
            return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2 ** 30
        except (ValueError, OSError, AttributeError):
            return 8.0
    import ctypes

    class M(ctypes.Structure):
        _fields_ = [("n", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(k, ctypes.c_ulonglong) for k in "abcdefg"]
    m = M()
    m.n = ctypes.sizeof(M)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.a / 2 ** 30


def pick_model(gb: Optional[float] = None) -> str:
    gb = memory_gb() if gb is None else gb
    return [m for m, need, _ in MODELS if gb >= need][-1]


def _http(path: str, body: Optional[dict] = None, timeout: float = 3.0):
    req = urllib.request.Request(HOST + path, data=json.dumps(body).encode() if body is not None else None, headers={"Content-Type": "application/json"})
    return urllib.request.urlopen(req, timeout=timeout)


class LocalAI:
    def __init__(self, db, http: Callable = _http):
        self.db, self.http = db, http
        self.job: dict = {"state": "idle"}
        self._busy = threading.Lock()                  # une seule demande à la fois : le PC reste fluide

    def _st(self) -> dict:
        return self.db.kv_get("ia", None) or {}

    def models(self) -> Optional[list[str]]:
        """Modèles présents, ou None si Ollama ne répond pas."""
        if os.environ.get("FINANZA_IA") == "off":
            return None
        try:
            with self.http("/api/tags") as r:
                return [m.get("name", "") for m in json.loads(r.read()).get("models", [])]
        except Exception:                               # noqa: BLE001
            return None

    def model(self, have: Optional[list[str]] = None) -> Optional[str]:
        """Le modèle choisi s'il est là, sinon le plus gros des nôtres déjà présent."""
        have = self.models() if have is None else have
        want = self._st().get("model")
        if want and want in (have or []):
            return want
        return next((m for m, _, _ in reversed(MODELS) if m in (have or [])), None)

    def status(self) -> dict:
        have, st = self.models(), self._st()
        reco = pick_model()
        return {"running": have is not None, "model": self.model(have or []), "ready": bool(self.model(have or [])), "enabled": st.get("enabled", True),
                "recommended": reco, "size_gb": next(s for m, _, s in MODELS if m == reco), "memory_gb": round(memory_gb()),
                "installable": sys.platform == "win32", "job": self.job, "choices": [m for m, _, _ in MODELS]}

    def save(self, body: dict) -> dict:
        new = {}
        if "enabled" in body:
            new["enabled"] = bool(body["enabled"])
        if "model" in body:
            if body["model"] not in [m for m, _, _ in MODELS]:
                raise ValueError("Modèle inconnu.")
            new["model"] = body["model"]
        self._up(new)
        return self.status()

    @atomic
    def _up(self, new: dict) -> None:
        self.db.kv_set("ia", {**self._st(), **new})

    def usable(self) -> bool:
        return self._st().get("enabled", True) and bool(self.model())

    # --- installation ----------------------------------------------------------------------------------
    def install(self) -> dict:
        if self.job["state"] in ("download", "verify", "setup", "model"):
            return self.status()
        self.job = {"state": "download", "pct": 0}
        threading.Thread(target=self._install, name="finanza-ia", daemon=True).start()
        return self.status()

    def _install(self) -> None:
        try:
            if self.models() is None and not self._start():
                self._setup()
            model = self._st().get("model") or pick_model()
            if self.model() is None or model not in (self.models() or []):
                self._pull(model)
            self._up({"enabled": True, "model": model})
            self.job = {"state": "done"}
        except Exception as e:                          # noqa: BLE001
            print("IA locale :", repr(e))
            self.job = {"state": "error", "error": str(e) if isinstance(e, ValueError) else "L'installation n'a pas abouti. Vérifie ta connexion et la place libre, puis réessaie."}

    @staticmethod
    def _exe() -> Optional[str]:
        p = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama app.exe"
        return str(p) if p.is_file() else None

    def _wait(self, seconds: int) -> bool:
        for _ in range(seconds):
            if self.models() is not None:
                return True
            time.sleep(1)
        return False

    def _start(self) -> bool:
        """Ollama est installé mais éteint : on le lance."""
        exe = self._exe()
        if not exe:
            return False
        subprocess.Popen([exe, "hide"], creationflags=0x00000008, close_fds=True)
        return self._wait(40)

    def _setup(self) -> None:
        if sys.platform != "win32":
            raise ValueError("Installation automatique disponible sur Windows seulement. Installe Ollama depuis ollama.com, puis reviens ici.")
        tmp = Path(tempfile.mkdtemp(prefix="finanza-ia-"))
        try:
            if shutil.disk_usage(tmp).free < NEED_GB * 2 ** 30:
                raise ValueError(f"Il faut {NEED_GB} Go libres sur le disque pour installer l'IA locale.")
            dest = tmp / "OllamaSetup.exe"
            with urllib.request.urlopen(urllib.request.Request(SETUP, headers={"User-Agent": "Finanza"}), timeout=60) as r, open(dest, "wb") as f:
                total, got = int(r.headers.get("Content-Length") or 0), 0
                for chunk in iter(lambda: r.read(1 << 20), b""):
                    f.write(chunk)
                    got += len(chunk)
                    self.job = {"state": "download", "pct": round(got / total * 100) if total else None}
            if total and got != total:
                raise ValueError("Téléchargement interrompu : réessaie.")
            self.job = {"state": "verify"}
            q = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                                "$s = Get-AuthenticodeSignature -LiteralPath $env:FZ_F; $s.Status; $s.SignerCertificate.GetNameInfo('SimpleName', $false)"],
                               env={**os.environ, "FZ_F": str(dest)}, capture_output=True, text=True, timeout=300, creationflags=0x08000000)
            lines = [x.strip() for x in q.stdout.splitlines() if x.strip()]
            if lines[:2] != ["Valid", SIGNER]:
                raise ValueError("La signature de l'installateur d'Ollama n'est pas valide : installation refusée.")
            self.job = {"state": "setup"}
            subprocess.run([str(dest), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"], timeout=1200, creationflags=0x08000000)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        if not self._wait(30) and not self._start():
            raise ValueError("Ollama est installé mais ne démarre pas : redémarre le PC, puis réessaie.")

    def _pull(self, model: str) -> None:
        self.job = {"state": "model", "pct": 0}
        with self.http("/api/pull", {"model": model}, timeout=600) as r:
            for line in r:
                d = json.loads(line or b"{}")
                if d.get("error"):
                    raise ValueError("Le modèle n'a pas pu être téléchargé : réessaie.")
                if d.get("total"):
                    self.job = {"state": "model", "pct": round((d.get("completed") or 0) / d["total"] * 100)}

    def autostart(self) -> None:
        """Case « IA locale » cochée dans l'installateur : tout s'installe au premier lancement."""
        flag = MOTEUR / "ia.txt"
        if os.environ.get("FINANZA_INSTALLED") == "1" and flag.is_file():
            try:
                flag.unlink()
            except OSError:
                return
            self.install()

    # --- demandes --------------------------------------------------------------------------------------
    def ask(self, prompt: str, fmt: Optional[dict] = None, tokens: int = 500, wait: bool = True) -> str:
        m = self.model()
        if not m:
            raise ValueError("L'IA locale n'est pas prête : installe-la dans Réglages › IA locale.")
        if not self._busy.acquire(blocking=wait):
            raise ValueError("L'IA est déjà occupée.")
        try:
            body = {"model": m, "prompt": prompt, "stream": False, "keep_alive": "10m", "options": {"temperature": 0.2, "num_predict": tokens, "num_ctx": 4096}}
            if fmt:
                body["format"] = fmt
            with self.http("/api/generate", body, timeout=300) as r:
                return str(json.loads(r.read()).get("response") or "").strip()
        except ValueError:
            raise
        except Exception:                               # noqa: BLE001
            raise ValueError("L'IA locale n'a pas répondu. Réessaie.")
        finally:
            self._busy.release()

    def categorize(self, budget, limit: int = 20) -> int:
        """Classe les opérations sans catégorie. Un doute reste sans catégorie ; une opération déjà essayée n'est pas retentée."""
        if not self.usable():
            return 0
        tried = set(self.db.kv_get("ia_tried", None) or [])
        cats = budget.categories()
        lot = [t for t in budget._tx() if not t.get("cat") and t["id"] not in tried][:limit]
        if not lot or not cats:
            return 0
        n = 0
        for sign, kinds in ((-1, ("depense",)), (1, ("revenu",))):
            rows = [t for t in lot if (t["amount"] < 0) == (sign < 0)]
            names = {c["name"]: c["id"] for c in cats if c["kind"] in kinds}
            if not rows or not names:
                continue
            enum = [*names, "Inconnu"]
            fmt = {"type": "object", "properties": {"activite": {"type": "string"}, "categorie": {"type": "string", "enum": enum}}, "required": ["activite", "categorie"]}
            head = ("Tu classes une opération bancaire. Dis d'abord en 3 à 6 mots ce que vend ou fait ce commerçant, puis choisis la catégorie. "
                    "Si tu ne reconnais pas le nom, ou si c'est un virement à une personne : activite « inconnue », categorie « Inconnu ».\nCatégories :\n"
                    + "\n".join(f"- {n}" + (f" : {HINTS[n]}" if n in HINTS else "") for n in enum) + "\n\nExemples :\n"
                    + "".join(f'« {lab} » -> {{"activite": "{act}", "categorie": "{c}"}}\n' for lab, act, c in SHOTS if c in enum))
            pick = {}
            for t in rows:                             # une à une : un petit modèle se trompe de ligne dans une liste
                try:
                    d = json.loads(self.ask(f"{head}\nOpération : « {t['label'][:80]} »\nRéponds en JSON.", fmt, 80))
                except (ValueError, TypeError):
                    continue
                if d.get("categorie") in names and "inconnu" not in str(d.get("activite", "")).lower():
                    pick[t["id"]] = names[d["categorie"]]
            with self.db.lock:
                txs = budget._tx()                      # relu : l'utilisateur a pu classer pendant ce temps
                for t in txs:
                    if t["id"] in pick and not t.get("cat"):
                        t["cat"], t["ia"] = pick[t["id"]], True
                        n += 1
                self.db.kv_set("tx", txs)
        with self.db.lock:
            self.db.kv_set("ia_tried", [*(self.db.kv_get("ia_tried", None) or []), *(t["id"] for t in lot)][-20000:])
        return n

    def brief(self, items: list[dict], lang: str = "fr") -> dict:
        """Résumé du jour à partir des seuls titres : l'IA ne lit pas les articles, et le résumé le dit."""
        lines = "\n".join(f"- {x['title'][:160]} ({x.get('source') or '?'})" for x in items[:14])
        txt = self.ask(f"Voici les titres d'actualité économique du jour :\n{lines}\n\n"
                       f"Résume en 3 phrases courtes, en {NAMES.get(lang, 'français')}, les sujets qui reviennent. Appuie-toi seulement sur ces titres : "
                       "n'invente ni chiffre ni cause, et ne donne aucun conseil d'achat ou de vente. Réponds directement par le résumé.", None, 260)
        txt = re.sub(r"\s+", " ", re.sub(r"[*#`_]+", "", txt)).strip()[:900]
        if len(txt) < 20:
            raise ValueError("L'IA n'a pas réussi à résumer. Réessaie.")
        return {"text": txt, "at": dt.datetime.now().isoformat(timespec="minutes"), "count": min(len(items), 14)}
