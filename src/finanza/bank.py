"""Connexion bancaire Enable Banking (accès réglementé DSP2 aux comptes des banques européennes), en lecture seule.

Chacun crée sa propre application gratuite sur enablebanking.com, relie ses propres comptes, et donne à Finanza
l'identifiant de l'application et sa clé privée. La clé reste chiffrée sur ce PC (vault.py) et sert à signer les demandes.
La banque demande l'accord de l'utilisateur sur son propre site ; l'accord dure 90 jours au plus, puis se renouvelle.
Finanza lit les soldes et les opérations : aucune opération n'est possible par cette voie.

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

from .db import Database
from .updater import REPO
from .vault import Vault

BASE = "https://api.enablebanking.com"
_OWNER, _NAME = REPO.split("/", 1)
RETURN_URL = f"https://{_OWNER.lower()}.github.io/{_NAME}/banque.html"      # page docs/banque.html du dépôt (GitHub Pages)
APP_RE = re.compile(r"[A-Za-z0-9-]{8,64}")
_SHA256_PREFIX = bytes.fromhex("3031300d060960864801650304020105000420")
SYNC_EVERY = 6 * 3600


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
            msg = (d or {}).get("message") or (d or {}).get("detail") or ""
            if st in (401, 403):
                raise ValueError("Enable Banking refuse l'accès : vérifie l'identifiant de l'application et la clé privée.")
            raise ValueError(f"Enable Banking a répondu {st}" + (f" : {str(msg)[:160]}" if msg else "."))
        return d or {}

    def application(self) -> dict:
        return self._req("GET", "/application")

    def banks(self, country: str) -> list[dict]:
        d = self._req("GET", "/aspsps", {"country": country, "psu_type": "personal"})
        return [{"name": a["name"], "country": a.get("country", country), "logo": a.get("logo"), "beta": bool(a.get("beta"))}
                for a in d.get("aspsps", [])]

    def start(self, bank: str, country: str, state: str) -> str:
        until = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=90)).replace(microsecond=0)
        d = self._req("POST", "/auth", body={"access": {"valid_until": until.isoformat()}, "aspsp": {"name": bank, "country": country},
                                              "state": state, "redirect_url": RETURN_URL, "psu_type": "personal"})
        return d["url"]

    def session(self, code: str) -> dict:
        return self._req("POST", "/sessions", body={"code": code})

    def delete_session(self, sid: str) -> None:
        self._req("DELETE", f"/sessions/{sid}")

    def balance(self, uid: str) -> Optional[float]:
        bals = self._req("GET", f"/accounts/{uid}/balances").get("balances", [])
        order = ["XPCD", "ITAV", "ITBD", "CLAV", "CLBD", "OPBD", "PRCD"]      # le solde « instantané » d'abord
        bals.sort(key=lambda b: order.index(b.get("balance_type")) if b.get("balance_type") in order else 99)
        return float(bals[0]["balance_amount"]["amount"]) if bals else None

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
        rows.append({"date": str(d)[:10], "label": label, "amount": round(m, 2)})
    return rows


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
        return {"configured": ok, "app_name": d.get("app_name"), "return_url": RETURN_URL, "last_sync": d.get("last_sync"),
                "error": d.get("error"), "lost": bool(d.get("app_id")) and not ok,
                "sessions": [{"id": s["id"], "bank": s["bank"], "country": s.get("country", "FR"), "until": s.get("until"),
                              "accounts": [names.get(a, "?") for a in s.get("accounts", [])]} for s in d["sessions"]]}

    def config(self, body: dict) -> dict:
        app_id, pem = str(body.get("app_id") or "").strip(), str(body.get("pem") or "").strip()
        if not APP_RE.fullmatch(app_id):
            raise ValueError("Identifiant d'application invalide.")
        rsa_key(pem)
        info = Client(app_id, pem, self.http).application()
        self.vault.put("bank", {"pem": pem})
        d = self._st()
        d.update({"app_id": app_id, "app_name": str(info.get("name") or "")[:60], "error": None})
        self.db.kv_set("bank", d)
        return self.state()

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

    def start(self, body: dict) -> dict:
        bank, country = str(body.get("bank") or "")[:80], str(body.get("country") or "FR").upper()[:2]
        origin = str(body.get("origin") or "")
        if not bank:
            raise ValueError("Choisis ta banque.")
        if not re.fullmatch(r"https?://[A-Za-z0-9.\-\[\]:]{3,120}", origin):
            raise ValueError("Adresse de Finanza inconnue.")
        # l'état renvoyé par la banque porte aussi l'adresse de Finanza, pour que la page de retour sache où revenir
        state = secrets.token_urlsafe(18) + "." + _b64u(origin.encode())
        url = self._client().start(bank, country, state)
        d = self._st()
        d["pending"] = {"state": state, "bank": bank, "country": country, "at": int(time.time())}
        self.db.kv_set("bank", d)
        return {"url": url}

    def finish(self, code: str, state: str) -> dict:
        d = self._st()
        pend = d.get("pending") or {}
        if not code or not state or not secrets.compare_digest(state, pend.get("state", "")) or time.time() - pend.get("at", 0) > 3600:
            raise ValueError("Lien de retour de la banque invalide ou expiré : recommence la connexion.")
        s = self._client().session(code)
        mine = {a.get("bank", {}).get("uid"): a for a in self.acc.list(archived=True) if a.get("bank")}
        linked = []
        for ea in s.get("accounts") or []:
            uid = ea.get("uid")
            if not uid:
                continue
            if uid in mine:
                aid = mine[uid]["id"]
            else:
                iban = (ea.get("account_id") or {}).get("iban") or ""
                name = ea.get("name") or ea.get("product") or (f"{pend['bank']} ···{iban[-4:]}" if iban else pend["bank"])
                typ = "livret" if ea.get("cash_account_type") == "SVGS" else "courant"
                aid = self.acc.add({"name": str(name)[:40], "type": typ, "institution": pend["bank"][:40]})["id"]
            self.acc.set_bank(aid, {"uid": uid, "session": s.get("session_id")})
            linked.append(aid)
        until = ((s.get("access") or {}).get("valid_until") or "")[:10]
        d["sessions"] = [x for x in d["sessions"] if x["id"] != s.get("session_id")] + [
            {"id": s.get("session_id"), "bank": pend["bank"], "country": pend.get("country", "FR"), "until": until, "accounts": linked}]
        d.pop("pending", None)
        self.db.kv_set("bank", d)
        self.sync(force=True)
        return self.state()

    def _unlink(self, s: dict) -> None:
        for aid in s.get("accounts", []):
            try:
                self.acc.set_bank(aid, None)
            except KeyError:
                pass

    def remove(self, sid: str) -> dict:
        d = self._st()
        s = next((x for x in d["sessions"] if x["id"] == sid), None)
        if not s:
            raise KeyError(sid)
        try:
            self._client().delete_session(sid)
        except ValueError:
            pass                                          # déjà expirée : on l'oublie quand même
        self._unlink(s)
        d["sessions"] = [x for x in d["sessions"] if x["id"] != sid]
        self.db.kv_set("bank", d)
        return self.state()

    def sync(self, force: bool = False) -> dict:
        d = self._st()
        if not d["sessions"] or not d.get("app_id"):
            return {"added": 0}
        if not force and time.time() - d.get("synced_at", 0) < SYNC_EVERY:
            return {"added": 0}
        try:
            cl = self._client()
        except ValueError as e:
            d["error"] = str(e)
            self.db.kv_set("bank", d)
            return {"added": 0, "error": d["error"]}
        since = (dt.date.today() - dt.timedelta(days=90)).isoformat()
        added, errs = 0, []
        for a in self.acc.list(archived=True):
            uid = (a.get("bank") or {}).get("uid")
            if not uid:
                continue
            try:
                b = cl.balance(uid)
                if b is not None:
                    self.acc.set_balance(a["id"], {"amount": b, "date": dt.date.today().isoformat()})
                added += self.bud.add_rows(tx_rows(cl.transactions(uid, since)), a["id"])
            except ValueError as e:
                errs.append(f"{a['name']} : {e}")
        d = self._st()
        d.update({"synced_at": int(time.time()), "last_sync": dt.datetime.now().isoformat(timespec="minutes"),
                  "error": "; ".join(errs)[:300] or None})
        self.db.kv_set("bank", d)
        return {"added": added, "error": d["error"]}
