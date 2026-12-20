"""Dossier surveillé : les relevés téléchargés depuis la banque sont importés tout seuls.

Une règle = un dossier (par exemple Téléchargements), un compte, et un bout du nom de fichier (facultatif) pour reconnaître
les relevés de ce compte. Toutes les 2 minutes, Finanza lit les nouveaux fichiers CSV de ce dossier : les opérations vont
dans le budget, et le solde du compte est mis à jour quand le relevé le donne. Finanza ne modifie ni ne supprime jamais
les fichiers."""
from __future__ import annotations

import base64
import hashlib
import secrets
import time
from pathlib import Path
from typing import Optional

from .budget import MAX_FILE, read_statement
from .db import Database

EXTS = (".csv", ".txt")
MAX_RULES = 10
MAX_FILES = 400          # fichiers regardés par dossier (les plus récents)
MAX_AGE = 120 * 86400    # un fichier plus vieux que 4 mois n'est pas un relevé à importer
LOG_MAX = 40


def downloads() -> str:
    """Dossier Téléchargements de l'utilisateur (Windows le nomme « Downloads » sur le disque, quelle que soit la langue)."""
    p = Path.home() / "Downloads"
    return str(p if p.is_dir() else Path.home())


def _folder(v) -> Path:
    s = str(v or "").strip().strip('"')
    if not s:
        raise ValueError("Indique un dossier.")
    p = Path(s).expanduser()
    if not p.is_absolute() or not p.is_dir():
        raise ValueError("Dossier introuvable.")
    return p.resolve()


def _pattern(v) -> str:
    s = str(v or "").strip().lower()
    if len(s) > 40:
        raise ValueError("40 caractères au plus pour le nom du fichier.")
    return s


class Watch:
    def __init__(self, db: Database, budget, accounts):
        self.db, self.bud, self.acc = db, budget, accounts

    def _st(self) -> dict:
        return self.db.kv_get("watch", None) or {"rules": [], "seen": {}, "log": []}

    def _save(self, st: dict) -> None:
        self.db.kv_set("watch", st)

    def state(self) -> dict:
        st = self._st()
        names = {a["id"]: a["name"] for a in self.acc.list(archived=True)}
        rules = [{**r, "account_name": names.get(r["account"], "Compte supprimé")} for r in st["rules"]]
        return {"rules": rules, "log": st["log"][:LOG_MAX], "downloads": downloads()}

    def _files(self, folder: Path, pattern: str) -> list[Path]:
        try:
            fs = [f for f in folder.iterdir() if f.is_file() and f.suffix.lower() in EXTS and pattern in f.name.lower()]
        except OSError:
            return []
        now = time.time()
        fs = [f for f in fs if now - f.stat().st_mtime < MAX_AGE and f.stat().st_size <= MAX_FILE]
        fs.sort(key=lambda f: f.stat().st_mtime, reverse=True)
        return fs[:MAX_FILES]

    @staticmethod
    def _read(f: Path) -> tuple[str, bytes]:
        raw = f.read_bytes()
        return hashlib.sha256(raw).hexdigest(), raw

    def preview(self, body: dict) -> dict:
        """Les relevés que la règle reconnaîtrait dans ce dossier, sans rien importer."""
        folder, pattern = _folder(body.get("folder")), _pattern(body.get("pattern"))
        out = []
        for f in self._files(folder, pattern)[:30]:
            try:
                st = read_statement(f.read_bytes())
            except (ValueError, OSError):
                continue
            out.append({"name": f.name, "rows": len(st["rows"]), "from": min(r["date"] for r in st["rows"]),
                        "to": max(r["date"] for r in st["rows"]), "balance": st.get("balance")})
        return {"folder": str(folder), "files": out}

    def add(self, body: dict) -> dict:
        folder, pattern = _folder(body.get("folder")), _pattern(body.get("pattern"))
        aid = str(body.get("account") or "")
        a = next((x for x in self.acc.list() if x["id"] == aid), None)
        if not a:
            raise ValueError("Choisis le compte de ces relevés.")
        st = self._st()
        if len(st["rules"]) >= MAX_RULES:
            raise ValueError(f"{MAX_RULES} règles au plus.")
        if any(r["folder"] == str(folder) and r["pattern"] == pattern for r in st["rules"]):
            raise ValueError("Ce dossier est déjà surveillé avec ce nom de fichier.")
        r = {"id": "w" + secrets.token_hex(4), "folder": str(folder), "pattern": pattern, "account": aid,
             "balance": bool(body.get("balance", True)) and not a.get("linked"), "created": int(time.time())}
        if not body.get("existing"):                     # les fichiers déjà là ne sont pas importés, sauf demande
            for f in self._files(folder, pattern):
                try:
                    st["seen"][self._read(f)[0]] = {"name": f.name, "at": int(time.time()), "skip": True}
                except OSError:
                    pass
        st["rules"].append(r)
        self._save(st)
        self.scan()
        return self.state()

    def delete(self, rid: str) -> dict:
        st = self._st()
        n = len(st["rules"])
        st["rules"] = [r for r in st["rules"] if r["id"] != rid]
        if len(st["rules"]) == n:
            raise KeyError(rid)
        self._save(st)
        return self.state()

    def scan(self) -> int:
        """Importe les nouveaux relevés. Renvoie le nombre d'opérations ajoutées."""
        st = self._st()
        if not st["rules"]:
            return 0
        total = 0
        accounts = {a["id"]: a for a in self.acc.list()}
        # les règles avec un nom de fichier passent d'abord : elles sont plus précises que « tout le dossier »
        for r in sorted(st["rules"], key=lambda r: not r["pattern"]):
            if r["account"] not in accounts:
                continue
            for f in self._files(Path(r["folder"]), r["pattern"]):
                try:
                    h, raw = self._read(f)
                except OSError:
                    continue
                if h in st["seen"]:
                    continue
                entry = {"name": f.name, "at": int(time.time())}
                try:
                    stmt = read_statement(raw)
                except ValueError:
                    entry["skip"] = True                 # pas un relevé : on ne le relira pas
                    st["seen"][h] = entry
                    continue
                res = self.bud.import_({"data": base64.b64encode(raw).decode(), "account": r["account"]})
                entry.update({"added": res["added"], "account": r["account"]})
                bal = stmt.get("balance")
                if r.get("balance") and bal and bal.get("date"):
                    last = self.acc.history(r["account"])
                    newest = max((p["date"] for p in last.get("history", [])), default="")
                    if bal["date"] >= newest:
                        self.acc.set_balance(r["account"], {"amount": bal["amount"], "date": bal["date"]})
                        entry["balance"] = bal["amount"]
                st["seen"][h] = entry
                st["log"].insert(0, {**entry, "account_name": accounts[r["account"]]["name"]})
                total += res["added"]
        st["log"] = st["log"][:LOG_MAX]
        if len(st["seen"]) > 3000:                       # on garde les plus récents
            st["seen"] = dict(sorted(st["seen"].items(), key=lambda kv: kv[1]["at"])[-2000:])
        self._save(st)
        return total
