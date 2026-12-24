"""Données du compte : l'utilisateur se connecte sur un autre appareil et retrouve tout, sans rien reconnecter.

Tout est chiffré ici avant de partir (AES-256-GCM), avec une clé tirée au hasard. Le serveur de comptes garde le paquet fermé et cette
clé, enfermée deux fois : par le mot de passe et par le code de secours. Il ne reçoit ni l'un ni l'autre : ni lui, ni l'admin, ni
l'hébergeur ne peuvent ouvrir le paquet.

Le paquet contient aussi les clés de banque et de plateformes, d'où « sans rien reconnecter ». Restent propres à chaque appareil : le
code de verrouillage, les appareils autorisés, les dossiers surveillés, les notifications reçues, l'IA locale.

Deux appareils peuvent servir le même jour : la fusion se fait élément par élément, comme pour un dossier partagé (synchro.py)."""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import os
import re
import secrets
import socket
import threading
import time
import unicodedata
import zlib
from typing import Optional

from . import __version__
from .db import atomic
from .synchro import _dump, _hash, _is_local, fusion, join, split

CONF, META = "sync_compte", "sync_cmeta"
CLE, ATTENTE = "compte_cle", "compte_attente"
MAGIC = b"FINANZA2"
FORMAT = 1
ALPHABET = "ABCDEFGHJKMNPQRSTVWXYZ23456789"                    # sans I, L, O, U, 0 ni 1 : le code se recopie sans se tromper
CODE_N = 24
MAX_CLAIR = 400_000_000
ICI = ("compte_finanza", CLE, ATTENTE, "synchro", "finary_pending")              # coffre : ce qui reste sur cet appareil
BANQUE = ("app_id", "app_name", "sessions", "synced_at", "last_sync")
DEPART = ("started_at", "finished_at", "hidden", "steps")
PERSO = ("accounts", "tx", "goals", "dca", "paie", "suivi")    # de quoi dire si cet ordinateur contient déjà quelque chose
VITE, NORMAL, LENT = 90, 300, 1800                             # secondes entre deux passages : après un changement, app ouverte, app en fond
OUBLI = 90                                                     # jours : un appareil qui ne vient plus sort de la liste

COURANT: Optional["Donnees"] = None                            # celles de l'app en marche, pour le lanceur


class Perimee(ValueError):
    """Le paquet ne s'ouvre pas avec la clé de cet appareil."""


# --- chiffrement -----------------------------------------------------------------------------------
def _k(pseudo: str) -> str:
    return pseudo.strip().lower()


def cle_mdp(pseudo: str, password: str) -> bytes:
    """Autre dérivation que la clé de connexion : celle que reçoit le serveur n'ouvre rien."""
    return hashlib.pbkdf2_hmac("sha256", unicodedata.normalize("NFKC", password).encode(), ("finanza-donnees:v1:" + _k(pseudo)).encode(), 600_000)


def nouveau_code() -> str:
    c = "".join(secrets.choice(ALPHABET) for _ in range(CODE_N))
    return "-".join(c[i:i + 4] for i in range(0, CODE_N, 4))


def cle_code(pseudo: str, code: str) -> bytes:
    c = re.sub(r"[^A-Z0-9]", "", str(code or "").upper())
    if len(c) != CODE_N or set(c) - set(ALPHABET):
        raise ValueError("Code de secours incorrect.")
    return hashlib.sha256(f"finanza-secours:v1:{_k(pseudo)}:{c}".encode()).digest()       # 118 bits de hasard : pas besoin de ralentir


def enfermer(kek: bytes, quoi: str, pseudo: str, cle: bytes) -> str:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    n = os.urandom(12)
    return base64.b64encode(n + AESGCM(kek).encrypt(n, cle, f"finanza-cle:{quoi}:{_k(pseudo)}".encode())).decode()


def rouvrir(kek: bytes, quoi: str, pseudo: str, boite: str) -> Optional[bytes]:
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    try:
        raw = base64.b64decode(boite, validate=True)
        return AESGCM(kek).decrypt(raw[:12], raw[12:], f"finanza-cle:{quoi}:{_k(pseudo)}".encode())
    except (InvalidTag, ValueError):
        return None


def fermer(cle: bytes, pseudo: str, doc: dict) -> str:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    n = os.urandom(12)
    return base64.b64encode(MAGIC + n + AESGCM(cle).encrypt(n, zlib.compress(_dump(doc).encode(), 6), MAGIC + _k(pseudo).encode())).decode()


def ouvrir(cle: bytes, pseudo: str, texte: str) -> dict:
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    try:
        raw = base64.b64decode(texte, validate=True)
        if raw[:8] != MAGIC:
            raise Perimee("Données du compte illisibles.")
        z = AESGCM(cle).decrypt(raw[8:20], raw[20:], MAGIC + _k(pseudo).encode())
    except (InvalidTag, ValueError):
        raise Perimee("Données du compte illisibles.") from None
    d = zlib.decompressobj()
    clair = d.decompress(z, MAX_CLAIR)
    if d.unconsumed_tail:
        raise ValueError("Données du compte trop grosses.")
    doc = json.loads(clair)
    if int(doc.get("format", 0)) > FORMAT:
        raise ValueError("Tes données viennent d'une version plus récente de Finanza : mets Finanza à jour sur cet appareil.")
    return doc


# --- gestion ------------------------------------------------------------------------------------------
class Donnees:
    def __init__(self, db, vault, backups, compte, sync=None, bump=None, neuf=None, vu=None):
        self.db, self.v, self.bk, self.compte, self.sync, self.bump = db, vault, backups, compte, sync, bump
        self.neuf = neuf                                       # remet Finanza comme à la première ouverture
        self.vu = vu or time.time                              # dernière fois que quelqu'un s'est servi de l'app
        self._lock = threading.Lock()
        self._passage, self._rev, self._emp, self._clair = 0.0, None, None, ("", {}, frozenset())
        compte.donnees = self

    # --- état -----------------------------------------------------------------------------------------
    def _conf(self) -> Optional[dict]:
        return self.db.kv_get(CONF, None)

    @atomic
    def _up(self, id_: str, **new) -> None:
        c = self._conf()
        if c and c["id"] == id_:                               # déconnecté ou relié autrement entre-temps : on n'y touche pas
            self.db.kv_set(CONF, {**c, **new})

    def _secret(self, nom: str) -> Optional[bytes]:
        try:
            return base64.b64decode((self.v.get(nom) or {}).get("cle") or "") or None
        except ValueError:                                     # base copiée d'un autre PC
            return None

    def state(self) -> dict:
        c, a = self._conf(), self.compte.compte()
        if not a or not c or _k(c["pseudo"]) != _k(a["pseudo"]):
            return {"etat": "off"}
        vieux = (dt.date.today() - dt.timedelta(days=OUBLI)).isoformat()
        app = [{"nom": x.get("nom") or "PC", "vu": x.get("vu"), "ici": i == c["id"]} for i, x in (c.get("appareils") or {}).items()
               if i == c["id"] or str(x.get("vu") or "") >= vieux]
        return {"etat": "attente" if c["etat"] == "choix" and c.get("garder") else c["etat"], "at": c.get("at"), "error": c.get("error"), "note": bool(c.get("note")), "vide": bool(c.get("vide")),
                "attente": bool(c.get("pousse")), "appareils": sorted(app, key=lambda x: (not x["ici"], x["nom"]))}

    def plein(self) -> bool:
        return any(self.db.kv_get(k, None) for k in PERSO)

    def _etat(self) -> dict:
        e = self.compte.appel("GET", "/v1/donnees/etat")
        if not isinstance(e, dict) or not {"version", "taille", "cles"} <= set(e):
            raise ValueError("Le serveur de comptes ne répond pas. Réessaie plus tard.")
        return e

    # --- entrer dans le compte ---------------------------------------------------------------------------
    def entrer(self, pseudo: str, password: str) -> dict:
        """Après une connexion : retrouve la clé des données, ou la crée. Renvoie {"code": …} si un code de secours vient de naître."""
        from .compte import Absent, Conflit
        kek = cle_mdp(pseudo, password)
        try:
            e = self._etat()
        except Absent:                                         # serveur pas encore à jour : le compte marche comme avant
            return {}
        if e["cles"] is None:
            cle, code = os.urandom(32), nouveau_code()
            try:
                self._boites("creer", pseudo, cle, kek, code)
            except Conflit:                                    # un autre appareil vient de le faire
                e = self._etat()
            else:
                self._relier(pseudo, cle, vide=True, note=False)
                return {"code": code}
        cle = rouvrir(kek, "mdp", pseudo, e["cles"]["mdp"])
        if cle is None:                                        # mot de passe remplacé par un code reçu par e-mail : la boîte date de l'ancien
            cle = self._encore_bonne(pseudo, e)
            if cle is None:
                self.v.put(ATTENTE, {"cle": base64.b64encode(kek).decode()})
                c = self._conf()                               # cet appareil suivait déjà ce compte : une fois la clé rouverte, il reprend sans rien demander
                suivait = c if c and c.get("suivi") and _k(c["pseudo"]) == _k(pseudo) else {}
                self._poser_conf(pseudo, "secours", **{k: suivait[k] for k in ("id", "emp", "suivi", "version", "at", "appareils") if k in suivait})
                return {}
            self.compte.appel("PUT", "/v1/donnees/cles", {"mdp": enfermer(kek, "mdp", pseudo, cle)})
        self._relier(pseudo, cle, vide=not e["taille"])
        return {}

    def _encore_bonne(self, pseudo: str, e: dict) -> Optional[bytes]:
        """La clé que cet appareil avait gardée ouvre-t-elle encore le paquet ?"""
        cle, c = self._secret(CLE), self._conf()
        if cle is None or not c or _k(c["pseudo"]) != _k(pseudo) or not e["taille"]:
            return None
        try:
            ouvrir(cle, pseudo, self.compte.paquet()[0])
            return cle
        except ValueError:
            return None

    def _boites(self, action: str, pseudo: str, cle: bytes, kek: bytes, code: str) -> None:
        self.compte.appel("PUT", "/v1/donnees/cles", {"action": action, "mdp": enfermer(kek, "mdp", pseudo, cle),
                                                      "secours": enfermer(cle_code(pseudo, code), "secours", pseudo, cle)})

    @atomic
    def _poser_conf(self, pseudo: str, etat: str, **new) -> dict:
        c = {"id": secrets.token_hex(6), "pseudo": pseudo, "etat": etat, "version": 0, "note": True, "appareils": {}, **new}
        self.db.kv_set(CONF, c)
        return c

    def _relier(self, pseudo: str, cle: bytes, vide: bool, note: bool = True) -> None:
        """La clé est connue : reprend là où cet appareil en était, ou décide de ce qui l'emporte."""
        emp, c = hashlib.sha256(b"finanza" + cle).hexdigest()[:16], self._conf()
        self.v.put(CLE, {"cle": base64.b64encode(cle).decode()})
        self.v.drop(ATTENTE)
        if self.sync is not None and self.sync._conf():
            self.sync.disable()                                # le compte remplace le dossier partagé
        if c and c.get("emp") == emp and c.get("suivi") and _k(c["pseudo"]) == _k(pseudo):
            self._up(c["id"], etat="on", error=None)           # cet appareil suivait déjà ce compte
            self.run(force=True)
            return
        autre = bool(c and c.get("suivi") and _k(c["pseudo"]) != _k(pseudo))
        libre = not self.plein() or (vide and not autre)
        garder = ("ordinateur" if vide else "compte") if libre else None      # rien à perdre d'un côté ou de l'autre : aucune question
        self._poser_conf(pseudo, "choix", emp=emp, vide=vide, note=note, garder=garder)
        if garder:
            self.run(force=True)

    def relier(self, body: dict) -> dict:
        """Compte ouvert avant que les données ne le suivent, ou retirées puis remises : le mot de passe est redemandé."""
        a = self.compte.compte()
        if not a:
            raise ValueError("Connecte-toi d'abord à ton compte.")
        r = self.compte.login({"pseudo": a["pseudo"], "password": body.get("password")})
        if r["donnees"]["etat"] == "off":
            raise ValueError("Le serveur de comptes n'est pas encore prêt pour les données. Réessaie plus tard.")
        return r

    def choisir(self, body: dict) -> dict:
        """« compte » : ses données remplacent celles de cet ordinateur (gardées dans Sauvegardes). « ordinateur » : l'inverse."""
        garder, c = body.get("garder"), self._conf()
        if garder not in ("compte", "ordinateur") or not c or c["etat"] != "choix":
            raise ValueError("Demande invalide.")
        cle = self._secret(CLE)
        if cle is None:
            raise ValueError("Reconnecte-toi à ton compte.")
        with self._lock:
            e = self._etat()
            version, loin = e["version"], {}
            if e["taille"]:
                texte, version = self.compte.paquet()
                loin = self._recus(ouvrir(cle, c["pseudo"], texte))
            if self.plein():
                self.bk._make("-avant-restauration")
            now = int(time.time())
            with self.db.lock:
                avant = self._lire()
                if garder == "compte":
                    units = {u: v[0] for u, (_, v) in loin.items() if v is not None}
                    self._ecrire(avant, join(units))
                    if not loin and self.neuf:
                        self.neuf()
                    units = split(self._lire())
                    meta = {u: [_hash(u, v), loin[u][0] if u in loin and loin[u][1] is not None else now] for u, v in units.items()}
                    meta.update({u: [None, t] for u, (t, v) in loin.items() if v is None})
                else:
                    units = split(avant)
                    apres = lambda u: max(now, loin[u][0] + 1 if u in loin else 0)        # noqa: E731  plus récent que ce que le compte a
                    meta = {u: [_hash(u, v), apres(u)] for u, v in units.items()}
                    meta.update({u: [None, apres(u)] for u in loin if u not in units})
                self.db.kv_set(META, meta)
                self._up(c["id"], etat="on", version=version, suivi=True, vide=False, error=None, pousse=garder == "ordinateur" or not loin)
                self._rev = None
            if self.bump:
                self.bump()
        self.run(force=True)
        return self.compte.state()

    # --- code de secours et mot de passe -----------------------------------------------------------------
    def secours(self, body: dict) -> dict:
        """Mot de passe oublié puis remplacé : le code de secours rouvre les données. Sans lui, on recommence avec celles d'ici."""
        from .compte import Absent
        c, kek = self._conf(), self._secret(ATTENTE)
        if not c or c["etat"] != "secours" or kek is None:
            raise ValueError("Reconnecte-toi à ton compte.")
        p, out = c["pseudo"], {}
        if body.get("recommencer") is True:
            cle, code = os.urandom(32), nouveau_code()
            self._boites("recommencer", p, cle, kek, code)
            self._relier(p, cle, vide=True, note=False)
            out = {"code": code}
        else:
            k = cle_code(p, body.get("code"))
            try:
                e = self._etat()
            except Absent:
                raise ValueError("Le serveur de comptes ne répond pas. Réessaie plus tard.") from None
            cle = rouvrir(k, "secours", p, (e["cles"] or {}).get("secours") or "")
            if cle is None:
                raise ValueError("Code de secours incorrect.")
            self.compte.appel("PUT", "/v1/donnees/cles", {"mdp": enfermer(kek, "mdp", p, cle)})
            self._relier(p, cle, vide=not e["taille"])
        return {**self.compte.state(), **out}

    def _ouvertes(self) -> tuple[dict, bytes]:
        c, cle = self._conf(), self._secret(CLE)
        if not c or c["etat"] not in ("on", "choix") or cle is None:
            raise ValueError("Tes données ne suivent pas ton compte.")
        return c, cle

    def code(self, _body: dict) -> dict:
        """Un nouveau code de secours ; l'ancien ne vaut plus."""
        c, cle = self._ouvertes()
        code = nouveau_code()
        self.compte.appel("PUT", "/v1/donnees/cles", {"secours": enfermer(cle_code(c["pseudo"], code), "secours", c["pseudo"], cle)})
        self._up(c["id"], note=False)
        return {**self.compte.state(), "code": code}

    def note(self, _body: dict) -> dict:
        c = self._conf()
        if c:
            self._up(c["id"], note=True)
        return self.compte.state()

    def boite(self, pseudo: str, ancien: str, nouveau: str) -> Optional[str]:
        """Changement de mot de passe : la clé des données, sortie de l'ancienne boîte et enfermée par le nouveau."""
        from .compte import Absent
        try:
            e = self._etat()
        except Absent:
            return None
        cle = rouvrir(cle_mdp(pseudo, ancien), "mdp", pseudo, e["cles"]["mdp"]) if e["cles"] else None
        return enfermer(cle_mdp(pseudo, nouveau), "mdp", pseudo, cle) if cle else None

    # --- sortir ----------------------------------------------------------------------------------------------
    def sortir(self) -> None:
        """Déconnexion : la clé quitte cet appareil, les données y restent."""
        c = self._conf()
        self.v.drop(CLE)
        self.v.drop(ATTENTE)
        if c:
            self._up(c["id"], etat="pause", error=None)

    @atomic
    def oublier(self) -> None:
        self.v.drop(CLE)
        self.v.drop(ATTENTE)
        self.db.kv_set(CONF, None)
        self.db.kv_set(META, None)

    def retirer(self) -> dict:
        """Efface le paquet du serveur. Rien ne change sur les appareils."""
        self.compte.appel("DELETE", "/v1/donnees")
        self.oublier()
        return self.compte.state()

    # --- ce qui part, ce qui arrive ------------------------------------------------------------------------------
    def _coffre(self) -> tuple[dict, frozenset]:
        """Les clés d'accès, en clair le temps du passage, et le nom de celles que ce PC ne sait pas lire."""
        brut = self.db.kv_get("sec_vault", None) or {}
        emp = _dump({n: s for n, s in brut.items() if n not in ICI})
        if emp != self._clair[0]:
            clair, mur = {}, set()
            for n in brut:
                if n in ICI:
                    continue
                try:
                    clair[n] = self.v.get(n)
                except ValueError:
                    mur.add(n)
            self._clair = (emp, clair, frozenset(mur))
        return self._clair[1], self._clair[2]

    def _reglages(self) -> dict:
        """La part de ce PC qui suit quand même le compte : banque, sources branchées, alertes choisies, mise en route, clés d'accès."""
        kv = lambda k: self.db.kv_get(k, None) or {}                                            # noqa: E731
        b, d = kv("bank"), kv("onboarding")
        o = {"~banque": {k: b[k] for k in BANQUE if b.get(k)},
             "~sources": {s: bool(x.get("installed")) for s, x in kv("sources").items()},
             "~alertes": kv("alerts").get("rules") or [],
             "~depart": {k: d[k] for k in DEPART if d.get(k)},
             "~coffre": self._coffre()[0],
             "~appareils": (self._conf() or {}).get("appareils") or {},
             **{k: v for k, v in kv("sync_plus").items()}}
        return {k: v for k, v in o.items() if v}

    def _lire(self) -> dict:
        with self.db._lock:
            rows = self.db._conn.execute("SELECT key, value FROM kv").fetchall()
        return {**{r["key"]: json.loads(r["value"]) for r in rows if not _is_local(r["key"])}, **self._reglages()}

    def _ecrire(self, avant: dict, apres: dict) -> None:
        """Pose les données reçues, en une seule écriture : soit tout, soit rien."""
        from .vault import KEY, seal
        kv = lambda k: self.db.kv_get(k, None) or {}                                            # noqa: E731
        put, drop = {}, []
        for k in avant.keys() | apres.keys():
            if not k.startswith("~") and not _is_local(k) and avant.get(k) != apres.get(k):
                if k in apres:
                    put[k] = apres[k]
                else:
                    drop.append(k)
        change = lambda k: avant.get(k) != apres.get(k)                                         # noqa: E731
        if change("~banque"):
            put["bank"] = {"sessions": [], **{k: v for k, v in kv("bank").items() if k not in BANQUE}, **apres.get("~banque", {})}
        if change("~sources"):
            st, now = kv("sources"), int(time.time())
            for s, on in apres.get("~sources", {}).items():
                st.setdefault(s, {})
                if on:
                    st[s].setdefault("installed", now)
                else:
                    st[s].pop("installed", None)
            put["sources"] = st
        if change("~alertes"):
            put["alerts"] = {**({"windows": True, "log": [], "seen": 0} | kv("alerts")), "rules": apres.get("~alertes", [])}
        if change("~depart"):
            put["onboarding"] = {**{k: v for k, v in kv("onboarding").items() if k not in DEPART}, **apres.get("~depart", {})}
        if change("~coffre"):
            old, new, murs = avant.get("~coffre", {}), apres.get("~coffre", {}), self._coffre()[1]
            brut = kv(KEY)
            for n in [n for n in brut if n not in ICI and n not in new and n not in murs]:
                brut.pop(n)
            brut.update({n: seal(x) for n, x in new.items() if n not in ICI and old.get(n) != x})
            put[KEY] = brut
        c = self._conf()
        if c and change("~appareils"):
            put[CONF] = {**c, "appareils": apres.get("~appareils", {})}
        plus = {k: v for k, v in apres.items() if k.startswith("~") and k not in ("~banque", "~sources", "~alertes", "~depart", "~coffre", "~appareils")}
        if plus != kv("sync_plus"):                            # réglage d'une version plus récente : gardé tel quel, jamais effacé
            put["sync_plus"] = plus
        with self.db._tx() as cx:
            for k in drop:
                cx.execute("DELETE FROM kv WHERE key=?", (k,))
            for k, v in put.items():
                cx.execute("INSERT INTO kv(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (k, json.dumps(v)))

    @staticmethod
    def _recus(doc: dict) -> dict:
        lim, out = int(time.time()) + 300, {}
        for u, (stamp, val) in doc["units"].items():
            if not _is_local(json.loads(u)[0]):
                out[u] = (min(int(stamp), lim), val)           # horloge en avance : bornée
        return out

    @staticmethod
    def _doublons(units: dict, meta: dict, now: int) -> bool:
        """La même opération lue à la banque par deux appareils avant de s'être parlé : une seule reste, la même partout."""
        vues, bouge = {}, False
        for u in [u for u in units if u.startswith('["tx","l",')]:
            t = units[u]
            k = (t.get("account"), t.get("h"))
            if not k[1]:
                continue
            v = vues.get(k)
            if v is None:
                vues[k] = u
                continue
            garde, part = sorted((u, v), key=lambda x: (not units[x].get("manual"), x))
            vues[k] = garde
            units.pop(part)
            meta[part], bouge = [None, max(now, meta[part][1] + 1)], True
        return bouge

    # --- passage ----------------------------------------------------------------------------------------------------
    def run(self, force: bool = False) -> int:
        """Prend ce que les autres appareils ont changé, puis dépose ce qui a changé ici. Renvoie le nombre d'éléments repris."""
        c = self._conf()
        if c and c["etat"] == "choix" and c.get("garder") and self.compte.compte():       # première reprise, ou reprise coupée par le réseau
            try:
                self.choisir({"garder": c["garder"]})
            except ValueError as e:
                self._up(c["id"], error=str(e)[:200])
            return 0
        if not c or c["etat"] != "on" or not self.compte.compte():
            return 0
        now = time.time()
        if not force and now - self._passage < (VITE if self.db.rev != self._rev else NORMAL if now - self.vu() < 900 else LENT):
            return 0
        if not self._lock.acquire(blocking=force):
            return 0
        try:
            self._passage = time.time()
            return self._passe()
        except Perimee:                                        # mot de passe et code perdus, puis données recommencées sur un autre appareil
            self._up(c["id"], etat="cle", error=None)
            return 0
        except ValueError as e:
            self._up(c["id"], error=str(e)[:200])
            return 0
        finally:
            self._lock.release()

    def _passe(self) -> int:
        from .compte import Conflit
        repris = 0
        for _ in range(5):
            c, cle = self._conf(), self._secret(CLE)
            if not c or c["etat"] != "on":
                return repris
            if cle is None:
                raise Perimee("")
            e = self._etat()
            if e["cles"] is None:                              # retirées depuis un autre appareil
                self.oublier()
                return repris
            loin, base = {}, c["version"]
            if e["version"] != c["version"]:
                if not e["taille"]:
                    raise Perimee("")
                texte, base = self.compte.paquet()
                loin = self._recus(ouvrir(cle, c["pseudo"], texte))
            now, jour = int(time.time()), dt.date.today().isoformat()
            with self.db.lock:                                 # personne n'écrit pendant la fusion
                c = self._conf()
                if not c or c["etat"] != "on":
                    return repris
                moi = (c.get("appareils") or {}).get(c["id"]) or {}
                if moi.get("vu") != jour:
                    c["appareils"] = {**(c.get("appareils") or {}), c["id"]: {"nom": socket.gethostname()[:40], "vu": jour}}
                    self.db.kv_set(CONF, c)
                emp = _dump([split({k: v}) if k != "~alertes" else [_hash('["~alertes"]', x) for x in v] for k, v in sorted(self._reglages().items())])
                if not loin and not c.get("pousse") and self._rev == self.db.rev and self._emp == emp:
                    self._up(c["id"], at=now, error=None)
                    return repris
                avant = self._lire()
                units, meta = split(avant), self.db.kv_get(META, None) or {}
                for n in self._coffre()[1]:                    # clé illisible sur ce PC : ni un changement, ni une suppression
                    meta.pop(_dump(["~coffre", "d", n]), None)
                change, pris = fusion(units, meta, loin, now)
                double = bool(pris) and self._doublons(units, meta, now)
                if pris:
                    self._ecrire(avant, join(units))
                    repris += pris
                    if self.bump:
                        self.bump()
                if change or pris:
                    self.db.kv_set(META, meta)
                plus = bool(loin) and any(u not in loin or (m[1], m[0] or "") > (loin[u][0], "" if loin[u][1] is None else _hash(u, loin[u][1][0])) for u, m in meta.items())
                pousse = bool(c.get("pousse")) or change or double or plus
                self._up(c["id"], version=base, pousse=pousse, **({} if pousse else {"at": now, "error": None}))
                self._rev = self.db.rev
                self._emp = emp if not pris else None
                if not pousse:
                    return repris
                doc = {"format": FORMAT, "app": __version__, "units": {u: [m[1], [units[u]] if m[0] is not None else None] for u, m in meta.items() if m[0] is None or u in units}}
            try:
                v = self.compte.deposer(fermer(cle, c["pseudo"], doc), base)
            except Conflit:                                    # un autre appareil vient de passer : on reprend avec ce qu'il a déposé
                continue
            self._up(c["id"], version=v, pousse=False, at=int(time.time()), error=None)
            return repris
        raise ValueError("Tes données n'ont pas pu être enregistrées dans ton compte. Nouvel essai dans quelques minutes.")

    def en_partant(self) -> None:
        """L'app se ferme : ce qui vient de changer part maintenant."""
        c = self._conf()
        if c and c["etat"] == "on" and (c.get("pousse") or self._rev != self.db.rev):
            self.run(force=True)
