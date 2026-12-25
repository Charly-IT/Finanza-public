"""Interactive Brokers : positions, espèces et opérations par le « Flex Web Service » (officiel, gratuit, lecture seule).

Le jeton et le numéro de requête se créent dans l'espace client : ils ne permettent que de télécharger des relevés, ni ordre ni virement.
Le courtier limite la cadence et conseille un relevé par jour : Finanza en lit un par jour, et sur demande. Un relevé ne remonte qu'à un
an : les opérations lues sont gardées, l'historique s'allonge tout seul.

Documentation : https://www.interactivebrokers.com/campus/ibkr-api-page/flex-web-service/"""
from __future__ import annotations

import datetime as dt
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import Callable, Optional

from .db import atomic
from .sources import SourceError, Unreachable
from .vault import Vault

BASE = "https://ndcdyn.interactivebrokers.com/AccountManagement/FlexWebService"
KEY, OPS = "ibkr", "ibkr_ops"
EVERY, RETRY = 20 * 3600, 6 * 3600
NAME = "Interactive Brokers"
MAX_FILE = 20_000_000

# Place de cotation du courtier, vers le suffixe des codes Yahoo
SUFFIX = {"SBF": ".PA", "IBIS": ".DE", "IBIS2": ".DE", "FWB": ".F", "GETTEX": ".DE", "AEB": ".AS", "EBS": ".SW", "BVME": ".MI", "BVME.ETF": ".MI", "BM": ".MC",
          "LSE": ".L", "LSEETF": ".L", "ENEXT.BE": ".BR", "BVL": ".LS", "SFB": ".ST", "OSE": ".OL", "CPH": ".CO", "HEX": ".HE", "VSE": ".VI", "SEHK": ".HK",
          "TSE": ".TO", "ASX": ".AX", "TSEJ": ".T"}
HINTS = {"1012": "Le jeton a expiré : crées-en un nouveau dans ton espace client.", "1013": "Ton courtier refuse la demande depuis cette adresse.",
         "1014": "Numéro de requête inconnu : vérifie-le.", "1015": "Jeton refusé : vérifie-le.", "1010": "Cette requête est d'un ancien modèle : crée une « Activity Flex Query »."}
WAIT = ("1001", "1004", "1009", "1018", "1019", "1021")                 # relevé en préparation, ou cadence dépassée : on patiente


def _http(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Finanza"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.read(MAX_FILE)
    except OSError:
        raise Unreachable("Interactive Brokers ne répond pas.") from None


def _xml(raw: bytes) -> ET.Element:
    if b"<!DOCTYPE" in raw[:4000].upper() or b"<!ENTITY" in raw[:4000].upper():
        raise SourceError("Relevé illisible.")
    try:
        return ET.fromstring(raw)
    except ET.ParseError:
        raise SourceError("Relevé illisible.") from None


def _said(root: ET.Element) -> SourceError:
    return SourceError(HINTS.get((root.findtext("ErrorCode") or "").strip(), "Interactive Brokers a refusé la demande."))


def statement(token: str, query: str, http: Callable[[str], bytes], sleep: Callable[[float], None], tries: int = 8) -> bytes:
    """Demande un relevé, puis le télécharge dès qu'il est prêt."""
    root = _xml(http(f"{BASE}/SendRequest?" + urllib.parse.urlencode({"t": token, "q": query, "v": 3})))
    if (root.findtext("Status") or "").strip() != "Success":
        raise _said(root)
    ref = (root.findtext("ReferenceCode") or "").strip()
    for i in range(tries):
        sleep(3 + 2 * i)                                                 # une demande par seconde au plus
        data = http(f"{BASE}/GetStatement?" + urllib.parse.urlencode({"t": token, "q": ref, "v": 3}))
        if b"<FlexQueryResponse" in data[:600]:
            return data
        r = _xml(data)
        if (r.findtext("ErrorCode") or "").strip() not in WAIT:
            raise _said(r)
    raise Unreachable("Le relevé n'est pas encore prêt.")


# --- lecture du relevé -----------------------------------------------------------------------------------
def _f(v) -> Optional[float]:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _day(v: str) -> str:
    v = re.split(r"[;, ]", str(v or ""))[0]
    for fmt in ("%Y%m%d", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return dt.datetime.strptime(v, fmt).date().isoformat()
        except ValueError:
            continue
    return ""


def code(symbol: str, place: str) -> str:
    return (symbol or "").strip().replace(" ", "-") + SUFFIX.get((place or "").upper(), "")


def parse(raw: bytes) -> dict:
    """Positions, espèces, opérations et dividendes d'un relevé Flex au format XML."""
    root = _xml(raw)
    every = root.findall(".//FlexStatement")
    if not every:
        raise SourceError("Relevé vide : coche les sections demandées dans la requête.")
    out = {"accounts": [], "trades": [], "cash_tx": None, "from": ""}
    for st in every:
        me, pos, seen = st.attrib.get("accountId", ""), [], set()
        for p in st.iter("OpenPosition"):
            a = p.attrib
            k, qty, cur = (a.get("conid") or a.get("symbol"), a.get("currency")), _f(a.get("position")) or 0, a.get("currency") or "EUR"
            if a.get("levelOfDetail", "SUMMARY") not in ("SUMMARY", "") or k in seen or qty <= 0 or a.get("assetCategory", "STK") not in ("STK", "ETF", "FUND", ""):
                continue
            seen.add(k)
            pos.append({"symbol": code(a.get("symbol", ""), a.get("listingExchange", "")), "name": a.get("description") or a.get("symbol") or "?", "isin": a.get("isin", ""),
                        "qty": qty, "pru": _f(a.get("costBasisPrice")), "cur": cur, "worth": _f(a.get("positionValue"))})
        cash, base = {}, None
        for c in st.iter("CashReportCurrency"):
            a, v = c.attrib, _f(c.attrib.get("endingCash"))
            if a.get("accountId", me) != me or v is None:
                continue
            if a.get("currency") == "BASE_SUMMARY":
                base = v
            elif a.get("levelOfDetail", "Currency") in ("Currency", "") and re.fullmatch(r"[A-Z]{3}", a.get("currency") or ""):
                cash[a["currency"]] = round(v, 2)
        info = st.find("AccountInformation")
        home = (info.attrib.get("currency") if info is not None else "") or "EUR"
        if not cash and base is not None:
            cash = {home: round(base, 2)}
        out["accounts"].append({"key": me, "positions": pos, "cash": {k: v for k, v in cash.items() if abs(v) >= 0.01}})

        # un relevé « tout coché » donne chaque opération à plusieurs niveaux : les exécutions, à défaut les ordres, jamais les deux
        rows = [t.attrib for t in st.iter("Trade")]
        levels = {r.get("levelOfDetail", "") for r in rows}
        level = next((x for x in ("EXECUTION", "ORDER") if x in levels), "")
        for a in rows:
            qty = _f(a.get("quantity")) or 0
            day = _day(a.get("tradeDate") or a.get("dateTime"))
            if a.get("assetCategory", "STK") not in ("STK", "ETF", "FUND") or a.get("levelOfDetail", "") != level or not qty or not day:
                continue
            out["trades"].append({"id": a.get("tradeID") or a.get("transactionID") or f"{a.get('symbol')}-{a.get('dateTime')}-{qty}", "account": me, "date": day,
                                  "symbol": code(a.get("symbol", ""), a.get("listingExchange", "")), "isin": a.get("isin", ""), "name": a.get("description") or a.get("symbol") or "",
                                  "side": "achat" if qty > 0 else "vente", "qty": abs(qty), "price": _f(a.get("tradePrice")), "cur": a.get("currency") or "EUR",
                                  "fees": abs(_f(a.get("ibCommission")) or 0), "fees_cur": a.get("ibCommissionCurrency") or a.get("currency") or "EUR", "fx": _f(a.get("fxRateToBase")), "base": home})
        sec = st.find("CashTransactions")
        if sec is not None:
            out["cash_tx"] = out["cash_tx"] or []
            for c in sec.iter("CashTransaction"):
                a = c.attrib
                typ = {"Dividends": "dividende", "Payment In Lieu Of Dividends": "dividende", "Withholding Tax": "retenue", "Deposits/Withdrawals": "versement",
                       "Deposits & Withdrawals": "versement", "Broker Interest Received": "interet"}.get(a.get("type", ""))
                amt, cur, day = _f(a.get("amount")), a.get("currency") or "EUR", _day(a.get("settleDate") or a.get("dateTime"))
                if typ and amt and day and a.get("levelOfDetail", "DETAIL") in ("DETAIL", ""):
                    out["cash_tx"].append({"id": a.get("transactionID") or f"{a.get('symbol')}-{a.get('dateTime')}-{amt}-{typ}", "account": me, "date": day, "type": typ,
                                           "symbol": a.get("symbol", ""), "isin": a.get("isin", ""), "amount": amt, "cur": cur, "fx": _f(a.get("fxRateToBase")) or (1.0 if cur == home else None), "base": home})
        day = _day(st.attrib.get("fromDate", ""))
        out["from"] = min(x for x in (out["from"], day) if x) if out["from"] or day else ""
    return out


class Ibkr:
    def __init__(self, db, accounts, sources, http: Optional[Callable] = None, sleep: Optional[Callable] = None):
        self.db, self.acc, self.src, self.http, self.sleep = db, accounts, sources, http or _http, sleep or time.sleep
        self.vault = Vault(db)

    # --- état --------------------------------------------------------------------------------------------
    def _st(self) -> dict:
        return {"known": [], **(self.db.kv_get(KEY, None) or {})}

    @atomic
    def _up(self, **new) -> None:
        self.db.kv_set(KEY, {**self._st(), **new})

    def _keys(self) -> dict:
        try:
            return self.vault.get("ibkr") or {}
        except ValueError:                                                # base copiée d'un autre PC
            return {}

    def on(self) -> bool:
        return bool(self._keys().get("token"))

    def linked(self) -> bool:
        """Un compte est déjà tenu ici, par la connexion ou par un relevé importé."""
        return bool(self._mine())

    def _mine(self) -> dict:
        return {a["feed"]["key"]: a for a in self.acc.list(archived=True) if (a.get("feed") or {}).get("id") == "ibkr"}

    def state(self) -> dict:
        d, mine, on, ops = self._st(), self._mine(), self.on(), self.ops()
        return {"on": on, "lost": bool(d.get("query")) and not on, "error": d.get("error"), "last_sync": d.get("at"),
                "accounts": [{"id": a["id"], "name": a["name"]} for a in mine.values()], "trades": len(ops["trades"]), "since": ops["from"], "same": self.acc.maybe_same("ibkr")}

    def ops(self) -> dict:
        """Opérations gardées : {"trades": [...], "cash_tx": [...] ou None si la requête ne les donne pas, "from": premier jour couvert}."""
        d = self.db.kv_get(OPS, None) or {}
        order = lambda k: sorted((d.get(k) or {}).values(), key=lambda x: (x["date"], str(x["id"])))                    # noqa: E731
        return {"trades": order("trades"), "cash_tx": order("cash_tx") if d.get("cash_tx") is not None else None, "from": d.get("from") or ""}

    def bought(self) -> dict:
        """Titres encore détenus d'après les opérations lues : {code: (premier achat, quantité restante)}."""
        out: dict = {}
        for t in self.ops()["trades"]:
            d, q = out.get(t["symbol"], (t["date"], 0.0))
            q += t["qty"] if t["side"] == "achat" else -t["qty"]
            out[t["symbol"]] = (d, q)
            if q < 1e-9:
                del out[t["symbol"]]
        return out

    # --- connexion ---------------------------------------------------------------------------------------------
    def config(self, body: dict) -> dict:
        token, query = re.sub(r"\s", "", str(body.get("token") or "")), re.sub(r"\s", "", str(body.get("query") or ""))
        if not re.fullmatch(r"\d{10,40}", token):
            raise ValueError("Jeton invalide : c'est une suite de chiffres.")
        if not re.fullmatch(r"\d{4,12}", query):
            raise ValueError("Numéro de requête invalide : c'est une suite de chiffres.")
        data = parse(statement(token, query, self.http, self.sleep))      # essayé avant d'être gardé
        self.vault.put("ibkr", {"token": token, "query": query})
        self._up(query=True)
        self._store(data)
        return self.state()

    def upload(self, raw: bytes) -> dict:
        """Relevé Flex téléchargé à la main."""
        if not raw or len(raw) > MAX_FILE or b"FlexQueryResponse" not in raw[:2000]:
            raise ValueError("Ce fichier n'est pas un relevé Flex au format XML.")
        self._store(parse(raw))
        return self.state()

    @atomic
    def forget(self) -> dict:
        """Les comptes restent, avec leurs lignes et leur historique, en saisie manuelle. Les opérations lues restent aussi."""
        for a in self._mine().values():
            self.acc.set_feed(a["id"], None)
        self.vault.drop("ibkr")
        self.db.kv_set(KEY, None)
        return self.state()

    # --- lecture ----------------------------------------------------------------------------------------------------
    def sync(self, force: bool = False) -> dict:
        d, k, now = self._st(), self._keys(), time.time()
        wait = RETRY if d.get("error") else EVERY
        if not k.get("token") or not force and now - max(d.get("tried", 0), d.get("at") or 0) < wait:
            return self.state()
        self._up(tried=int(now))
        try:
            data = parse(statement(k["token"], k["query"], self.http, self.sleep))
        except SourceError as e:
            self._up(error=str(e))
            if force:
                raise
            return self.state()
        self._store(data)
        return self.state()

    def _positions(self, a: dict, home: str) -> list[dict]:
        from .sources import SYMBOL_RE
        out = []
        for x in a["positions"]:
            kind = "bourse" if SYMBOL_RE.fullmatch(x["symbol"]) else "fixe"
            p = {"kind": kind, "symbol": x["symbol"] if kind == "bourse" else x["name"][:20], "name": x["name"][:40], "qty": x["qty"]}
            if x["worth"] is not None:
                p["worth"] = round(self.src.convert(x["worth"], x["cur"], home), 2)
            if x["pru"]:
                p.update(pru=round(x["pru"], 6), pru_cur=x["cur"])
            if x["isin"]:
                p["isin"] = x["isin"]
            out.append(p)
        return out

    def _store(self, data: dict) -> None:
        home = self.src.home()
        todo = [(a, self._positions(a, home)) for a in data["accounts"]]
        with self.db.lock:
            d, every, mine = self._st(), self.acc.list(archived=True), self._mine()
            known, by_hand = {k["key"] for k in d["known"]}, {a["group"] for a in every if self.acc._by_hand(a) and not a.get("archived")}
            for x, pos in todo:
                a = mine.get(x["key"])
                if a is None and x["key"] in known:
                    continue                                              # supprimé ici : il n'y revient pas
                if a is None:
                    # le même compte, tenu jusqu'ici par Finary : il garde son nom et son historique, lu à la source désormais
                    a = next((o for o in every if (o.get("feed") or {}).get("id") == "finary" and o.get("institution") == NAME), None)
                    ask = a is None and "placements" in by_hand
                    a = a or self.acc.add({"name": "Compte-titres", "type": "bourse", "institution": NAME})
                    every = [o for o in every if o["id"] != a["id"]]
                    self.acc.set_feed(a["id"], {"id": "ibkr", "key": x["key"], **({"ask": True} if ask else {})})
                    known.add(x["key"])
                self.acc.feed(a["id"], pos, x["cash"], None if pos or x["cash"] else 0)
            ops = self.db.kv_get(OPS, None) or {}
            for k in ("trades", "cash_tx"):
                if data[k] is not None:
                    ops[k] = {**(ops.get(k) or {}), **{str(t["id"]): t for t in data[k]}}
            ops["from"] = min(x for x in (ops.get("from"), data["from"], dt.date.today().isoformat()) if x)
            self.db.kv_set(OPS, ops)
            self.db.kv_set(KEY, {**d, "known": [{"key": k} for k in sorted(known)], "at": int(time.time()), "error": None})
        self.acc.refresh(self.src, home, force=True, feed="ibkr")
