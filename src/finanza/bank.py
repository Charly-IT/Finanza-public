"""Connexion bancaire Enable Banking (accès réglementé DSP2 aux comptes des banques européennes), en lecture seule.

Chacun crée sa propre application gratuite sur enablebanking.com, relie ses propres comptes, et donne à Finanza
l'identifiant de l'application et sa clé privée. La clé reste chiffrée sur ce PC (vault.py) et sert à signer les demandes.
La banque demande l'accord de l'utilisateur sur son propre site ; l'accord dure de 90 à 180 jours selon la banque, puis se
renouvelle. À chaque accord, la banque donne de nouveaux identifiants aux mêmes comptes : Finanza les reconnaît à
l'empreinte de leur numéro. Finanza lit les soldes et les opérations : aucune opération n'est possible par cette voie.

Retour depuis la banque : Enable Banking n'accepte que des adresses https. La banque renvoie donc vers la page
RETURN_URL (site du projet), qui renvoie vers Finanza sur ce PC. Si elle ne le peut pas, l'utilisateur colle l'adresse
de cette page dans Finanza."""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import re
import secrets
import time
import urllib.parse
from typing import Callable, Optional

from .db import Database, atomic
from .sources import SourceError, Unreachable
from .updater import REPO
from .vault import Vault

BASE = "https://api.enablebanking.com"
_OWNER, _NAME = REPO.split("/", 1)
RETURN_URL = f"https://{_OWNER.lower()}.github.io/{_NAME}/banque.html"      # page docs/banque.html du dépôt (GitHub Pages)
APP_RE = re.compile(r"[A-Za-z0-9-]{8,64}")
_SHA256_PREFIX = bytes.fromhex("3031300d060960864801650304020105000420")
SYNC_EVERY = 6 * 3600
RETRY = 900                               # service injoignable (PC sorti de veille, coupure) : nouvel essai au passage suivant
CONSENT_MAX = 180                         # jours : durée d'accord demandée au plus, si la banque la permet
TYPE_OF = {"SVGS": "livret", "LOAN": "emprunt"}
ENDED = ("EXPIRED_SESSION", "CLOSED_SESSION", "REVOKED_SESSION", "SESSION_DOES_NOT_EXIST")
# Une autre installation de ce PC était déjà reliée : son lanceur branche ici de quoi reprendre la liaison sans rien redemander à la
# banque. Rend {"app_id", "pem", "sessions": [{"id", "bank", "country", "until", "accounts": [{"uid", "name", "type"}]}]}, ou None.
REPRISE: Optional[Callable[[], Optional[dict]]] = None


class Ended(ValueError):
    """L'accord donné sur le site de la banque a pris fin."""


# --- signature RS256, sans bibliothèque ---------------------------------------------------------
def _b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _der_read(buf: bytes, i: int) -> tuple[int, bytes, int]:
    tag, ln = buf[i], buf[i + 1]
    i += 2
    if ln & 0x80:
        n = ln & 0x7F
        ln = int.from_bytes(buf[i:i + n], "big")
        i += n
    return tag, buf[i:i + ln], i + ln


def _items(body: bytes) -> list[tuple[int, bytes]]:
    out, i = [], 0
    while i < len(body):
        t, v, i = _der_read(body, i)
        out.append((t, v))
    return out


def rsa_key(pem: str) -> tuple[int, int]:
    """(n, d) d'une clé privée RSA PEM, PKCS#1 ou PKCS#8 non chiffrée."""
    if "ENCRYPTED" in pem:
        raise ValueError("Clé privée chiffrée : exporte-la sans mot de passe.")
    m = re.search(r"-----BEGIN ([A-Z ]+)-----(.*?)-----END \1-----", pem.replace("\\n", "\n"), flags=re.S)
    if not m or "RSA" not in m.group(1) and m.group(1) != "PRIVATE KEY":
        raise ValueError("Clé privée introuvable : colle tout le fichier .pem téléchargé sur Enable Banking.")
    try:
        der = base64.b64decode("".join(m.group(2).split()))
        items = _items(_der_read(der, 0)[1])
        if m.group(1) == "PRIVATE KEY":
            items = _items(_der_read(next(v for t, v in items if t == 0x04), 0)[1])
        ints = [int.from_bytes(v, "big") for t, v in items if t == 0x02]
    except Exception:                                    # noqa: BLE001
        raise ValueError("Clé privée illisible.")
    if len(ints) < 4 or ints[1].bit_length() < 2040:
        raise ValueError("Clé RSA illisible.")
    return ints[1], ints[3]


def rs256(pem: str, header: dict, claims: dict) -> str:
    n, d = rsa_key(pem)
    k = (n.bit_length() + 7) // 8
    msg = f"{_b64u(json.dumps(header, separators=(',', ':')).encode())}.{_b64u(json.dumps(claims, separators=(',', ':')).encode())}"
    t = _SHA256_PREFIX + hashlib.sha256(msg.encode()).digest()
    em = b"\x00\x01" + b"\xff" * (k - len(t) - 3) + b"\x00" + t
    return f"{msg}.{_b64u(pow(int.from_bytes(em, 'big'), d, n).to_bytes(k, 'big'))}"


def token(pem: str, app_id: str) -> str:
    now = int(time.time())
    return rs256(pem, {"typ": "JWT", "alg": "RS256", "kid": app_id},
                 {"iss": "enablebanking.com", "aud": "api.enablebanking.com", "iat": now, "exp": now + 3600})


# --- client ---------------------------------------------------------------------------------------
class Client:
    def __init__(self, app_id: str, pem: str, http: Callable):
        self.app_id, self.pem, self.http = app_id, pem, http

    def _req(self, method: str, path: str, params: Optional[dict] = None, body: Optional[dict] = None) -> dict:
        url = BASE + path + ("?" + urllib.parse.urlencode(params) if params else "")
        st, d = self.http(method, url, {"Authorization": f"Bearer {token(self.pem, self.app_id)}", "Content-Type": "application/json"},
                          json.dumps(body).encode() if body is not None else None)
        if st >= 400:
            d = d if isinstance(d, dict) else {}
            msg, why = d.get("message") or d.get("detail") or "", d.get("error")
            if why in ENDED:
                raise Ended("l'accord a pris fin, renouvelle-le.")
            if why == "ASPSP_RATE_LIMIT_EXCEEDED" or st == 429:
                raise ValueError("la banque limite le nombre de lectures par jour, la prochaine se fera plus tard.")
            if why in ("ASPSP_ERROR", "ASPSP_TIMEOUT"):
                raise ValueError("la banque ne répond pas pour l'instant, Finanza réessaiera.")
            if st in (401, 403):
                raise ValueError("Enable Banking refuse l'accès : vérifie l'identifiant de l'application et la clé privée.")
            raise ValueError(f"Enable Banking a répondu {st}" + (f" : {str(msg)[:160]}" if msg else "."))
        return d or {}

    def application(self) -> dict:
        return self._req("GET", "/application")

    def banks(self, country: str) -> list[dict]:
        d = self._req("GET", "/aspsps", {"country": country, "psu_type": "personal"})
        days = lambda a: min(CONSENT_MAX, int(a.get("maximum_consent_validity") or 0) // 86400) or 90
        return [{"name": a["name"], "country": a.get("country", country), "logo": a.get("logo"), "beta": bool(a.get("beta")), "days": days(a)}
                for a in d.get("aspsps", [])]

    def start(self, bank: str, country: str, state: str, days: int = 90, back: str = RETURN_URL) -> str:
        until = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=days, hours=-1)).replace(microsecond=0)     # l'horloge du PC peut avancer un peu
        d = self._req("POST", "/auth", body={"access": {"valid_until": until.isoformat()}, "aspsp": {"name": bank, "country": country},
                                              "state": state, "redirect_url": back, "psu_type": "personal"})
        return d["url"]

    def session(self, code: str) -> dict:
        return self._req("POST", "/sessions", body={"code": code})

    def session_info(self, sid: str) -> dict:
        return self._req("GET", f"/sessions/{sid}")

    def account(self, uid: str) -> dict:
        return self._req("GET", f"/accounts/{uid}/details")

    def delete_session(self, sid: str) -> None:
        self._req("DELETE", f"/sessions/{sid}")

    def balance(self, uid: str) -> Optional[tuple[float, Optional[str]]]:
        bals = self._req("GET", f"/accounts/{uid}/balances").get("balances", [])
        order = ["XPCD", "ITAV", "ITBD", "CLAV", "CLBD", "OPBD", "PRCD"]      # le solde « instantané » d'abord
        bals.sort(key=lambda b: order.index(b.get("balance_type")) if b.get("balance_type") in order else 99)
        return (float(bals[0]["balance_amount"]["amount"]), bals[0]["balance_amount"].get("currency")) if bals else None

    def transactions(self, uid: str, since: str) -> list[dict]:
        out, key = [], None
        for _ in range(10):
            p = {"date_from": since, **({"continuation_key": key} if key else {})}
            d = self._req("GET", f"/accounts/{uid}/transactions", p)
            out += d.get("transactions", [])
            key = d.get("continuation_key")
            if not key:
                break
        return out


def tx_rows(raw: list[dict]) -> list[dict]:
    rows = []
    for t in raw:
        if (t.get("status") or "BOOK") not in ("BOOK", "booked"):
            continue
        d = t.get("booking_date") or t.get("value_date") or t.get("transaction_date")
        try:
            m = float((t.get("transaction_amount") or {}).get("amount"))
        except (TypeError, ValueError):
            continue
        if not d:
            continue
        m = -abs(m) if t.get("credit_debit_indicator") == "DBIT" else abs(m) if t.get("credit_debit_indicator") == "CRDT" else m
        other = (t.get("creditor") if m < 0 else t.get("debtor")) or {}
        info = " ".join(t.get("remittance_information") or [])
        label = " ".join(" ".join(x for x in (other.get("name"), info) if x).split())[:140] or "Opération"
        cur, ref = (t.get("transaction_amount") or {}).get("currency"), t.get("entry_reference")
        rows.append({"date": str(d)[:10], "label": label, "amount": round(m, 2),
                     **({"cur": cur} if cur else {}), **({"ref": str(ref)} if ref else {})})
    return rows


def _named(ea: dict, bank: str) -> str:
    """Nom d'un compte donné par la banque."""
    iban = (ea.get("account_id") or {}).get("iban") or ""
    return str(ea.get("name") or ea.get("product") or (f"{bank} ···{iban[-4:]}" if iban else bank))[:40]


def _mine(ea: dict, bank: str, accs: list[dict]) -> Optional[dict]:
    """Le compte de Finanza qui correspond à ce compte de la banque, s'il a déjà été relié. Un même numéro peut porter plusieurs devises."""
    key, cur = ea.get("identification_hash"), ea.get("currency")
    was = [(a, a.get("bank") or a.get("bank_was") or {}) for a in accs]
    for a, w in was:
        if w.get("uid") == ea["uid"] or key and w.get("key") == key and (not cur or w.get("cur") in (None, cur)):
            return a
    # relié avant la 1.15, qui ne gardait pas l'empreinte du numéro : même banque et même nom
    return next((a for a, w in was if w.get("uid") and not w.get("key") and a.get("institution") == bank[:40] and a["name"] == _named(ea, bank)), None)


# --- gestion --------------------------------------------------------------------------------------
class Bank:
    def __init__(self, db: Database, accounts, budget, http: Optional[Callable] = None):
        from .exchanges import _http
        self.db, self.acc, self.bud = db, accounts, budget
        self.http = http or _http
        self.vault = Vault(db)

    def _st(self) -> dict:
        d = self.db.kv_get("bank", None) or {}
        d.setdefault("sessions", [])
        return d

    def _client(self) -> Client:
        d, pem = self._st(), (self.vault.get("bank") or {}).get("pem")
        if not d.get("app_id") or not pem:
            raise ValueError("Relie d'abord ton application Enable Banking.")
        return Client(d["app_id"], pem, self.http)

    def state(self) -> dict:
        d = self._st()
        names = {a["id"]: a["name"] for a in self.acc.list(archived=True)}
        try:
            ok = bool(d.get("app_id") and self.vault.get("bank"))
        except ValueError:
            ok = False
        old = None if d["sessions"] or d.get("resumed") else self._resume()
        return {"configured": ok, "resume": [{"bank": s["bank"], "until": s.get("until")} for s in old["sessions"]] if old else [], "app_name": d.get("app_name"), "return_url": RETURN_URL, "last_sync": d.get("last_sync"),
                "error": d.get("error"), "lost": bool(d.get("app_id")) and not ok, "same": self._maybe_same(),
                "sessions": [{"id": s["id"], "bank": s["bank"], "country": s.get("country", "FR"), "until": s.get("until"), "ended": self._over(s),
                              "accounts": [names[a] for a in s.get("accounts", []) if a in names]} for s in d["sessions"]]}

    def _resume(self) -> Optional[dict]:
        """La liaison déjà faite par une autre installation de ce PC, si un de ses accords court encore."""
        try:
            r = REPRISE() if REPRISE else None
            live = [s for s in r["sessions"] if s.get("id") and not self._over(s)] if r and r["app_id"] and r["pem"] else []
        except Exception:                                    # noqa: BLE001 : ancien dossier absent ou illisible, on relie comme d'habitude
            return None
        return {**r, "sessions": live} if live else None

    def resume(self) -> dict:
        """Reprend cette liaison : même application, mêmes accords. La clé entre dans le coffre, l'autre dossier ne change pas."""
        r = self._resume()
        if not r:
            raise ValueError("Aucune liaison à reprendre sur ce PC.")
        self.config(r)
        cl, done = self._client(), 0
        for s in r["sessions"]:
            try:
                d = cl.session_info(s["id"])
            except ValueError:
                continue                                     # accord retiré entre-temps : l'application est là, il reste à choisir sa banque
            if d.get("status", "AUTHORIZED") != "AUTHORIZED":
                continue
            was, accs = {a.get("uid"): a for a in s.get("accounts") or []}, []
            for x in d.get("accounts_data") or [{"uid": u} for u in d.get("accounts") or []]:
                o = was.get(x.get("uid")) or {}
                try:
                    more = {k: v for k, v in cl.account(x["uid"]).items() if v}
                except ValueError:
                    more = {}
                accs.append({"name": o.get("name"), "cash_account_type": "SVGS" if o.get("type") == "livret" else None, **more, **x})
            at = d.get("aspsp") or {}
            self._link(s["id"], at.get("name") or s["bank"], at.get("country") or s.get("country") or "FR", ((d.get("access") or {}).get("valid_until") or s.get("until") or "")[:10], accs)
            done += 1
        self._up(resumed=True)
        if not done:
            raise ValueError("L'accord donné à ta banque a pris fin : choisis-la pour le renouveler.")
        return self._first()

    @staticmethod
    def _over(s: dict) -> bool:
        return bool(s.get("ended")) or bool(s.get("until")) and s["until"] < dt.date.today().isoformat()

    def _maybe_same(self) -> list[dict]:
        """Comptes que la banque vient d'apporter, et qui sont peut-être déjà là, notés à la main ou lus par Finary : tant que
        l'utilisateur n'a pas répondu, l'argent est compté deux fois."""
        accs, out = self.acc.list(), []
        for a in accs:
            if (a.get("bank") or {}).get("ask"):
                old = [{k: x[k] for k in ("id", "name", "type", "balance", "date")} for x in accs if self.acc._by_hand(x, "bank") and x["group"] == a["group"]]
                if old:
                    out.append({**{k: a[k] for k in ("id", "name", "type", "balance")}, "bank": a.get("institution") or "", "old": old})
        return out

    def same(self, body: dict) -> dict:
        """Réponse à « est-ce le même compte ? » : `old` vide, c'en est un autre."""
        new, old = str(body.get("id") or ""), str(body.get("old") or "")
        with self.db.lock:
            link = next((a["bank"] for a in self.acc.list(archived=True) if a["id"] == new and a.get("bank")), None)
            if link is None:
                raise KeyError(new)
            if old:
                self.acc.absorb(new, old)
                self.bud.move(new, old)
                d = self._st()
                for s in d["sessions"]:
                    s["accounts"] = [old if i == new else i for i in s.get("accounts", [])]
                self.db.kv_set("bank", d)
            else:
                self.acc.set_bank(new, {k: v for k, v in link.items() if k != "ask"})
        return self.state()

    def config(self, body: dict) -> dict:
        app_id, pem = str(body.get("app_id") or "").strip(), str(body.get("pem") or "").strip()
        if not APP_RE.fullmatch(app_id):
            raise ValueError("Identifiant d'application invalide.")
        rsa_key(pem)
        info = Client(app_id, pem, self.http).application()
        self.vault.put("bank", {"pem": pem})
        self._up(app_id=app_id, app_name=str(info.get("name") or "")[:60], error=None)
        return self.state()

    @atomic
    def _up(self, **new) -> None:
        self.db.kv_set("bank", {**self._st(), **new})

    @atomic
    def forget(self) -> dict:
        """Oublie l'application (les comptes restent, avec leur historique, en saisie manuelle)."""
        d = self._st()
        for s in d["sessions"]:
            self._unlink(s)
        self.vault.drop("bank")
        self.db.kv_set("bank", {"sessions": []})
        return self.state()

    def banks(self, country: str) -> list[dict]:
        country = (country or "FR").upper()[:2]
        c = self.db.cache_get(f"bank:banks:{country}", 86400)
        if c is not None:
            return c
        out = self._client().banks(country)
        self.db.cache_set(f"bank:banks:{country}", out)
        return out

    @staticmethod
    def _back(c: Client, origin: str) -> str:
        """L'adresse de retour : celle du projet, ou celle que l'application connaît déjà si elle a été créée avec une autre
        (Enable Banking refuse toute adresse qu'elle ne connaît pas). De préférence une adresse de ce Finanza."""
        known = [str(u) for u in c.application().get("redirect_urls") or [] if str(u).startswith("https://")]
        host = lambda u: urllib.parse.urlsplit(u).hostname                      # noqa: E731
        return RETURN_URL if RETURN_URL in known or not known else min(known, key=lambda u: host(u) != host(origin))

    def start(self, body: dict) -> dict:
        bank, country = str(body.get("bank") or "")[:80], str(body.get("country") or "FR").upper()[:2]
        origin = str(body.get("origin") or "")
        if not bank:
            raise ValueError("Choisis ta banque.")
        if not re.fullmatch(r"https?://[A-Za-z0-9.\-\[\]:]{3,120}", origin):
            raise ValueError("Adresse de Finanza inconnue.")
        # l'état renvoyé par la banque porte aussi l'adresse de Finanza, pour que la page de retour sache où revenir
        state = secrets.token_urlsafe(18) + "." + _b64u(origin.encode())
        days = next((b.get("days") for b in self.db.cache_get(f"bank:banks:{country}", 30 * 86400) or [] if b["name"] == bank), None)
        c = self._client()
        url = c.start(bank, country, state, days or 90, self._back(c, origin))
        self._up(pending={"state": state, "bank": bank, "country": country, "origin": origin, "at": int(time.time())})
        return {"url": url}

    def origin(self) -> str:
        """L'adresse où l'utilisateur avait ouvert Finanza : c'est là que la page de retour le ramène."""
        return (self._st().get("pending") or {}).get("origin") or ""

    def finish(self, code: str, state: str) -> dict:
        pend = self._st().get("pending") or {}
        if not code or not state or not secrets.compare_digest(state, pend.get("state", "")) or time.time() - pend.get("at", 0) > 3600:
            raise ValueError("Lien de retour de la banque invalide ou expiré : recommence la connexion.")
        s = self._client().session(code)
        self._link(s.get("session_id"), pend["bank"], pend.get("country", "FR"), ((s.get("access") or {}).get("valid_until") or "")[:10], s.get("accounts") or [])
        return self._first()

    def _link(self, sid: str, bank: str, country: str, until: str, accounts: list[dict]) -> None:
        """Un accord de la banque : chacun de ses comptes retrouve le sien, ou en crée un."""
        every = self.acc.list(archived=True)
        by_hand = {a["group"] for a in every if self.acc._by_hand(a, "bank") and not a.get("archived")}
        linked = []
        for ea in accounts:
            if not ea.get("uid"):
                continue
            a = _mine(ea, bank, [x for x in every if x["id"] not in linked])
            ask = bool(a and (a.get("bank") or {}).get("ask"))
            if a is None:
                a = self.acc.add({"name": _named(ea, bank), "type": TYPE_OF.get(ea.get("cash_account_type"), "courant"), "institution": bank[:40]})
                ask = a["group"] in by_hand                       # peut-être un compte déjà là : on demandera
            self.acc.set_bank(a["id"], {"uid": ea["uid"], "session": sid, **{k: v for k, v in (
                ("key", ea.get("identification_hash")), ("cur", ea.get("currency")), ("ask", ask)) if v}})
            linked.append(a["id"])
        with self.db.lock:
            d, rest = self._st(), []
            for x in d["sessions"]:                               # un accord renouvelé remplace l'ancien
                x["accounts"] = [i for i in x.get("accounts", []) if i not in linked]
                if x["id"] != sid and x["accounts"]:
                    rest.append(x)
            d["sessions"] = rest + [{"id": sid, "bank": bank, "country": country, "until": until, "accounts": linked}]
            d.pop("pending", None)
            self.db.kv_set("bank", d)

    def _first(self) -> dict:
        """Première lecture. Même solde au centime près, ou mêmes opérations qu'un compte déjà là : c'est lui, inutile de demander."""
        self.sync(force=True)
        for new in self._maybe_same():
            old = [o for x in self._maybe_same() if x["id"] == new["id"] for o in x["old"]
                   if o["type"] == x["type"] and (o["balance"] and o["balance"] == x["balance"] or self.bud.alike(x["id"], o["id"]))]
            if len(old) == 1:
                self.same({"id": new["id"], "old": old[0]["id"]})
        return self.state()

    def _unlink(self, s: dict) -> None:
        """Les comptes de cet accord repassent en saisie manuelle, sauf ceux qu'un accord plus récent a repris."""
        for a in self.acc.list(archived=True):
            if a["id"] in s.get("accounts", []) and (a.get("bank") or {}).get("session") == s["id"]:
                self.acc.set_bank(a["id"], None)

    def remove(self, sid: str) -> dict:
        s = next((x for x in self._st()["sessions"] if x["id"] == sid), None)
        if not s:
            raise KeyError(sid)
        try:
            self._client().delete_session(sid)
        except ValueError:
            pass                                          # déjà expirée : on l'oublie quand même
        self._unlink(s)
        with self.db.lock:
            self._up(sessions=[x for x in self._st()["sessions"] if x["id"] != sid])
        return self.state()

    def _keys(self, cl: Client, sessions: list[dict]) -> None:
        """Comptes reliés avant la 1.15 : demande une fois l'empreinte de leur numéro, pour les reconnaître au prochain accord."""
        miss = {a["bank"].get("session") for a in self.acc.list(archived=True) if a.get("bank") and not a["bank"].get("key")}
        for s in sessions:
            if s["id"] not in miss:
                continue
            try:
                info = cl.session_info(s["id"])
            except (ValueError, SourceError):
                continue
            keys = {x.get("uid"): x.get("identification_hash") for x in info.get("accounts_data") or []}
            with self.db.lock:
                for a in self.acc.list(archived=True):
                    w = a.get("bank") or {}
                    if w.get("session") == s["id"] and not w.get("key") and keys.get(w.get("uid")):
                        self.acc.set_bank(a["id"], {**w, "key": keys[w["uid"]]})

    def _read(self, cl: Client, a: dict, since: str) -> int:
        """Solde et opérations d'un compte. Les montants d'une autre devise sont ramenés à celle du profil."""
        got = cl.balance(a["bank"]["uid"])
        if got is not None:
            v, cur, home = *got, self.bud.currency()
            if cur and cur != home and self.bud.convert:
                v = self.bud.convert(v, cur, home)
            self.acc.set_balance(a["id"], {"amount": abs(v) if a["group"] == "dettes" else v, "date": dt.date.today().isoformat()})
        return self.bud.add_rows(self.bud.home(tx_rows(cl.transactions(a["bank"]["uid"], since))), a["id"])

    def sync(self, force: bool = False) -> dict:
        d = self._st()
        if not d["sessions"] or not d.get("app_id"):
            return {"added": 0}
        if not force and time.time() - d.get("synced_at", 0) < SYNC_EVERY:
            return {"added": 0}
        try:
            cl = self._client()
        except ValueError as e:
            self._up(error=str(e))
            return {"added": 0, "error": str(e)}
        over = {s["id"] for s in d["sessions"] if self._over(s)}
        self._keys(cl, [s for s in d["sessions"] if s["id"] not in over])
        since = (dt.date.today() - dt.timedelta(days=90)).isoformat()
        added, read, errs, silent = 0, 0, [], False
        for a in self.acc.list(archived=True):
            link = a.get("bank") or {}
            if not link.get("uid") or link.get("session") in over:
                continue
            try:
                added += self._read(cl, a, since)
                read += 1
            except Ended:
                over.add(link.get("session"))
            except KeyError:
                continue                                          # compte supprimé pendant la lecture
            except (ValueError, SourceError) as e:
                silent = silent or isinstance(e, Unreachable)
                errs.append(f"{a['name']} : {e}")
        with self.db.lock:
            d = self._st()
            for s in d["sessions"]:
                if s["id"] in over:
                    s["ended"] = True
                    errs.append(f"{s['bank']} : l'accord a pris fin, renouvelle-le.")
            err = "; ".join(errs)[:300] or None
            d.update(synced_at=int(time.time()) - (SYNC_EVERY - RETRY if silent else 0), error=err)
            if read:
                d["last_sync"] = dt.datetime.now().isoformat(timespec="minutes")
            self.db.kv_set("bank", d)
        return {"added": added, "error": err}
