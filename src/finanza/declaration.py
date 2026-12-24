"""Déclaration : ventes de titres, dividendes et intérêts de l'année, avec le prix de revient calculé selon la règle du pays.

Les opérations viennent du courtier relié (Interactive Brokers), converties au cours du jour de chacune, ou se saisissent à la
main. La règle de chaque pays (prix moyen, premier acheté premier vendu…) est dans regles_pays.json. En France s'ajoutent les
cases, les formulaires et les points à cocher. C'est une estimation : elle ne remplace ni la notice officielle ni un conseiller."""
from __future__ import annotations

import datetime as dt
import re
import secrets
from typing import Optional

from . import pays
from .accounts import _amount, _name
from .db import atomic
from .sources import SourceError

KEY = "cessions"                                # lignes saisies à la main
MAX_LINES = 2000
EPS = 1e-9
METHODS = {"moyen": "prix moyen pondéré", "fifo": "premier acheté, premier vendu", "lifo": "dernier acheté, premier vendu", "none": ""}
IBKR_ENTITY = "Interactive Brokers Ireland Limited, 10 Earlsfort Terrace, Dublin 2, D02 T380, Irlande"
FUND = re.compile(r"\betf\b|ucits|\bfund\b|ishares|amundi|vanguard|lyxor|xtrackers|spdr|wisdomtree|vaneck|invesco|\btracker\b", re.I)
PEA = re.compile(r"\bpea\b|plan d.?[ée]pargne en actions", re.I)
# Siège dans l'Union européenne ou l'Espace économique européen, d'après le code ISIN
PEA_ISIN = {"FR", "DE", "IT", "NL", "ES", "BE", "IE", "PT", "FI", "AT", "LU", "GR", "DK", "SE", "PL", "CZ", "HU", "RO", "BG", "HR", "SK", "SI", "EE", "LV", "LT", "CY", "MT",
            "IS", "LI", "NO"}
ABROAD = re.compile(r"interactive brokers|\bibkr\b|degiro|etoro|scalable|lightyear|trade republic|trading ?212|freedom ?24", re.I)

# Portefeuilles personnels et plateformes françaises : rien à déclarer comme compte à l'étranger
HOME = re.compile(r"wallet|portefeuille|phantom|metamask|ledger|trezor|exodus|electrum|rabby|sparrow|finary|bitstack|coinhouse|stackinsat|meria|deblock", re.I)


def disposals(trades: list[dict], method: str = "moyen") -> list[dict]:
    """Rejoue les opérations dans l'ordre et renvoie les ventes, regroupées par titre et par jour.
    Une opération : {"date", "key", "name", "isin", "side", "qty", "amount"} ; amount : frais compris à l'achat, déduits à la vente."""
    book, out = {}, {}
    for t in trades:
        lots = book.setdefault(t["key"], [])                       # [quantité, prix de revient unitaire]
        if t["side"] == "achat":
            if method == "moyen" and lots:
                q, c = lots[0]
                lots[0] = [q + t["qty"], (q * c + t["amount"]) / (q + t["qty"])]
            else:
                lots.append([t["qty"], t["amount"] / t["qty"]])
            continue
        left, cost = t["qty"], 0.0
        while left > EPS and lots:
            i = len(lots) - 1 if method == "lifo" else 0
            n = min(left, lots[i][0])
            cost, left = cost + n * lots[i][1], left - n
            lots[i][0] -= n
            if lots[i][0] <= EPS:
                lots.pop(i)
        r = out.setdefault((t["date"], t["key"]), {"id": f"{t['date']}:{t['key']}", "date": t["date"], "name": t["name"], "isin": t["isin"], "qty": 0.0, "proceeds": 0.0, "cost": 0.0, "missing": 0.0})
        r["qty"] += t["qty"]
        r["proceeds"] += t["amount"]
        r["cost"] += cost
        r["missing"] += left if left > EPS else 0.0
    return list(out.values())


def gain_tax(e: dict, gain: float, years: float = 0) -> float:
    """Impôt sur un gain retiré d'une enveloppe tenue depuis `years` ans (règle de regles_pays.json, partie « compare »)."""
    early = e.get("early")
    if gain <= 0:
        return 0.0
    if early and years < early[0]:
        return gain * early[1] / 100
    if e.get("brackets"):
        tax, lo = 0.0, 0.0
        for top, r in e["brackets"]:
            hi = gain if top is None else min(gain, top)
            if hi > lo:
                tax, lo = tax + (hi - lo) * r / 100, hi
        return tax
    part = gain
    for y, share in e.get("hold", []):
        if years >= y:
            part = gain * share
    base = max(0.0, part * e.get("share", 1.0) - e.get("allow", 0.0))
    return base * e["rate"] / 100 + gain * e.get("social", 0.0) / 100


def is_fund(name: str) -> bool:
    return bool(FUND.search(name or ""))


class Declaration:
    def __init__(self, db, ws, accounts, ibkr, src):
        self.db, self.ws, self.acc, self.ibkr, self.src = db, ws, accounts, ibkr, src

    # --- les opérations, dans la monnaie du pays -------------------------------------------------------------
    def _fx(self, day: str, frm: str, to: str, known: Optional[float], base: str) -> Optional[float]:
        if frm == to:
            return 1.0
        if known and base == to:
            return known
        try:
            return self.src.rate_on(day, frm, to)
        except (SourceError, KeyError, ValueError):
            return None

    def _trades(self, cur: str) -> tuple[list[dict], list[dict]]:
        rows, gaps = [], []
        num = lambda x: (x["date"], len(str(x["id"])), str(x["id"]))                          # noqa: E731  les numéros du courtier se suivent
        for t in sorted(self.ibkr.ops()["trades"], key=num):
            fx = self._fx(t["date"], t["cur"], cur, t.get("fx"), t.get("base"))
            fee = t.get("fees") or 0.0
            ffx = fx if not fee or t.get("fees_cur") in (None, t["cur"]) else self._fx(t["date"], t["fees_cur"], cur, None, "")
            if fx is None or ffx is None or not t.get("price"):
                gaps.append({"date": t["date"], "name": t.get("name") or t["symbol"]})
                continue
            gross = t["qty"] * t["price"] * fx
            rows.append({"date": t["date"], "key": t.get("isin") or t["symbol"], "name": t.get("name") or t["symbol"], "isin": t.get("isin") or "", "side": t["side"], "qty": t["qty"],
                         "amount": gross + fee * ffx if t["side"] == "achat" else gross - fee * ffx})
        return rows, gaps

    def _cash(self, cur: str) -> Optional[list[dict]]:
        tx = self.ibkr.ops()["cash_tx"]
        if tx is None:
            return None
        out = []
        for c in tx:
            if c["type"] in ("dividende", "retenue", "interet"):
                fx = self._fx(c["date"], c["cur"], cur, c.get("fx"), c.get("base"))
                if fx is not None:
                    out.append({"date": c["date"], "type": c["type"], "from": (c.get("isin") or "")[:2].upper(), "amount": c["amount"] * fx})
        return out

    def _hand(self) -> list[dict]:
        return self.db.kv_get(KEY, None) or []

    @atomic
    def add(self, body: dict) -> None:
        kind = "dividende" if body.get("kind") == "dividende" else "vente"
        try:
            d = dt.date.fromisoformat(str(body.get("date")))
        except ValueError:
            raise ValueError("Date invalide.")
        if d > dt.date.today() or d.year < 2000:
            raise ValueError("La date est dans le futur." if d.year >= 2000 else "Date invalide.")
        r = {"id": "v" + secrets.token_hex(4), "kind": kind, "date": d.isoformat(), "name": _name(body.get("name"))}
        if not r["name"]:
            raise ValueError("Indique le titre.")
        for k in ("amount", "cost"):                              # vente : montant reçu et prix de revient ; dividende : brut et retenue à la source
            v = body.get(k)
            if v in (None, "") and (k == "amount" or kind == "vente"):
                raise ValueError("Indique le montant de la vente et le prix de revient." if kind == "vente" else "Indique le montant du dividende.")
            r[k] = round(_amount(v), 2) if v not in (None, "") else 0.0
            if r[k] < 0:
                raise ValueError("Les montants doivent être positifs.")
        rows = self._hand()
        if len(rows) >= MAX_LINES:
            raise ValueError("Trop de lignes enregistrées.")
        self.db.kv_set(KEY, sorted([*rows, r], key=lambda x: x["date"], reverse=True))

    @atomic
    def delete(self, rid: str) -> None:
        rows = self._hand()
        rest = [r for r in rows if r["id"] != rid]
        if len(rest) == len(rows):
            raise KeyError(rid)
        self.db.kv_set(KEY, rest)

    # --- l'année ------------------------------------------------------------------------------------------------
    def _all(self, st: dict) -> dict:
        """Tout ce qui se déclare, toutes années confondues. st : réglages de la page Impôts (prix de revient corrigés)."""
        c = pays.country(self.ws.profile()["country"])
        g, cur = c["gains"], c["currency"]
        trades, gaps = self._trades(cur)
        sales = disposals(trades, g["method"])
        for s in sales:
            own = (st.get("costs") or {}).get(s["id"])
            if own is not None:
                s.update(cost=own, missing=0.0, fixed=True)
        hand = self._hand()
        sales += [{"id": h["id"], "date": h["date"], "name": h["name"], "isin": "", "qty": None, "proceeds": h["amount"], "cost": h["cost"], "missing": 0.0, "hand": True} for h in hand if h["kind"] == "vente"]
        cash = self._cash(cur)
        paid = list(cash or [])
        for h in hand:
            if h["kind"] == "dividende":
                paid += [{"date": h["date"], "type": "dividende", "from": "", "amount": h["amount"], "id": h["id"], "name": h["name"]},
                         *([{"date": h["date"], "type": "retenue", "from": "", "amount": -h["cost"]}] if h["cost"] else [])]
        start = g.get("start") or "01-01"
        year = lambda d: int(d[:4]) - (d[5:] < start)                # noqa: E731  l'année fiscale britannique commence le 6 avril
        return {"c": c, "sales": sales, "paid": paid, "gaps": gaps, "cash": cash is not None, "year": year, "from": self.ibkr.ops()["from"]}

    def abroad(self) -> tuple[list[str], list[str]]:
        """Courtiers et plateformes crypto étrangers, d'après les comptes : (courtiers, plateformes)."""
        accs = self.acc.list()
        name = lambda a: a.get("institution") or a["name"]            # noqa: E731
        stock = sorted({name(a) for a in accs if a["type"] == "bourse" and ABROAD.search(f"{a['name']} {a.get('institution') or ''}")})
        coins = sorted({name(a) for a in accs if a["type"] == "crypto" and not a.get("address") and not HOME.search(f"{a['name']} {a.get('institution') or ''}")})
        return stock, coins

    def sold(self, year: int) -> bool:
        """Des titres ont été vendus cette année-là (France : le formulaire 2074 est à remplir)."""
        return any(t["side"] == "vente" and t["date"][:4] == str(year) for t in self.ibkr.ops()["trades"]) or any(h["kind"] == "vente" and h["date"][:4] == str(year) for h in self._hand())

    def report(self, st: dict, year: Optional[int] = None) -> dict:
        d, today = self._all(st), dt.date.today()
        c, yof = d["c"], d["year"]
        g, now = c["gains"], yof(today.isoformat())
        years = sorted({now, *(yof(x["date"]) for x in [*d["sales"], *d["paid"]])}, reverse=True)
        year = int(year) if year else now
        sales = sorted((s for s in d["sales"] if yof(s["date"]) == year), key=lambda s: s["date"], reverse=True)
        for s in sales:
            s["proceeds"], s["cost"], s["missing"] = round(s["proceeds"], 2), round(s["cost"], 2), round(s["missing"], 6)
            s["gain"] = round(s["proceeds"] - s["cost"], 2)              # après arrondi : la ligne affichée tombe juste
        gains, losses = round(sum(s["gain"] for s in sales if s["gain"] > 0), 2), round(-sum(s["gain"] for s in sales if s["gain"] < 0), 2)
        net, prior = round(gains - losses, 2), float(st.get("losses") or 0) if g.get("carry") != 0 else 0.0
        used = round(min(max(net, 0.0), prior), 2)
        taxable = round(max(net, 0.0) - used, 2)
        e = next((x for x in c["compare"] if x["id"] == "cto"), None)
        tax = None if g["method"] == "none" or e is None or "rate" not in e else round(gain_tax(e, taxable), 2)
        paid = [p for p in d["paid"] if yof(p["date"]) == year]
        tot = lambda k: round(sum(abs(p["amount"]) if k == "retenue" else p["amount"] for p in paid if p["type"] == k), 2)              # noqa: E731
        by = {}
        for p in paid:
            if p["type"] != "interet" and p["from"]:
                x = by.setdefault(p["from"], {"code": p["from"], "gross": 0.0, "withheld": 0.0})
                x["gross" if p["type"] == "dividende" else "withheld"] += abs(p["amount"])
        div = {"gross": tot("dividende"), "withheld": tot("retenue"), "interest": tot("interet"),
               "by": [{**x, "gross": round(x["gross"], 2), "withheld": round(x["withheld"], 2)} for x in sorted(by.values(), key=lambda x: -x["gross"])],
               "hand": [{"id": p["id"], "name": p["name"], "date": p["date"], "amount": p["amount"]} for p in paid if p.get("id")]}
        out = {"year": year, "years": years, "country": c["code"], "currency": c["currency"], "method": g["method"], "method_text": METHODS[g["method"]], "note": g.get("note", ""), "carry": g.get("carry"),
               "sales": sales, "gains": gains, "losses": losses, "net": net, "prior": prior, "used": used, "taxable": taxable, "tax": tax, "rate": (e or {}).get("rate"), "dividends": div,
               "gaps": [x for x in d["gaps"] if yof(x["date"]) == year], "since": d["from"] if self.ibkr.ops()["trades"] else "", "broker": self.ibkr.linked() or bool(self.ibkr.ops()["trades"]),
               "boxes": [], "forms": [], "notes": []}
        return self._france(out, d["cash"]) if c["code"] == "FR" else out

    def _france(self, r: dict, cash: bool) -> dict:
        """Cases de la déclaration, formulaires et rappels propres à la France."""
        stock, coins = self.abroad()
        accs, div = self.acc.list(), r["dividends"]
        box = lambda k, v, t: r["boxes"].append({"box": k, "amount": v, "text": t})                       # noqa: E731
        form = lambda k, t, n="": r["forms"].append({"form": k, "text": t, "note": n})                        # noqa: E731
        if r["net"] > 0:
            box("3VG", r["taxable"], "Plus-value nette, moins-values des années passées déduites.")
        elif r["net"] < 0:
            box("3VH", -r["net"], "Moins-value nette de l'année : elle se reporte dix ans.")
        if div["gross"] > 0:
            box("2DC", div["gross"], "Dividendes bruts, avant retenue étrangère. Ceux d'un ETF vont en case 2TS.")
        if div["withheld"] > 0:
            box("8VL", div["withheld"], "Impôt déjà retenu à l'étranger, plafonné par la convention avec le pays.")
        if div["interest"] > 0:
            box("2TR", div["interest"], "Intérêts versés par le courtier.")
        if stock or coins:
            box("8UU", None, "Compte détenu à l'étranger : case à cocher.")
            form("3916-bis", "Un formulaire par compte ouvert à l'étranger, même vide.", ", ".join([*stock, *coins]))
        if any(re.search(r"interactive brokers|ibkr", x, re.I) for x in stock):
            r["forms"][-1]["entity"] = IBKR_ENTITY
        if r["sales"]:
            form("2074", "Les ventes de titres, une ligne par vente.")
        if r["used"]:
            form("2074-CMV", "Le suivi des moins-values des années passées.")
        if div["gross"] > 0 or div["interest"] > 0:
            form("2047", "Dividendes et intérêts reçus de l'étranger, pays par pays.")
        note = r["notes"].append
        if any(a["type"] == "bourse" and PEA.search(a["name"]) for a in accs):
            note("PEA : rien à déclarer tant que tu n'en retires rien.")
        if any(a["type"] == "crypto" for a in accs):
            note("Cryptos : au-delà de 305 € de ventes dans l'année, remplis le formulaire 2086.")
        if r["broker"] and not cash:
            note("Dividendes : ta requête Interactive Brokers ne contient pas la section « Cash Transactions ».")
        if r["sales"] or div["gross"] > 0:
            note("Avec un faible revenu, l'option pour le barème progressif (case 2OP) peut coûter moins cher : le site des impôts affiche les deux montants.")
        return r

    # --- ce qui serait mieux dans le PEA --------------------------------------------------------------------------
    def movable(self) -> list[dict]:
        """France : actions européennes tenues hors du PEA. On ne transfère pas une ligne : il faut vendre puis racheter."""
        c = pays.country(self.ws.profile()["country"])
        if c["code"] != "FR":
            return []
        e, out = next((x for x in c["compare"] if x["id"] == "cto"), {"rate": 0}), []
        for a in self.acc.list():
            if a["type"] != "bourse" or PEA.search(a["name"]):
                continue
            for x in (a.get("auto") or {}).get("lines") or []:
                isin = str(x.get("isin") or "").upper()
                if x.get("kind") == "bourse" and isin[:2] in PEA_ISIN and not is_fund(x.get("name")) and x.get("value"):
                    out.append({"name": x.get("name") or x["symbol"], "account": a["name"], "value": x["value"], "gain": x.get("gain"), "tax": round(gain_tax(e, x.get("gain") or 0), 2)})
        return sorted(out, key=lambda x: -x["value"])
