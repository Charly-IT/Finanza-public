"""Finary : soldes, titres et prix de revient, par le serveur officiel de Finary (lecture seule).

La connexion se fait une fois, sur la page de Finary (OAuth, PKCE) : le mot de passe ne passe jamais par Finanza, et le jeton obtenu ne
permet que de lire. Chaque compte Finary devient un compte Finanza, à jour toutes les heures. Un compte supprimé ici n'y revient pas."""
from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable, Optional

from .accounts import TYPES as TYPES_OF
from .db import atomic
from .sources import SourceError, Unreachable
from .vault import Vault

AUTH = "https://clerk.finary.com"
MCP = "https://public-api.finary.com/mcp"
SCOPE = "openid profile email offline_access"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Finanza"        # le pare-feu de Finary refuse les agents inconnus
PROTOCOL = "2025-06-18"
EVERY, RETRY = 3600, 600                                       # secondes : lecture normale, et nouvel essai après une panne passagère
PENDING = 900
KEY = "finary"
PERIODS = ("all", "1y", "6m", "3m", "1m")                       # du plus large au plus fin : le plus fin l'emporte à date égale


class FinaryError(SourceError):
    pass


class Ended(FinaryError):
    """L'accord n'est plus valable : il faut se reconnecter."""


class Paused(FinaryError):
    """Panne passagère chez Finary : on réessaie plus tard, sans inquiéter."""


def _http(method: str, url: str, body: Optional[bytes], headers: dict) -> tuple[int, dict, bytes]:
    req = urllib.request.Request(url, data=body, method=method, headers={"User-Agent": UA, **headers})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in (e.headers or {}).items()}, e.read()
    except OSError:
        raise Unreachable("Finary ne répond pas.") from None


def _said(txt: str) -> FinaryError:
    """Finary répond en anglais : une phrase courte suffit."""
    t = (txt or "").lower()
    if any(k in t for k in ("try again", "right now", "temporar", "unavailable", "timeout", "timed out", "internal")):
        return Paused("Finary est momentanément indisponible.")
    if any(k in t for k in ("rate limit", "too many")):
        return Paused("Finary limite le nombre de demandes pour le moment.")
    if any(k in t for k in ("expired", "invalid token")):
        return Ended("La connexion à Finary a expiré : reconnecte-toi.")
    if any(k in t for k in ("not allowed", "permission", "forbidden", "unauthori", "denied", "revoked", "consent")):
        return FinaryError("Finary refuse l'accès : vérifie dans Finary les autorisations données aux assistants.")
    return FinaryError("Finary a renvoyé une erreur.")


# --- connexion (OAuth 2.1, PKCE) ---------------------------------------------------------------------
def pkce() -> tuple[str, str]:
    v = base64.urlsafe_b64encode(secrets.token_bytes(48)).rstrip(b"=").decode()
    return v, base64.urlsafe_b64encode(hashlib.sha256(v.encode()).digest()).rstrip(b"=").decode()


def register(redirect: str, http) -> str:
    body = json.dumps({"client_name": "Finanza", "redirect_uris": [redirect], "grant_types": ["authorization_code", "refresh_token"],
                       "response_types": ["code"], "token_endpoint_auth_method": "none", "scope": SCOPE}).encode()
    st, _, raw = http("POST", f"{AUTH}/oauth/register", body, {"Content-Type": "application/json", "Accept": "application/json"})
    if st not in (200, 201):
        raise FinaryError("Finary refuse la connexion pour le moment. Réessaie plus tard.")
    return json.loads(raw)["client_id"]


def _token(form: dict, http) -> dict:
    st, _, raw = http("POST", f"{AUTH}/oauth/token", urllib.parse.urlencode(form).encode(),
                      {"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"})
    if st >= 500 or st == 429:
        raise Paused("Finary est momentanément indisponible.")
    if st != 200:
        raise Ended("La connexion à Finary a expiré : reconnecte-toi.")
    d = json.loads(raw)
    return {"access": d["access_token"], "refresh": d.get("refresh_token"), "end": int(time.time()) + int(d.get("expires_in", 3600)) - 60}


# --- lecture (MCP sur HTTP) ---------------------------------------------------------------------------
def _messages(headers: dict, raw: bytes) -> list[dict]:
    text = raw.decode("utf-8", "replace")
    if "text/event-stream" not in headers.get("content-type", ""):
        d = json.loads(text) if text.strip() else []
        return d if isinstance(d, list) else [d]
    out, buf = [], []
    for line in text.splitlines() + [""]:
        if line.startswith("data:"):
            buf.append(line[5:].lstrip())
        elif not line.strip() and buf:
            try:
                out.append(json.loads("\n".join(buf)))
            except ValueError:
                pass
            buf = []
    return out


class Client:
    def __init__(self, access: str, http):
        self.token, self.http, self.session, self._id = access, http, None, 0
        self._rpc("initialize", {"protocolVersion": PROTOCOL, "capabilities": {}, "clientInfo": {"name": "Finanza", "version": "1"}})
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def _send(self, payload: dict) -> Optional[dict]:
        h = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream", "Authorization": f"Bearer {self.token}"}
        if self.session:
            h.update({"Mcp-Session-Id": self.session, "MCP-Protocol-Version": PROTOCOL})
        st, headers, raw = self.http("POST", MCP, json.dumps(payload).encode(), h)
        if st == 401:
            raise Ended("La connexion à Finary a expiré : reconnecte-toi.")
        if st >= 400:
            raise Paused("Finary est momentanément indisponible.")
        self.session = headers.get("mcp-session-id") or self.session
        if "id" not in payload:
            return None
        try:
            got = next((m for m in _messages(headers, raw) if m.get("id") == payload["id"]), None)
        except ValueError:
            got = None
        if got is None:
            raise Paused("Finary est momentanément indisponible.")
        if "error" in got:
            raise _said(str((got["error"] or {}).get("message") or ""))
        return got.get("result") or {}

    def _rpc(self, method: str, params: dict) -> dict:
        self._id += 1
        return self._send({"jsonrpc": "2.0", "id": self._id, "method": method, "params": params})

    def call(self, tool: str, **args) -> dict:
        r = self._rpc("tools/call", {"name": tool, "arguments": args})
        if r.get("isError"):
            raise _said(" ".join(c.get("text", "") for c in r.get("content") or []))
        if isinstance(r.get("structuredContent"), dict):
            return r["structuredContent"]
        for c in r.get("content") or []:
            try:
                d = json.loads(c.get("text") or "")
            except ValueError:
                continue
            if isinstance(d, dict):
                return d
        raise Paused("Finary est momentanément indisponible.")


# --- du format de Finary aux comptes de Finanza ----------------------------------------------------------
def _f(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def costs(txs: list[dict]) -> dict[str, float]:
    """Prix de revient moyen de chaque ligne, d'après les achats et les ventes : une vente ne change pas le prix moyen."""
    pos: dict[str, list[float]] = {}
    for t in sorted(txs, key=lambda t: str(t.get("date") or "")):
        h, q, amt = t.get("holding_id"), _f(t.get("quantity")), _f(t.get("amount"))
        if not h or t.get("valuable_type") == "fiat" or q <= 0:
            continue
        qty, cost = pos.get(h, [0.0, 0.0])
        if t.get("transaction_type") == "buy":
            qty, cost = qty + q, cost + (amt or q * _f(t.get("unit_price")))
        elif t.get("transaction_type") == "sell" and qty > 0:
            q = min(q, qty)
            qty, cost = qty - q, cost * (qty - q) / qty
        pos[h] = [qty, cost]
    return {h: round(c / q, 6) for h, (q, c) in pos.items() if q > 1e-9}


SUFFIX = {"FR": ".PA", "DE": ".DE", "NL": ".AS", "BE": ".BR", "IT": ".MI", "ES": ".MC", "PT": ".LS", "CH": ".SW", "GB": ".L", "SE": ".ST", "NO": ".OL", "DK": ".CO", "FI": ".HE"}


def yahoo_of(isin: str, symbol: str, cur: str) -> str:
    """Le code de cotation, quand l'ISIN et la monnaie ne laissent aucun doute. Sinon rien : la valeur donnée par Finary sert."""
    s, c = str(symbol or "").upper().replace(" ", "-"), str(isin or "")[:2]
    if not re.fullmatch(r"[A-Z0-9.\-]{1,12}", s) or "." in s:
        return ""
    if c == "US":
        return s if cur == "USD" else ""
    if c in ("CH", "GB", "SE", "NO", "DK"):
        return s + SUFFIX[c] if cur == {"CH": "CHF", "GB": "GBP", "SE": "SEK", "NO": "NOK", "DK": "DKK"}[c] else ""
    return s + SUFFIX[c] if c in SUFFIX and cur == "EUR" else ""


TYPES = {"checking": "courant", "saving": "livret", "savings": "livret", "investment": "bourse", "crypto": "crypto", "real_estate": "immobilier",
         "loan": "emprunt", "credit": "emprunt", "mortgage": "emprunt"}


def _type(at: dict) -> str:
    t, n = TYPES.get(str(at.get("account_type") or "").replace("-", "_"), ""), str(at.get("name") or "").lower()
    if t == "bourse" and re.search(r"assurance[ -]?vie|\bav\b", n):
        return "assurance_vie"
    if t == "bourse" and re.search(r"\bper\b|\bperp\b|\bpere\b|retraite|\bpee\b|\bperco\b", n):
        return "retraite"
    return t


def _line(h: dict, inc: dict, pru: dict, old: dict) -> Optional[dict]:
    """Une ligne de Finary, dans l'un de ses deux formats : attributs dans la ligne (depuis fin 2026) ou dans les objets liés."""
    at, rel, kind = h.get("attributes") or {}, h.get("relationships") or {}, h.get("type")
    link = lambda n: ((rel.get(n) or {}).get("data") or {}).get("id")                                          # noqa: E731
    qty = _f(at.get("quantity"))
    if kind in ("security", "security-holdings"):
        sec = at if kind == "security" else inc.get(("securities", link("security")), {})
        isin, cur = str(sec.get("isin") or ""), str(at.get("currency") or sec.get("current_price_currency_code") or "EUR")
        if qty <= 0:
            return None
        worth_cur = str(at.get("current_value_currency") or cur)
        x = {"isin": isin, "name": str(sec.get("name") or isin or "?"), "qty": qty, "cur": cur, "worth": _f(at.get("current_value")), "worth_cur": worth_cur,
             "pru": pru.get(at.get("holding_id") or h.get("id")) or _f(at.get("buying_price")) or None, "pru_cur": str(at.get("buying_price_currency") or cur)}
        sym = old.get(isin) or yahoo_of(isin, sec.get("symbol"), cur)
        return {**x, "kind": "bourse", "symbol": sym} if sym else {**x, "kind": "fixe", "symbol": isin or x["name"][:20]}
    if kind in ("crypto-holdings", "crypto") and qty > 0:
        c = inc.get(("currencies", link("currency")), {}) if kind == "crypto-holdings" else at
        code = str(c.get("code") or c.get("symbol") or "").upper()
        return {"kind": "crypto", "code": code, "name": str(c.get("name") or code), "qty": qty, "worth": _f(at.get("current_value")),
                "worth_cur": str(at.get("current_value_currency") or "EUR"), "pru": _f(at.get("buying_price")) or None, "pru_cur": str(at.get("buying_price_currency") or "EUR")}
    if kind in ("cash", "fiat-holdings"):
        return {"kind": "cash", "cur": str(at.get("currency") or at.get("current_value_currency") or "EUR"), "worth": _f(at.get("current_value"))}
    return None


def items(raw: dict, symbols: Optional[dict] = None) -> list[dict]:
    """Les comptes de Finary, prêts à être rangés : [{key, name, type, institution, balance, lines, cash}]."""
    accs = raw["accounts"]
    inc = {(i.get("type"), i.get("id")): i for i in accs.get("included") or []}
    link = lambda o, n: (((o.get("relationships") or {}).get(n) or {}).get("data") or {}).get("id")          # noqa: E731

    def bank(a: dict) -> tuple[str, str]:
        conn = inc.get(("institution-connections", link(a, "institution_connection")))
        inst = inc.get(("institutions", link(conn, "institution")), {}) if conn else {}
        return str((inst.get("attributes") or {}).get("name") or ""), str((conn or {}).get("id") or "")

    out, pea = [], {}
    for a in accs.get("data") or []:
        at, typ = a.get("attributes") or {}, _type(a.get("attributes") or {})
        if not typ or not a.get("id"):
            continue
        name, (inst, conn) = str(at.get("name") or "").strip() or "Compte", bank(a)
        bal = _f(at.get("total_owned_value_eur") or at.get("full_value_eur"))
        it = {"key": a["id"], "name": name, "type": typ, "institution": inst, "balance": abs(bal) if typ == "emprunt" else bal, "lines": [], "cash": {}}
        hold = (raw.get("holdings") or {}).get(a["id"])
        if hold is not None:
            hi = {(i.get("type"), i.get("id")): i.get("attributes") or {} for i in hold.get("included") or []}
            pru = costs((raw.get("transactions") or {}).get(a["id"]) or [])
            for h in hold.get("data") or []:
                x = _line(h, hi, pru, symbols or {})
                if x and x["kind"] == "cash":
                    it["cash"][x["cur"]] = round(it["cash"].get(x["cur"], 0.0) + x["worth"], 2)
                elif x:
                    it["lines"].append(x)
        out.append(it)
        # certaines banques donnent un PEA en deux comptes, « Titres » et « Espèces » : ce n'en est qu'un
        up = name.upper()
        if typ == "bourse" and "PEA" in up:
            pea.setdefault((inst, conn), {})["especes" if "ESP" in up else "titres"] = it
    for (inst, _), p in pea.items():
        if len(p) == 2:
            t, e = p["titres"], p["especes"]
            t["cash"] = e["cash"] or {"EUR": e["balance"]}      # la ligne « espèces » du compte Titres n'est qu'un écart d'arrondi
            t.update(balance=round(t["balance"] + e["balance"], 2), name="PEA", also=e["key"])
            out.remove(e)
    return out


class Finary:
    def __init__(self, db, accounts, sources, http: Optional[Callable] = None):
        self.db, self.acc, self.src, self.http = db, accounts, sources, http or _http
        self.vault = Vault(db)
        self.taken = lambda: False                             # Interactive Brokers est-il déjà relié directement ?
        self.fresh = None                                      # va chercher le jeton le plus récent dans le compte Finanza

    # --- état ----------------------------------------------------------------------------------------------
    def _st(self) -> dict:
        return {"known": [], **(self.db.kv_get(KEY, None) or {})}

    @atomic
    def _up(self, **new) -> None:
        self.db.kv_set(KEY, {**self._st(), **new})

    def _keys(self) -> dict:
        try:
            return self.vault.get("finary") or {}
        except ValueError:                                     # base copiée d'un autre PC
            return {}

    def on(self) -> bool:
        return bool(self._keys().get("access"))

    def _mine(self) -> dict:
        return {a["feed"]["key"]: a for a in self.acc.list(archived=True) if (a.get("feed") or {}).get("id") == "finary"}

    def state(self) -> dict:
        d, mine, on = self._st(), self._mine(), self.on()
        return {"on": on, "lost": bool(d.get("at")) and not on, "error": d.get("error"), "last_sync": d.get("at"),
                "accounts": [{"id": a["id"], "name": a["name"], "institution": a.get("institution") or ""} for a in mine.values()],
                "off": [{"key": k["key"], "name": k["name"]} for k in d["known"] if k["key"] not in mine] if on else [],
                "same": self.acc.maybe_same("finary")}

    # --- connexion --------------------------------------------------------------------------------------------
    def start(self, body: dict) -> dict:
        origin = str(body.get("origin") or "")
        if not re.fullmatch(r"https?://[A-Za-z0-9.\-\[\]:]{3,120}", origin):
            raise ValueError("Adresse de Finanza inconnue.")
        page, origin = origin, re.sub(r"^http://localhost(?=:|$)", "http://127.0.0.1", origin)
        if origin.startswith("http://") and not re.match(r"http://127\.0\.0\.1(:|$)", origin):
            raise ValueError("Relie Finary depuis le PC où Finanza est installé.")        # Finary n'accepte de revenir que là, ou sur une adresse https
        redirect = origin + "/api/finary/callback"
        k = self._keys()
        client = k.get("client") if k.get("redirect") == redirect else None
        client = client or register(redirect, self.http)
        verifier, challenge = pkce()
        state = secrets.token_urlsafe(24)
        self.vault.put("finary_pending", {"state": state, "verifier": verifier, "client": client, "redirect": redirect, "origin": page, "at": int(time.time())})
        q = {"response_type": "code", "client_id": client, "redirect_uri": redirect, "scope": SCOPE, "state": state, "code_challenge": challenge,
             "code_challenge_method": "S256", "resource": MCP, "prompt": "consent"}
        return {"url": f"{AUTH}/oauth/authorize?{urllib.parse.urlencode(q)}"}

    def origin(self) -> str:
        """L'adresse où l'utilisateur avait ouvert Finanza : c'est là que la page de retour le ramène."""
        try:
            return (self.vault.get("finary_pending") or {}).get("origin") or ""
        except ValueError:
            return ""

    def finish(self, code: str, state: str) -> dict:
        try:
            p = self.vault.get("finary_pending") or {}
        except ValueError:
            p = {}
        if not code or not state or not p or not secrets.compare_digest(state, p["state"]) or time.time() - p["at"] > PENDING:
            raise ValueError("Lien de retour invalide ou expiré : recommence la connexion.")
        self.vault.drop("finary_pending")
        t = _token({"grant_type": "authorization_code", "client_id": p["client"], "code": code, "code_verifier": p["verifier"],
                    "redirect_uri": p["redirect"], "resource": MCP}, self.http)
        self.vault.put("finary", {"client": p["client"], "redirect": p["redirect"], **t})
        self._up(error=None)
        return self.sync(force=True)

    @atomic
    def forget(self) -> dict:
        """Les comptes restent, avec leur historique, en saisie manuelle."""
        for a in self._mine().values():
            self.acc.set_feed(a["id"], None)
        self.vault.drop("finary")
        self.db.kv_set(KEY, None)
        return self.state()

    def _access(self) -> str:
        k = self._keys()
        if not k.get("access"):
            raise Ended("Finary n'est pas relié.")
        if k["end"] > time.time():
            return k["access"]
        if not k.get("refresh"):
            raise Ended("La connexion à Finary a expiré : reconnecte-toi.")
        for i in range(2):
            try:
                t = _token({"grant_type": "refresh_token", "client_id": k["client"], "refresh_token": k["refresh"], "resource": MCP}, self.http)
                self.vault.put("finary", {**k, **t, "refresh": t["refresh"] or k["refresh"]})
                return t["access"]
            except Ended:                                      # un autre appareil l'a peut-être déjà renouvelé
                old, k = k, (self.fresh(), self._keys())[1] if self.fresh and not i else k
                if k.get("refresh") == old.get("refresh"):
                    raise
                if k["end"] > time.time():
                    return k["access"]
        raise Ended("La connexion à Finary a expiré : reconnecte-toi.")

    # --- lecture -------------------------------------------------------------------------------------------------
    def _read(self) -> dict:
        c = Client(self._access(), self.http)
        accs, hold, tx, past = c.call("accounts"), {}, {}, {}
        for a in accs.get("data") or []:
            if (a.get("attributes") or {}).get("account_type") in ("investment", "crypto"):
                hold[a["id"]] = c.call("holdings", account_id=a["id"], limit=1000)
                if a["attributes"]["account_type"] == "investment":
                    try:
                        tx[a["id"]] = self._trades(c, a["id"])
                    except (FinaryError, SourceError):
                        pass                                   # sans les achats, le prix de revient manque : le reste est juste
        if not self._st().get("past"):
            for per in PERIODS:
                try:
                    r = c.call("get_wealth_history", period=per, wealth_type="net")
                except (FinaryError, SourceError):
                    continue
                for p in (r.get("family") or {}).get("points") or []:
                    d, v = str(p.get("at") or p.get("date") or "")[:10], p.get("value")
                    if re.fullmatch(r"\d{4}-\d\d-\d\d", d) and isinstance(v, (int, float, str)) and _f(v):
                        past[d] = round(_f(v), 2)
        return {"accounts": accs, "holdings": hold, "transactions": tx, "past": past}

    @staticmethod
    def _trades(c: Client, aid: str) -> list[dict]:
        out, cur = [], None
        for _ in range(10):
            r = c.call("investment_transactions", account_id=aid, **({"cursor": cur} if cur else {}))
            out += r.get("transactions") or []
            cur = r.get("next_cursor")
            if not cur:
                break
        return out

    def _positions(self, it: dict, home: str) -> list[dict]:
        out = []
        for x in it["lines"]:
            conv = lambda v, c: round(self.src.convert(v, c, home), 6) if c != home else v                     # noqa: E731
            sym = x.get("symbol") or ""
            if x["kind"] == "crypto":
                sym = self.src._coin_id(x["code"]) or ""
            p = {"kind": x["kind"] if sym else "fixe", "symbol": sym or x.get("code") or x["name"][:20], "name": x["name"][:40], "qty": x["qty"],
                 "worth": round(conv(x["worth"], x["worth_cur"]), 2)}
            if x.get("pru"):
                # une crypto se compte dans la monnaie du profil, un titre dans celle où Finary donne le prix
                p.update({"pru": conv(x["pru"], x["pru_cur"])} if p["kind"] != "bourse" else {"pru": x["pru"], "pru_cur": x["pru_cur"]})
            if x.get("isin"):
                p["isin"] = x["isin"]
            out.append(p)
        return out

    def sync(self, force: bool = False) -> dict:
        d = self._st()
        if not self.on() or not force and time.time() - d.get("tried", 0) < EVERY:
            return self.state()
        self._up(tried=int(time.time()))
        try:
            raw = self._read()
        except SourceError as e:
            # une panne passagère, ou un accord qu'un autre appareil vient de renouveler, n'est dite qu'après trois heures sans aucune lecture
            quiet = not force and time.time() - (d.get("ok") or 0) < 3 * EVERY
            self._up(tried=int(time.time()) - EVERY + RETRY, **({} if quiet else {"error": str(e)}))
            if force:
                raise
            return self.state()
        self._store(raw)
        self.acc.refresh(self.src, self.src.home(), force=True, feed="finary")
        return self.state()

    def _store(self, raw: dict) -> None:
        mine, home = self._mine(), self.src.home()
        symbols = {p["isin"]: p["symbol"] for a in mine.values() for p in a.get("positions") or [] if p.get("isin") and p["kind"] == "bourse"}
        todo = [(it, self._positions(it, home), {c: v for c, v in it["cash"].items() if v}) for it in items(raw, symbols)]
        bal = {it["key"]: round(self.src.convert(it["balance"], "EUR", home), 2) if home != "EUR" else it["balance"] for it, _, _ in todo}
        with self.db.lock:
            d, every = self._st(), self.acc.list(archived=True)
            known, others = {k["key"]: k for k in d["known"]}, [a for a in every if not a.get("archived") and (a.get("feed") or {}).get("id") != "finary"]
            todo = [x for x in todo if x[0]["institution"] != "Interactive Brokers" or not self.taken()]
            self._moved([it for it, _, _ in todo], mine, known)
            for it, pos, cash in todo:
                a = mine.get(it["key"])
                if a is None and it["key"] in known:
                    continue                                   # supprimé ici : il n'y revient pas
                if a is None and it["type"] == "crypto" and not pos and not bal[it["key"]]:
                    continue                                   # Finary ouvre à chacun un compte crypto, vide : il viendra s'il sert
                if a is None:
                    known[it["key"]] = {"key": it["key"], "name": it["name"]}
                    group = [o for o in others if o["group"] == TYPES_OF[it["type"]][1]]
                    if bal[it["key"]] and sum(bool(o.get("bank")) and o["balance"] == bal[it["key"]] for o in group) == 1:
                        continue                               # au centime près, celui que la banque donne déjà
                    a = self.acc.add({"name": it["name"], "type": it["type"], "institution": it["institution"]})
                    self.acc.set_feed(a["id"], {"id": "finary", "key": it["key"], **({"ask": True} if group else {})})
                elif a.get("positions") and not pos and bal[it["key"]] < 0.1 * (a["balance"] or 0):
                    continue                                   # réponse incomplète de Finary : on garde les dernières lignes connues
                self.acc.feed(a["id"], pos, cash if pos else {}, bal[it["key"]])
            if raw.get("past"):
                self.acc.set_past(raw["past"], [a["id"] for a in self._mine().values()])
            now = int(time.time())
            self.db.kv_set(KEY, {**d, "known": list(known.values()), "at": now, "ok": now, "error": None, "past": True})

    def _moved(self, seen: list[dict], mine: dict, known: dict) -> None:
        """Une banque reconnectée dans Finary y change d'identifiant. Le même type de compte au même établissement, seul de chaque
        côté (à défaut, avec le même nom), reste le même compte : il garde ici son nom, son historique et ses objectifs."""
        here = {it["key"] for it in seen}
        for named in (True, False):
            sort = lambda x: (x["type"], str(x.get("institution") or "").casefold(), x["name"].casefold() if named else "")      # noqa: B023, E731
            gone, new = {}, {}
            for k, a in mine.items():
                if k not in here:
                    gone.setdefault(sort(a), []).append(k)
            for it in seen:
                if it["key"] not in mine and it["key"] not in known:
                    new.setdefault(sort(it), []).append(it)
            for s, l in new.items():
                if len(l) == 1 and len(gone.get(s, ())) == 1:
                    old, key = gone[s][0], l[0]["key"]
                    a = mine[key] = mine.pop(old)
                    known.pop(old, None)
                    known[key] = {"key": key, "name": l[0]["name"]}
                    self.acc.set_feed(a["id"], {**a["feed"], "key": key})

    @atomic
    def again(self, key: str) -> None:
        """Un compte supprimé ici revient à la prochaine lecture."""
        d = self._st()
        self.db.kv_set(KEY, {**d, "known": [k for k in d["known"] if k["key"] != key or k["key"] in self._mine()], "tried": 0})
