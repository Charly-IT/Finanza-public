"""Épargne : les mouvements des livrets, et ce qu'ils rapportent.

Un mouvement est une opération du compte (banque, relevé importé, ou notée ici) ; sans opération, c'est l'écart entre deux soldes. Un
solde qui bouge quelques jours avant ou après son opération ne crée pas de faux mouvement. Les intérêts se reconnaissent à leur libellé,
ou à leur taille : ce qu'un livret rapporte entre deux soldes."""
from __future__ import annotations

import datetime as dt
import re

from .accounts import _amount, _date, _name
from .budget import nice, norm
from .db import atomic

KINDS = ("livret", "epargne")
INTEREST = re.compile(r"\b(interets?|interest|zinsen|zinsgutschrift|interessi|intereses|juros|rente)\b")
LAG = 10                       # jours, au plus, entre une opération et le solde qui la montre
MOST = 6.0                     # % par an : au-delà, ce n'est plus l'intérêt d'un livret
SHOWN = 150


def _days(a: str, b: str) -> int:
    return (dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days


def _earned(before: float, gap: float, d0: str, d1: str) -> bool:
    """Un écart qui ressemble à des intérêts : quelques centimes au fil des jours, ou la ligne du 31 décembre."""
    if gap <= 0 or before <= 0 or gap == round(gap):
        return False
    if d1[5:] == "12-31" or d1[5:] <= "01-10":
        return gap <= before * MOST / 100
    return _days(d0, d1) <= 35 and gap <= before * MOST / 100 * _days(d0, d1) / 365 + .01


def gaps(points: list, ops: list[tuple]) -> list[tuple]:
    """Les écarts entre deux soldes que les opérations (jour, montant) n'expliquent pas : [(jour, montant, intérêts ou non)]."""
    ops, raw, i = sorted(ops), [], 0
    for (d0, b0), (d1, b1) in zip(points, points[1:]):
        while i < len(ops) and ops[i][0] <= d0:
            i += 1
        known = 0.0
        while i < len(ops) and ops[i][0] <= d1:
            known, i = known + ops[i][1], i + 1
        gap = round(b1 - b0 - known, 2)
        if gap:
            raw.append((d1, gap, _earned(b0, gap, d0, d1), bool(known) and round(b1 - b0, 2) == 0))
    out, n = [], 0
    while n < len(raw):
        day, gap, gain, late = raw[n]
        total, end = 0.0, None
        for m in range(n, len(raw)):                       # le solde rattrape l'opération (ou l'inverse) : rien à signaler
            if _days(day, raw[m][0]) > LAG:
                break
            total = round(total + raw[m][1], 2)
            if m > n and not total and (late or raw[m][3]):
                end = m
                break
        if end is not None:
            n = end + 1
            continue
        if not (late and _days(day, points[-1][0]) <= LAG):             # opération toute récente : le prochain solde la montrera
            out.append((day, gap, gain))
        n += 1
    return out


class Savings:
    def __init__(self, db, accounts, budget, projection):
        self.db, self.acc, self.bud, self.proj = db, accounts, budget, projection

    def _accounts(self) -> list[dict]:
        return [a for a in self.acc.list() if a["type"] in KINDS]

    # --- mouvements ---------------------------------------------------------------------------------
    def moves(self) -> dict:
        accs, bal, ops, rows = self._accounts(), self.acc._bal(), {}, []
        for t in self.bud._tx():
            ops.setdefault(t.get("account"), []).append(t)
        for a in accs:
            mine, small = ops.get(a["id"], []), {}
            rows += [{"id": t["id"], "date": t["date"], "name": nice(t["label"]), "amount": t["amount"], "account": a["id"], "note": t.get("note") or "",
                      "kind": "interets" if t["amount"] > 0 and INTEREST.search(norm(t["label"])) else "note"} for t in mine]
            for day, gap, gain in gaps(bal.get(a["id"], []), [(t["date"], t["amount"]) for t in mine]):
                r = {"id": None, "date": day, "name": None, "amount": gap, "account": a["id"], "kind": "interets" if gain else "versement" if gap > 0 else "retrait"}
                if gain and day[:7] in small:                                                # les intérêts versés chaque jour : une ligne par mois
                    small[day[:7]].update(date=day, amount=round(small[day[:7]]["amount"] + gap, 2))
                    continue
                if gain:
                    small[day[:7]] = r
                rows.append(r)
        rows.sort(key=lambda r: r["date"])
        wait: dict = {}
        for r in rows:                                     # d'un livret à l'autre : ni versé, ni retiré
            pair = next((o for o in wait.get(-r["amount"], []) if o["account"] != r["account"] and _days(o["date"], r["date"]) <= 3), None)
            if pair:
                wait[-r["amount"]].remove(pair)
                r["kind"] = pair["kind"] = "transfert"
            else:
                wait.setdefault(r["amount"], []).append(r)
        year = str(dt.date.today().year)
        now = [r for r in rows if r["date"].startswith(year) and r["kind"] != "transfert"]
        total = lambda l: round(sum(r["amount"] for r in l), 2)                                                  # noqa: E731
        outs = [r for r in now if r["amount"] < 0]
        return {"accounts": [{"id": a["id"], "name": a["name"], "auto": bool(a.get("bank"))} for a in accs], "year": int(year), "count": len(rows),
                "in": total([r for r in now if r["amount"] > 0 and r["kind"] != "interets"]), "out": -total(outs) if outs else 0.0, "outs": len(outs),
                "interest": total([r for r in now if r["kind"] == "interets"]), "items": rows[::-1][:SHOWN]}

    @atomic
    def _note(self, body: dict) -> None:
        accs = self._accounts()
        a = next((x for x in accs if x["id"] == body.get("account")), accs[0] if len(accs) == 1 else None)
        if a is None:
            raise ValueError("Choisis un livret.")
        amount, day = abs(_amount(body.get("amount"))), _date(body.get("date"))
        if not amount:
            raise ValueError("Indique un montant.")
        amount = -amount if body.get("way") == "retrait" else amount
        cat = next((c["id"] for c in self.bud.categories() if c["kind"] == "interne"), None)
        self.bud.add({"date": day, "label": _name(body.get("name")) or ("Versement" if amount > 0 else "Retrait"), "amount": amount, "account": a["id"], "cat": cat})
        pts = self.acc._bal().get(a["id"], [])
        if not (a.get("feed") or a.get("bank")) and (not pts or day >= pts[-1][0]):           # solde tenu à la main : il suit le mouvement
            self.acc.set_balance(a["id"], {"date": day, "amount": round((pts[-1][1] if pts else 0.0) + amount, 2)})

    def note(self, body: dict) -> dict:
        self._note(body)
        return self.moves()

    # --- ce que l'épargne rapporte --------------------------------------------------------------------
    def yields(self) -> dict:
        s = self.proj.settings()
        rows = [(a["name"], a["balance"], self.proj.rate_of(a, s)) for a in self._accounts() if (a["balance"] or 0) > 0]
        total = sum(b for _, b, _ in rows)
        gain = sum(b * r / 100 for _, b, r in rows)
        rate = gain / total * 100 if total else None
        infl = self.proj.inflation(s)
        reg = s["country"].get("regulated") or []
        own = " ".join(n for n, _, _ in rows).lower()
        best = max((r for r in reg if r["name"].lower() not in own), key=lambda r: r["rate"], default=None)
        return {"total": round(total, 2), "rate": None if rate is None else round(rate, 2), "one": rows[0][0] if len(rows) == 1 else None,
                "inflation": infl, "real": None if rate is None or infl["source"] == "aucune" else round(rate - infl["value"], 2), "gain": round(gain, 2),
                "taxed": bool(self.proj.taxed("livret")), "livret": any(r["name"] == "Livret A" for r in reg),
                "better": {"name": best["name"], "rate": best["rate"]} if best and rate is not None and best["rate"] > rate + .05 else None}
