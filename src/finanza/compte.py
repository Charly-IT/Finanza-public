"""Compte Finanza, facultatif : pseudo et mot de passe sur le petit serveur de comptes (dossier comptes/ du dépôt).

Finanza marche entièrement sans. Avec un compte, ces informations partent, une fois par jour au plus : langue, pays, version de
Finanza et système. Les données, elles, ne partent que chiffrées (donnees.py) : jamais un montant, un compte ni un nom de banque en
clair. Le mot de passe ne quitte pas ce PC : le serveur reçoit une clé dérivée. Le jeton de connexion est rangé dans le coffre,
donc jamais exporté."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import platform
import re
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from typing import Optional

from . import __version__
from .db import Database
from .sources import Https
from .vault import Vault

SERVEUR = "https://finanza-comptes.finanza-app-fr.workers.dev"      # vide : rien ne s'affiche, rien ne part
NOM = "compte_finanza"
PSEUDO = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{2,19}")


class Hors(ValueError):
    """Le serveur de comptes ne répond pas."""


class Absent(ValueError):
    """Le serveur ne connaît pas cette demande : il n'est pas encore à jour."""


class Conflit(ValueError):
    """Déjà pris, ou changé par un autre appareil entre-temps."""


def serveur() -> str:
    u = os.environ.get("FINANZA_COMPTES", SERVEUR).rstrip("/")
    return u if re.match(r"https://|http://(127\.0\.0\.1|localhost)(:\d+)?$", u) else ""


def derive(pseudo: str, password: str) -> str:
    salt = "finanza-comptes:v1:" + pseudo.strip().lower()
    return hashlib.pbkdf2_hmac("sha256", unicodedata.normalize("NFKC", password).encode(), salt.encode(), 600_000).hex()


class _SansRedirection(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):       # le jeton ne doit suivre aucune redirection
        return None


def _envoi(method: str, path: str, data: Optional[bytes], token: str, entetes: dict, limite: int, delai: int):
    h = {"User-Agent": "Finanza", **entetes}
    if token:
        h["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(serveur() + path, method=method, headers=h, data=data)
    try:
        with urllib.request.build_opener(_SansRedirection, Https()).open(req, timeout=delai) as r:
            raw = r.read(limite + 1)
            if len(raw) > limite:
                raise OSError
            return raw, r.headers
    except urllib.error.HTTPError as e:
        try:
            msg = str(json.loads(e.read(2000))["detail"])[:200]
        except Exception:                      # noqa: BLE001  réponse d'un intermédiaire, pas du serveur de comptes
            raise Hors("Le serveur de comptes ne répond pas. Réessaie plus tard.") from None
        if e.code == 401 and token:
            raise PermissionError(msg) from None
        raise {404: Absent, 409: Conflit}.get(e.code, ValueError)(msg) from None
    except (OSError, ValueError):
        raise Hors("Le serveur de comptes ne répond pas. Réessaie plus tard.") from None


def _http(method: str, path: str, body: Optional[dict], token: str = "") -> dict:
    raw, _ = _envoi(method, path, json.dumps(body).encode() if body is not None else None, token, {"Content-Type": "application/json"}, 100_000, 12)
    try:
        return json.loads(raw)
    except ValueError:
        raise Hors("Le serveur de comptes ne répond pas. Réessaie plus tard.") from None


def _paquet(texte: Optional[str], version: Optional[int], token: str) -> tuple[str, int]:
    """Le paquet chiffré du compte (donnees.py) : lu si `texte` est vide, déposé sinon."""
    if texte is None:
        raw, h = _envoi("GET", "/v1/donnees", None, token, {}, 8_000_000, 60)
        return raw.decode("ascii", "replace"), int(h.get("X-Version") or 0)
    raw, _ = _envoi("PUT", "/v1/donnees", texte.encode(), token, {"Content-Type": "text/plain", "X-Version": str(version)}, 100_000, 60)
    return "", int(json.loads(raw)["version"])


class Compte:
    def __init__(self, db: Database, ws, http=_http, brut=_paquet):
        self.v, self.ws, self.http, self.brut = Vault(db), ws, http, brut
        self.donnees = None                    # branché par donnees.py

    def _doc(self) -> dict:
        try:
            return self.v.get(NOM) or {}
        except ValueError:                     # base copiée d'un autre PC : on se reconnecte
            return {}

    def infos(self) -> dict:
        """Tout ce qui part vers le serveur, en plus du pseudo et de l'e-mail."""
        p = self.ws.profile()
        o = {"langue": p["lang"], "pays": p["country"], "version": __version__,
             "systeme": {"Windows": "Windows", "Darwin": "macOS", "Linux": "Linux"}.get(platform.system(), "Autre")}
        return {k: v for k, v in o.items() if v and (k != "pays" or re.fullmatch("[A-Z]{2}", v))}

    def state(self) -> dict:
        c = self.compte()
        return {"enabled": bool(serveur()), "account": c, "sends": self.infos(), "privacy": serveur() + "/confidentialite" if serveur() else "",
                "admin": serveur() + "/admin" if c and c.get("admin") else "",
                "donnees": self.donnees.state() if self.donnees else {"etat": "off"}}

    def compte(self) -> Optional[dict]:
        return self._doc().get("compte") if serveur() else None

    def _ids(self, body: dict, nouveau: bool) -> dict:
        if not serveur():
            raise ValueError("Les comptes ne sont pas encore ouverts.")
        pseudo, pw = str(body.get("pseudo") or "").strip(), str(body.get("password") or "")
        if not PSEUDO.fullmatch(pseudo):
            raise ValueError("Pseudo : 3 à 20 lettres sans accent, chiffres, point ou tiret.")
        if nouveau and len(pw) < 10:
            raise ValueError("Mot de passe : 10 caractères au moins.")
        if not 1 <= len(pw) <= 200:
            raise ValueError("Indique ton mot de passe.")
        return {"pseudo": pseudo, "cle": derive(pseudo, pw)}

    def _keep(self, r: dict, password: str = "") -> dict:
        self.v.put(NOM, {"jeton": r["jeton"], "compte": r["compte"], "jour": dt.date.today().isoformat()})
        plus = {}
        if password and self.donnees:
            try:
                plus = self.donnees.entrer(r["compte"]["pseudo"], password)
            except ValueError as e:            # le compte est ouvert ; ses données attendront
                plus = {"souci": str(e)}
        return {**self.state(), **plus}

    def signup(self, body: dict) -> dict:
        if body.get("accord") is not True:
            raise ValueError("Accepte d'abord les règles de confidentialité.")
        o = {**self._ids(body, True), **self.infos(), "accord": "oui"}
        if str(body.get("email") or "").strip():
            o["email"] = str(body["email"]).strip()
        return self._keep(self.http("POST", "/v1/inscription", o), str(body["password"]))

    def login(self, body: dict) -> dict:
        return self._keep(self.http("POST", "/v1/connexion", self._ids(body, False)), str(body["password"]))

    def reset(self, body: dict) -> dict:
        return self._keep(self.http("POST", "/v1/nouveau-mot-de-passe", {**self._ids(body, True), "code": str(body.get("code") or "").strip()[:40]}), str(body["password"]))

    def password(self, body: dict) -> dict:
        """Change le mot de passe. Les autres appareils sont déconnectés ; la clé des données est enfermée à nouveau, dans la même demande."""
        pseudo = (self.compte() or {}).get("pseudo")
        if not pseudo:
            raise ValueError("Connecte-toi d'abord à ton compte.")
        new = self._ids({"pseudo": pseudo, "password": body.get("nouveau")}, True)
        old = self._ids({"pseudo": pseudo, "password": body.get("ancien")}, False)
        if new["cle"] == old["cle"]:
            raise ValueError("Choisis un mot de passe différent de l'actuel.")
        boite = self.donnees.boite(pseudo, str(body["ancien"]), str(body["nouveau"])) if self.donnees else None
        return self._keep(self.appel("POST", "/v1/mot-de-passe", {"ancienne": old["cle"], "cle": new["cle"], **({"mdp": boite} if boite else {})}))

    def _avec(self, fn, *a):
        d = self._doc()
        if not d or not serveur():
            raise ValueError("Connecte-toi d'abord à ton compte.")
        try:
            return fn(*a, d["jeton"])
        except PermissionError:
            with self.v.db.lock:
                if self._doc().get("jeton") == d["jeton"]:      # reconnecté entre-temps : on n'y touche pas
                    self.v.drop(NOM)
            raise ValueError("Tu as été déconnecté de ton compte. Reconnecte-toi.") from None

    def appel(self, method: str, path: str, body: Optional[dict] = None) -> dict:
        return self._avec(self.http, method, path, body)

    def paquet(self) -> tuple[str, int]:
        return self._avec(self.brut, None, None)

    def deposer(self, texte: str, version: int) -> int:
        return self._avec(self.brut, texte, version)[1]

    def utilisateurs(self, q: str = "", page: int = 0) -> dict:
        """Pour l'admin : qui utilise Finanza. Ni e-mail, ni données."""
        return self.appel("GET", "/v1/utilisateurs?" + urllib.parse.urlencode({"q": q[:60], "page": page}))

    def email(self, body: dict) -> dict:
        r = self.appel("POST", "/v1/moi", {"email": str(body.get("email") or "").strip()})
        self.v.put(NOM, {**self._doc(), "compte": r["compte"]})
        return self.state()

    def logout(self) -> dict:
        if self.donnees:
            self.donnees.en_partant()          # ce qui vient de changer ici part avant la clé
            self.donnees.sortir()
        try:
            self.appel("POST", "/v1/deconnexion", {})
        except ValueError:                     # serveur en panne : on se déconnecte quand même ici
            pass
        self.v.drop(NOM)
        return self.state()

    def delete(self) -> dict:
        self.appel("DELETE", "/v1/moi")
        if self.donnees:
            self.donnees.oublier()
        self.v.drop(NOM)
        return self.state()

    def tick(self) -> bool:
        """Une fois par jour : dernière activité et version. Sans compte, rien ne part."""
        d, today = self._doc(), dt.date.today().isoformat()
        if not d or not serveur() or d.get("jour") == today:
            return False
        try:
            r = self.appel("POST", "/v1/moi", self.infos())
        except ValueError:
            return False
        with self.v.db.lock:
            if self._doc().get("jeton") == d["jeton"]:      # déconnecté pendant l'échange : le compte ne revient pas tout seul
                self.v.put(NOM, {**d, "compte": r["compte"], "jour": today})
        return True
