"""IA locale (Ollama, gratuit) : tourne sur ce PC, rien ne part sur internet.

Finanza l'installe et la règle à la demande : téléchargement officiel, signature numérique vérifiée, installation, puis
modèle adapté à la mémoire du PC. Elle sert à classer les opérations que la lecture du libellé (classement.py) ne reconnaît pas
et à résumer la veille du jour, seule, en arrière-plan. Sans elle, Finanza marche pareil."""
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

from .classement import ITEMS, area, flat, home, look, way_of
from .classement import _ACTS as ACTS
from .db import atomic
from .recurrents import merchant, nice
from .updater import MOTEUR

HOST = "http://127.0.0.1:11434"
SETUP = "https://ollama.com/download/OllamaSetup.exe"
SIGNER = "Ollama Inc."
MODELS = (("qwen2.5:1.5b", 0, 1.0), ("qwen2.5:3b", 7, 1.9), ("qwen2.5:7b", 30, 4.7))       # conseillés : (modèle, mémoire minimale en Go, taille en Go)
PLUS = (("qwen3.5:4b", 12, 3.3), ("qwen3.5:9b", 24, 6.6))                                  # plus récents, au choix
NEED_GB = 12                                       # place à garder libre pour installer
AREAS = {"Logement": "logement", "Courses": "courses", "Transports": "transports", "Restaurants": "restaurants", "Loisirs": "loisirs", "Santé": "sante", "Abonnements": "abonnements",
         "Shopping": "shopping", "Impôts et taxes": "impots", "Divers": "divers"}           # dix grands groupes : devant une longue liste, un petit modèle se trompe
HINTS = {"Logement": "loyer, énergie, eau, assurance habitation", "Courses": "supermarché, épicerie, magasin bio, boulangerie, marché",
         "Transports": "carburant, station-service, train, péage, parking, taxi, garage", "Restaurants": "restaurant, café, bar, livraison de repas",
         "Loisirs": "cinéma, salle de sport, fitness, jeux, spectacle, voyage, hôtel", "Santé": "pharmacie, médecin, dentiste, opticien, laboratoire, mutuelle",
         "Abonnements": "téléphone, internet, streaming, logiciel", "Shopping": "vêtements, électronique, bricolage, meubles, achats en ligne",
         "Impôts et taxes": "impôts, amende, taxe", "Divers": "frais bancaires, autre"}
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
        """Le modèle choisi s'il est là, sinon le meilleur des nôtres déjà présent."""
        have = self.models() if have is None else have
        want = self._st().get("model")
        if want and want in (have or []):
            return want
        return next((m for m, _, _ in reversed((*MODELS, *PLUS)) if m in (have or [])), None)

    def status(self) -> dict:
        have, st = self.models(), self._st()
        gb, reco = memory_gb(), pick_model()
        return {"running": have is not None, "model": self.model(have or []), "ready": bool(self.model(have or [])), "enabled": st.get("enabled", True),
                "recommended": reco, "size_gb": next(s for m, _, s in MODELS if m == reco), "memory_gb": round(gb),
                "installable": sys.platform == "win32", "job": self.job, "choices": [{"id": m, "gb": s, "here": m in (have or []), "heavy": gb < need} for m, need, s in (*MODELS, *PLUS)]}

    def save(self, body: dict) -> dict:
        new = {}
        if "enabled" in body:
            new["enabled"] = bool(body["enabled"])
        if "model" in body:
            if body["model"] not in [m for m, _, _ in (*MODELS, *PLUS)]:
                raise ValueError("Modèle inconnu.")
            new["model"] = body["model"]
        self._up(new)
        return self.status()

    @atomic
    def _up(self, new: dict) -> None:
        if new.get("model") and new["model"] != self._st().get("model"):
            self.db.kv_set("ia_tried", [])                 # le nouveau modèle a droit à son essai
        self.db.kv_set("ia", {**self._st(), **new})

    def usable(self) -> bool:
        return self._st().get("enabled", True) and bool(self.model())

    # --- installation ----------------------------------------------------------------------------------
    def install(self, model: str = "") -> dict:
        """Installe ce qui manque. `model` : celui que l'utilisateur a choisi ; il ne remplace le précédent qu'une fois là."""
        if model and model not in [m for m, _, _ in (*MODELS, *PLUS)]:
            raise ValueError("Modèle inconnu.")
        if self.job["state"] in ("download", "verify", "setup", "model"):
            return self.status()
        self.job = {"state": "download", "pct": 0}
        threading.Thread(target=self._install, args=(model,), name="finanza-ia", daemon=True).start()
        return self.status()

    def _install(self, model: str = "") -> None:
        try:
            if self.models() is None and not self._start():
                self._setup()
            model = model or self._st().get("model") or pick_model()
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
            body = {"model": m, "prompt": prompt, "stream": False, "keep_alive": "10m", "options": {"temperature": 0 if fmt else 0.2, "num_predict": tokens, "num_ctx": 4096}}
            if any(m == x for x, _, _ in PLUS):
                body["think"] = False                      # la réponse tout de suite, sans le raisonnement à voix haute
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

    def _one(self, label: str, flip: bool) -> tuple[Optional[str], Optional[str]]:
        names, shots = list(AREAS), SHOTS
        if flip:
            names, shots = names[::-1], SHOTS[::-1]
        head = ("Tu classes une opération bancaire. Dis d'abord en 3 à 6 mots ce que vend ou fait ce commerçant, puis choisis la catégorie. "
                "Si tu ne reconnais pas le nom, ou si c'est un virement à une personne : activite « inconnue », categorie « Inconnu ».\nCatégories :\n"
                + "\n".join(f"- {n} : {HINTS[n]}" for n in names) + "\n- Inconnu\n\nExemples :\n"
                + "".join(f'« {lab} » -> {{"activite": "{act}", "categorie": "{c}"}}\n' for lab, act, c in shots))
        fmt = {"type": "object", "properties": {"activite": {"type": "string"}, "categorie": {"type": "string", "enum": [*names, "Inconnu"]}}, "required": ["activite", "categorie"]}
        r = re.search(r"\{.*\}", self.ask(f"{head}\nOpération : « {label} »\nRéponds en JSON.", fmt, 80), re.S)
        d = json.loads(r.group(0)) if r else {}
        act, group = flat(d.get("activite")), AREAS.get(d.get("categorie"))
        key = look(act, ACTS)
        if not group or group == "divers" or "inconnu" in act or key and (ITEMS[key].kind != "depense" or group not in ITEMS[key].homes):
            return None, None                                          # « divers » ou un avis qui se contredit : elle ne sait pas
        return key, group

    def what(self, label: str) -> tuple[Optional[str], Optional[str]]:
        """Ce que l'IA sait de ce commerçant : (catégorie du catalogue, grand groupe). Elle dit ce qu'il vend et choisit un groupe ; les mots de
        sa réponse, relus par le classement, donnent la catégorie précise. La question est posée deux fois, dans deux ordres : une réponse
        qui change est une réponse inventée."""
        text = {"debit": "PRLV", "vir": "VIR"}.get(way_of(flat(label)), "CB") + " " + nice(label)[:60].upper()
        key, group = self._one(text, False)
        if not group:
            return None, None
        key2, group2 = self._one(text, True)
        return (key if key == key2 else None, group) if group == group2 else (None, None)

    def categorize(self, budget, limit: int = 12) -> int:
        """Classe les dépenses que rien n'a su reconnaître, une question par commerçant. Un doute reste sans catégorie ; un commerçant déjà
        essayé n'est pas redemandé."""
        if not self.usable():
            return 0
        tried, lot = set(self.db.kv_get("ia_tried", None) or []), {}
        for t in budget._tx():
            m = merchant(t["label"]) or t["label"]
            if not t.get("cat") and t["amount"] < 0 and m not in tried and (m in lot or len(lot) < limit):
                lot.setdefault(m, t["label"])
        cats = budget.categories()
        if not lot or not cats:
            return 0
        pick = {}
        for m, label in lot.items():
            try:
                key, group = self.what(label)
            except (ValueError, TypeError):
                continue
            if key and home(cats, key):
                pick[m] = f"k:{key}"
            elif group and (c := area(cats, group)):
                pick[m] = c["id"]
        n = 0
        with self.db.lock:
            for t in (txs := budget._tx()):                 # relu : l'utilisateur a pu classer pendant ce temps
                m = merchant(t["label"]) or t["label"]
                if m in pick and not t.get("cat") and t["amount"] < 0 and (c := budget._real(pick[m])):
                    t["cat"], t["ia"] = c, True
                    n += 1
            self.db.kv_set("tx", txs)
            self.db.kv_set("ia_tried", [*(self.db.kv_get("ia_tried", None) or []), *lot][-5000:])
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
