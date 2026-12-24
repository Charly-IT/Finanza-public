"""Synchronisation entre plusieurs PC, sans serveur : par un dossier que tu partages déjà (Syncthing, Drive, Dropbox, clé USB…).

Chaque PC y dépose un seul fichier, chiffré avec ta phrase secrète (scrypt, puis AES-256-GCM) : le service de partage ne peut
rien lire. Toutes les 2 minutes, Finanza relit les fichiers des autres PC et reprend ce qui est plus récent, élément par élément
(un compte, un solde, une opération, un réglage) : deux PC peuvent donc servir le même jour. Si le même élément a changé des
deux côtés, la dernière modification l'emporte.

Restent propres à chaque PC : code, appareils, clés de banque et de plateformes, dossiers surveillés, alertes."""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import socket
import threading
import time
import zlib
from pathlib import Path
from typing import Optional

from .db import LOCAL, atomic

CONF, META = "sync_conf", "sync_meta"
VOLATILE = {"accounts": ("auto",),                 # recalculé par chaque PC : ne compte pas comme une modification
            "~alertes": ("last", "armed", "last_price", "done", "error")}
WHOLE = ("simulateur",)                            # d'un seul bloc : les parties n'ont de sens qu'ensemble
MAGIC = b"FINANZA1"
MAX_FILE = 80_000_000
TOMB_S = 400 * 86400
EXT = ".finanza"


def _is_local(key: str) -> bool:
    return key.startswith(LOCAL)


def _dump(v) -> str:
    return json.dumps(v, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def split(data: dict) -> dict:
    """Découpe les données en éléments fusionnables : {chemin: valeur}. Le chemin est une liste écrite en JSON."""
    out = {}
    for k, v in data.items():
        if k == "balances" and isinstance(v, dict):
            for a, pts in v.items():
                for d, x in pts:
                    out[_dump([k, "b", a, d])] = x
        elif isinstance(v, list) and v and all(isinstance(x, dict) for x in v):
            f = next((f for f in ("id", "ticker") if all(isinstance(x.get(f), str) for x in v) and len({x[f] for x in v}) == len(v)), None)
            if f:
                for x in v:
                    out[_dump([k, "l", f, x[f]])] = x
                if k != "tx":                                # les opérations se rangent par date
                    out[_dump([k, "o", f])] = [x[f] for x in v]
            else:
                out[_dump([k])] = v
        elif isinstance(v, dict) and v and k not in WHOLE:
            for s, x in v.items():
                out[_dump([k, "d", s])] = x
        else:
            out[_dump([k])] = v
    return out


def join(units: dict) -> dict:
    out, order, listes = {}, {}, set()
    for u, v in units.items():
        p = json.loads(u)
        k = p[0]
        if len(p) == 1:
            if k not in listes:
                out.setdefault(k, v)
        elif p[1] == "b":
            out.setdefault(k, {}).setdefault(p[2], []).append([p[3], v])
        elif p[1] == "d":
            if not isinstance(out.get(k), dict):
                out[k] = {}
            out[k][p[2]] = v
        elif p[1] == "o":
            order[k] = (p[2], v)
        else:
            if k not in listes:                              # un ancien contenu entier (liste vide, par exemple) laisse la place aux éléments
                listes.add(k)
                out[k] = []
            out[k].append(v)
    for pts in (out.get("balances") or {}).values():
        pts.sort()
    for k, (f, ids) in order.items():
        pos = {i: n for n, i in enumerate(ids)}
        if isinstance(out.get(k), list):
            out[k].sort(key=lambda x: pos.get(x.get(f), 10 ** 6) if isinstance(x, dict) else 0)
    if isinstance(out.get("tx"), list):
        out["tx"].sort(key=lambda t: t.get("date", ""), reverse=True)
    return out


def _hash(u: str, v) -> str:
    skip = VOLATILE.get(json.loads(u)[0])
    if skip and isinstance(v, dict):
        v = {a: b for a, b in v.items() if a not in skip}
    return hashlib.sha256(_dump(v).encode()).hexdigest()[:16]


def fusion(units: dict, meta: dict, remote: dict, now: int) -> tuple[bool, int]:
    """Réunit les éléments d'ici avec ceux venus d'ailleurs ({chemin: (date, [valeur], ou None si supprimé)}) : la dernière
    modification l'emporte. `units` et `meta` ({chemin: [empreinte, date]}) sont modifiés sur place.
    Renvoie (quelque chose a changé ici depuis le dernier passage, nombre d'éléments repris)."""
    changed, taken = False, 0
    for u, v in units.items():
        h = _hash(u, v)
        if u not in meta or meta[u][0] != h:
            meta[u], changed = [h, max(now, meta[u][1] + 1 if u in meta else 0)], True
    for u in [u for u in meta if u not in units and meta[u][0] is not None]:
        meta[u], changed = [None, max(now, meta[u][1] + 1)], True          # supprimé ici
    for u, (stamp, val) in remote.items():
        h = None if val is None else _hash(u, val[0])
        mine = meta.get(u)
        if mine is None and h is None:
            continue
        if mine and mine[0] == h:
            mine[1] = max(mine[1], stamp)
            continue
        if mine and (mine[1], mine[0] or "") >= (stamp, h or ""):          # même seconde des deux côtés : tous retiennent le même
            continue
        if h is None:
            units.pop(u, None)
        else:
            units[u] = val[0]
        meta[u] = [h, stamp]
        taken += 1
    for u in [u for u, m in meta.items() if m[0] is None and now - m[1] >= TOMB_S]:
        del meta[u]
    return changed, taken


class Sync:
    def __init__(self, db, vault, backups, bump=None):
        self.db, self.vault, self.bk, self.bump = db, vault, backups, bump
        self._keys: dict = {}
        self._mtimes: dict = {}
        self._lock = threading.Lock()

    def _conf(self) -> Optional[dict]:
        return self.db.kv_get(CONF, None)

    # --- chiffrement ---------------------------------------------------------------------------------
    def _key(self, phrase: str, salt: bytes) -> bytes:
        k = hashlib.sha256(salt + phrase.encode()).digest()
        if k not in self._keys:
            self._keys[k] = hashlib.scrypt(phrase.encode(), salt=salt, n=2 ** 15, r=8, p=1, maxmem=2 ** 26, dklen=32)
        return self._keys[k]

    def _seal(self, doc: dict, phrase: str, salt: bytes) -> bytes:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        nonce = os.urandom(12)
        return MAGIC + salt + nonce + AESGCM(self._key(phrase, salt)).encrypt(nonce, zlib.compress(_dump(doc).encode(), 6), MAGIC)

    def _open(self, raw: bytes, phrase: str) -> dict:
        from cryptography.exceptions import InvalidTag
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        if len(raw) < 52 or raw[:8] != MAGIC:
            raise ValueError("Fichier de synchronisation illisible.")
        try:
            z = AESGCM(self._key(phrase, raw[8:24])).decrypt(raw[24:36], raw[36:], MAGIC)
        except InvalidTag:
            raise ValueError("Phrase secrète différente de celle de tes autres PC.")
        d = zlib.decompressobj()
        data = d.decompress(z, 400_000_000)
        if d.unconsumed_tail:
            raise ValueError("Fichier de synchronisation trop gros.")
        return json.loads(data)

    # --- réglage ---------------------------------------------------------------------------------------
    def _others(self, folder: Path, me: str) -> list[Path]:
        try:
            return sorted(p for p in folder.glob("*" + EXT) if p.stem != me and re.fullmatch(r"[0-9a-f]{12}", p.stem) and p.stat().st_size <= MAX_FILE)
        except OSError:
            return []

    def state(self) -> dict:
        c = self._conf()
        if not c:
            return {"on": False, "device": socket.gethostname()[:40]}
        return {"on": True, "folder": c["folder"], "device": c["name"], "at": c.get("at"), "error": c.get("error"), "peers": c.get("peers") or []}

    def look(self, folder: str) -> dict:
        """Avant d'activer : ce dossier contient-il déjà les données d'un autre PC ?"""
        from .watch import _folder
        p = _folder(folder)
        sub = p if p.name == "Finanza-synchro" else p / "Finanza-synchro"
        return {"folder": str(sub), "existing": len(self._others(sub, ""))}

    def enable(self, body: dict) -> dict:
        phrase = str(body.get("phrase") or "")
        if (self.db.kv_get("sync_compte", None) or {}).get("etat") in ("on", "choix"):
            raise ValueError("Tes données suivent déjà ton compte : ce dossier ne servirait à rien.")
        if len(phrase) < 12:
            raise ValueError("Choisis une phrase secrète d'au moins 12 caractères.")
        folder = Path(self.look(str(body.get("folder") or ""))["folder"])
        folder.mkdir(exist_ok=True)
        others = self._others(folder, "")
        docs = [self._open(p.read_bytes(), phrase) for p in others]        # mauvaise phrase : refusée avant tout changement
        me = secrets.token_hex(6)
        mode = body.get("mode") if body.get("mode") in ("reprendre", "fusionner") else "reprendre"
        self.bk._make("-avant-restauration")
        self.vault.put("synchro", {"phrase": phrase})
        with self.db.lock:
            self.db.kv_set(CONF, {"id": me, "name": socket.gethostname()[:40], "folder": str(folder), "salt": os.urandom(16).hex(), "peers": []})
            meta = {}
            if docs:                                          # ce PC rejoint les autres : leurs données l'emportent
                if mode == "reprendre":
                    with self.db._tx() as c:
                        for (k,) in c.execute("SELECT key FROM kv").fetchall():
                            if not _is_local(k):
                                c.execute("DELETE FROM kv WHERE key=?", (k,))
                meta = {u: [_hash(u, v), 0] for u, v in split(self._data()).items()}
            self.db.kv_set(META, meta)
        self._mtimes.clear()
        self.run()
        return self.state()

    def disable(self) -> dict:
        c = self._conf()
        if c:
            try:
                (Path(c["folder"]) / (c["id"] + EXT)).unlink(missing_ok=True)      # seulement le fichier de ce PC
            except OSError:
                pass
        with self.db.lock:
            self.db.kv_set(CONF, None)
            self.db.kv_set(META, None)
        self.vault.drop("synchro")
        return self.state()

    # --- passage ------------------------------------------------------------------------------------------
    def _data(self) -> dict:
        with self.db._lock:
            rows = self.db._conn.execute("SELECT key, value FROM kv").fetchall()
        return {r["key"]: json.loads(r["value"]) for r in rows if not _is_local(r["key"])}

    def run(self) -> int:
        """Lit les autres PC, fusionne, puis dépose l'état de ce PC s'il a changé. Renvoie le nombre d'éléments repris."""
        c = self._conf()
        if not c or not self._lock.acquire(blocking=False):
            return 0
        try:
            phrase = (self.vault.get("synchro") or {}).get("phrase") or ""
            folder = Path(c["folder"])
            if not folder.is_dir():
                raise ValueError("Dossier de synchronisation introuvable : vérifie que le partage est branché.")
            now = int(time.time())
            err, remote, peers = None, {}, {p["id"]: p for p in c.get("peers") or []}
            for p in self._others(folder, c["id"]):
                m = p.stat().st_mtime_ns
                if self._mtimes.get(p.name) == m:
                    continue
                try:
                    doc = self._open(p.read_bytes(), phrase)
                except (ValueError, OSError, zlib.error) as e:       # fichier en cours de copie, ou autre phrase
                    err = str(e) if isinstance(e, ValueError) else "Un fichier de synchronisation est incomplet : nouvel essai dans 2 minutes."
                    continue
                self._mtimes[p.name] = m
                peers[p.stem] = {"id": p.stem, "name": str(doc.get("name") or "PC")[:40], "at": int(doc.get("at") or 0)}
                for u, (stamp, val) in doc["units"].items():
                    stamp = min(int(stamp), now + 300)                # horloge en avance : bornée
                    if not _is_local(json.loads(u)[0]) and (u not in remote or stamp > remote[u][0]):
                        remote[u] = (stamp, val)
            with self.db.lock:                                        # personne n'écrit pendant la fusion
                if not self._conf():                                  # synchronisation arrêtée entre-temps
                    return 0
                units = split(self._data())
                meta = self.db.kv_get(META, None) or {}
                changed, taken = fusion(units, meta, remote, now)
                if taken:
                    before, after = self._data(), join(units)
                    with self.db._tx() as cx:
                        for k in before.keys() - after.keys():
                            cx.execute("DELETE FROM kv WHERE key=?", (k,))
                        for k, v in after.items():
                            if before.get(k) != v:
                                cx.execute("INSERT INTO kv(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (k, json.dumps(v)))
                if taken or changed:
                    self.db.kv_set(META, meta)
            mine_f = folder / (c["id"] + EXT)
            if changed or taken or not mine_f.exists():
                doc = {"name": c["name"], "at": now, "units": {u: [m[1], [units[u]] if m[0] is not None else None] for u, m in meta.items() if m[0] is None or u in units}}
                tmp = folder / (c["id"] + ".tmp")
                tmp.write_bytes(self._seal(doc, phrase, bytes.fromhex(c["salt"])))
                tmp.replace(mine_f)
            self._up(c["id"], at=now, error=err, peers=sorted(peers.values(), key=lambda p: -p["at"]))
            if taken and self.bump:
                self.bump()
            return taken
        except (ValueError, OSError) as e:
            self._up(c["id"], error=str(e) if isinstance(e, ValueError) else "Dossier de synchronisation inaccessible.")
            return 0
        finally:
            self._lock.release()

    @atomic
    def _up(self, me: str, **new) -> None:
        c = self._conf()
        if c and c["id"] == me:                               # arrêtée ou réglée autrement entre-temps : on n'y touche pas
            self.db.kv_set(CONF, {**c, **new})
