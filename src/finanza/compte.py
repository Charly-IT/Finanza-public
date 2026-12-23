"""Compte Finanza, facultatif : pseudo et mot de passe sur le petit serveur de comptes (dossier comptes/ du dépôt).

Finanza marche entièrement sans. Avec un compte, seules ces informations partent, une fois par jour au plus : langue, pays,
version de Finanza et système. Jamais un montant, un compte ni un nom de banque. Le mot de passe ne quitte pas ce PC :
le serveur reçoit une clé dérivée. Le jeton de connexion est rangé dans le coffre, donc jamais exporté."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import platform
import re
import unicodedata
import urllib.error
import urllib.request
from typing import Optional

from . import __version__
from .db import Database
from .vault import Vault

SERVEUR = "https://finanza-comptes.finanza-app-fr.workers.dev"      # vide : rien ne s'affiche, rien ne part
NOM = "compte_finanza"
PSEUDO = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{2,19}")


class Hors(ValueError):
    """Le serveur de comptes ne répond pas."""


def serveur() -> str:
    u = os.environ.get("FINANZA_COMPTES", SERVEUR).rstrip("/")
    return u if re.match(r"https://|http://(127\.0\.0\.1|localhost)(:\d+)?$", u) else ""


def derive(pseudo: str, password: str) -> str:
    salt = "finanza-comptes:v1:" + pseudo.strip().lower()
    return hashlib.pbkdf2_hmac("sha256", unicodedata.normalize("NFKC", password).encode(), salt.encode(), 600_000).hex()


class _SansRedirection(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):       # le jeton ne doit suivre aucune redirection
        return None


def _http(method: str, path: str, body: Optional[dict], token: str = "") -> dict:
    h = {"Content-Type": "application/json", "User-Agent": "Finanza"}
    if token:
        h["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(serveur() + path, method=method, headers=h, data=json.dumps(body).encode() if body is not None else None)
    try:
        with urllib.request.build_opener(_SansRedirection).open(req, timeout=12) as r:
            return json.loads(r.read(20_000))
    except urllib.error.HTTPError as e:
        try:
            msg = str(json.loads(e.read(2000))["detail"])[:200]
        except Exception:                      # noqa: BLE001  réponse d'un intermédiaire, pas du serveur de comptes
            raise Hors("Le serveur de comptes ne répond pas. Réessaie plus tard.") from None
        if e.code == 401 and token:
            raise PermissionError(msg) from None
        raise ValueError(msg) from None
    except (OSError, ValueError):
        raise Hors("Le serveur de comptes ne répond pas. Réessaie plus tard.") from None


class Compte:
    def __init__(self, db: Database, ws, http=_http):
        self.v, self.ws, self.http = Vault(db), ws, http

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
        d = self._doc()
        return {"enabled": bool(serveur()), "account": d.get("compte"), "sends": self.infos(), "privacy": serveur() + "/confidentialite" if serveur() else ""}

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

    def _keep(self, r: dict) -> dict:
        self.v.put(NOM, {"jeton": r["jeton"], "compte": r["compte"], "jour": dt.date.today().isoformat()})
        return self.state()

    def signup(self, body: dict) -> dict:
        if body.get("accord") is not True:
            raise ValueError("Accepte d'abord les règles de confidentialité.")
        o = {**self._ids(body, True), **self.infos(), "accord": "oui"}
        if str(body.get("email") or "").strip():
            o["email"] = str(body["email"]).strip()
        return self._keep(self.http("POST", "/v1/inscription", o))

    def login(self, body: dict) -> dict:
        return self._keep(self.http("POST", "/v1/connexion", self._ids(body, False)))

    def reset(self, body: dict) -> dict:
        return self._keep(self.http("POST", "/v1/nouveau-mot-de-passe", {**self._ids(body, True), "code": str(body.get("code") or "").strip()[:40]}))

    def _auth(self, method: str, path: str, body: Optional[dict] = None) -> dict:
        d = self._doc()
        if not d or not serveur():
            raise ValueError("Connecte-toi d'abord à ton compte.")
        try:
            return self.http(method, path, body, d["jeton"])
        except PermissionError:
            self.v.drop(NOM)
            raise ValueError("Tu as été déconnecté de ton compte. Reconnecte-toi.") from None

    def email(self, body: dict) -> dict:
        r = self._auth("POST", "/v1/moi", {"email": str(body.get("email") or "").strip()})
        self.v.put(NOM, {**self._doc(), "compte": r["compte"]})
        return self.state()

    def logout(self) -> dict:
        try:
            self._auth("POST", "/v1/deconnexion", {})
        except ValueError:                     # serveur en panne : on se déconnecte quand même ici
            pass
        self.v.drop(NOM)
        return self.state()

    def delete(self) -> dict:
        self._auth("DELETE", "/v1/moi")
        self.v.drop(NOM)
        return self.state()

    def tick(self) -> bool:
        """Une fois par jour : dernière activité et version. Sans compte, rien ne part."""
        d, today = self._doc(), dt.date.today().isoformat()
        if not d or not serveur() or d.get("jour") == today:
            return False
        try:
            r = self._auth("POST", "/v1/moi", self.infos())
        except ValueError:
            return False
        with self.v.db.lock:
            if self._doc().get("jeton") == d["jeton"]:      # déconnecté pendant l'échange : le compte ne revient pas tout seul
                self.v.put(NOM, {**d, "compte": r["compte"], "jour": today})
        return True
