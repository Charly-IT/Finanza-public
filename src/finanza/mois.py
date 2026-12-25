"""Analyse du mois : ce qui a été dépensé, comparé à d'habitude, et où le mois devrait finir.

Tout est compté à partir des opérations ; aucune IA ne devine un chiffre. « D'habitude » est la médiane des derniers mois à la même
date : un mois exceptionnel ne la déplace pas. L'argent mis de côté d'avance (dépenses planifiées) est compté à part."""
from __future__ import annotations

import calendar
import datetime as dt
import re
from collections import Counter
from statistics import median
from typing import Optional

from .recurrents import merchant, nice

PAST = 6                              # derniers mois qui font l'habitude
LEAST, SHARE = 15.0, .25              # en dessous, un écart n'en est pas un
SMALL = 10.0


class Month:
    def __init__(self, budget, subs):
        self.bud, self.subs = budget, subs

    def facts(self, month: str = "", today: Optional[dt.date] = None) -> dict:
        today = today or dt.date.today()
        month = month or today.strftime("%Y-%m")
        if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
            raise ValueError("Mois invalide.")
        cats, txs = {c["id"]: c for c in self.bud.categories()}, self.bud._tx()
        aside = {c["id"] for c in cats.values() if c.get("key") == "prevue"}
        rows: dict[str, list] = {}                    # mois → (jour, montant, opération), dépenses seulement
        for t in txs:
            c = cats.get(t.get("cat"))
            if c["kind"] == "depense" if c else t["amount"] < 0:
                rows.setdefault(t["date"][:7], []).append((int(t["date"][8:10]), -t["amount"], t))
        last = calendar.monthrange(int(month[:4]), int(month[5:7]))[1]
        now, day = month == today.strftime("%Y-%m"), min(today.day, last) if month == today.strftime("%Y-%m") else last
        mine = [r for r in rows.get(month, []) if r[0] <= day]
        before = sorted(m for m in rows if m < month)
        if before and min(r[0] for r in rows[before[0]]) > 7:
            before = before[1:]                       # le relevé commence en cours de mois : il fausserait l'habitude
        before = before[-PAST:]
        full = lambda l, d=31: sum(v for j, v, t in l if j <= d and t.get("cat") not in aside)      # noqa: E731
        spent, planned = sum(v for _, v, _ in mine), sum(v for _, v, t in mine if t.get("cat") in aside)
        out = {"month": month, "now": now, "day": day, "days": last, "base": len(before), "spent": round(spent, 2), "planned": round(planned, 2),
               "months": sorted({t["date"][:7] for t in txs}, reverse=True), "count": len(mine)}

        # le rythme, jour par jour
        out["curve"] = [round(sum(v for j, v, _ in mine if j <= d), 2) for d in range(1, day + 1)]
        usual = [round(median(full(rows[m], d) for m in before), 2) for d in range(1, last + 1)] if before else []
        out.update(usual=usual, usual_now=usual[day - 1] if usual else None, gap=round(spent - planned - usual[day - 1], 2) if usual else None, end=None)
        if now and day < last and len(before) >= 2:
            due = sum(x["amount"] for x in self.subs.rows(today) if today.isoformat() < x["next"] <= f"{month}-{last}")
            out["end"] = round(spent + max(median(full(rows[m]) - full(rows[m], day) for m in before), due), 2)
        s = self.bud.summary(month)
        out.update(income=s["income"], expected=s["expected"])

        # ce qui change, catégorie par catégorie
        def amounts(l: list, d: int = 31) -> tuple[Counter, Counter]:
            v, n = Counter(), Counter()
            for j, a, t in l:
                if j <= d and t.get("cat") in cats and t["cat"] not in aside:
                    v[t["cat"]] += a
                    n[t["cat"]] += 1
            return v, n
        got, moves = amounts(mine)[0], []
        if len(before) >= 2:
            past, whole = [amounts(rows[m], day)[0] for m in before], [amounts(rows[m]) for m in before]
            for k in {*got, *(k for p in past for k in p)}:
                rare = median(n[k] for _, n in whole) <= 1                   # un loyer, une assurance : le jour du mois ne veut rien dire
                if rare and now and day < last and not got[k]:
                    continue
                ref = median(v[k] for v, _ in whole) if rare else median(p[k] for p in past)
                gap = got[k] - ref
                if abs(gap) >= max(LEAST, SHARE * ref):
                    moves.append({"id": k, "name": cats[k]["name"], "icon": cats[k].get("icon", "list"), "spent": round(got[k], 2), "usual": round(ref, 2), "gap": round(gap, 2)})
        out["moves"] = sorted(moves, key=lambda x: -abs(x["gap"]))[:8]

        # budgets, avec la fin de mois probable
        kids = lambda c: {c["id"], *(x["id"] for x in cats.values() if x.get("parent") == c["id"])}           # noqa: E731
        out["budgets"] = []
        for c in cats.values():
            if c["kind"] == "depense" and c.get("budget"):
                fam = kids(c)
                part = lambda l, a, b: sum(v for j, v, t in l if a < j <= b and t.get("cat") in fam)          # noqa: E731, B023
                v = part(mine, 0, day)
                end = round(v + max(0.0, median(part(rows[m], day, 31) for m in before)), 2) if out["end"] is not None else None
                out["budgets"].append({"id": c["id"], "name": c["name"], "icon": c.get("icon", "list"), "spent": round(v, 2), "budget": c["budget"], "end": end})

        # les plus grosses dépenses, les commerces où l'on revient, et les petites sommes
        buys = [(v, t) for _, v, t in mine if v > 0]
        out["top"] = [{"id": t["id"], "name": nice(t["label"]), "date": t["date"], "amount": round(v, 2), "cat": t.get("cat")} for v, t in sorted(buys, key=lambda x: -x[0])[:5]]
        shops: dict[str, list] = {}
        for v, t in buys:
            if m := merchant(t["label"]):
                shops.setdefault(m, []).append((v, t))
        often = sorted((l for l in shops.values() if len(l) > 1), key=lambda l: -sum(v for v, _ in l))[:5]
        out["shops"] = [{"name": nice(l[0][1]["label"]).split(" · ")[0], "n": len(l), "amount": round(sum(v for v, _ in l), 2), "cat": l[0][1].get("cat")} for l in often]
        few = [v for v, _ in buys if v < SMALL]
        out["small"] = {"n": len(few), "amount": round(sum(few), 2), "under": SMALL}
        return out
