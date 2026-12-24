"""Projection du patrimoine et règles de calcul.

Règles (modifiables) : un rendement annuel par type de compte, remplaçable compte par compte ; un versement mensuel
par compte (pour un emprunt : la mensualité, qui fait baisser la dette), ou bien ce que le plan du mois met de côté, paye après
paye, avec les salaires à venir et la prime ; l'inflation, lue chez Eurostat si la source
est activée, sinon un taux choisi. La projection donne, année après année, le patrimoine en euros courants et en
euros d'aujourd'hui (corrigé de l'inflation), ce qui a été versé, et trois scénarios : prudent, central, favorable."""
from __future__ import annotations

import datetime as dt
import re
from typing import Optional

from .accounts import TYPES, Accounts, _amount
from .db import Database, atomic
from .plan import tried
from .prevues import idx, key
from . import pays

DEFAULT_RATES = {"courant": 0.0, "livret": 2.0, "epargne": 2.5, "bourse": 6.0, "assurance_vie": 3.5, "retraite": 5.0,
                 "crypto": 5.0, "immobilier": 2.0, "autre": 0.0, "emprunt": 3.5}
SPREAD = 2.0                    # écart des scénarios prudent / favorable, en points, sur les placements
DEFAULT_INFLATION = 2.0
LONGEST = 600                   # cinquante ans, en mois
INVESTED = ("bourse", "assurance_vie", "retraite")
NEW = "~"                       # épargne à venir, sans compte où la verser
# paliers : la première série dont assez peu sont franchis pour rester lisible
MILESTONES = ((5_000, 10_000, 20_000, 30_000, 50_000, 75_000, 100_000, 150_000, 200_000, 300_000, 500_000, 750_000, 1_000_000, 1_500_000, 2_000_000),
              (10_000, 25_000, 50_000, 100_000, 250_000, 500_000, 1_000_000, 2_000_000, 5_000_000))
SHOWN = 6


def _pct(v, lo=-50.0, hi=50.0) -> float:
    x = _amount(v)
    if not lo <= x <= hi:
        raise ValueError(f"Un taux doit être compris entre {lo:g} % et {hi:g} %.")
    return round(x, 2)


def _coming(v) -> str:
    m = str(v)[:7]
    if not re.fullmatch(r"20\d{2}-(0[1-9]|1[0-2])", m) or not 0 < idx(m) - idx(dt.date.today().strftime("%Y-%m")) <= LONGEST:
        raise ValueError("Choisis un mois à venir.")
    return m


class Projection:
    def __init__(self, db: Database, accounts: Accounts, sources=None):
        self.db, self.acc, self.src = db, accounts, sources
        self.plan = self.goals = self.ages = self.due = None    # plan du mois, objectifs, ancienneté et impôt des enveloppes : branchés par api.py

    def settings(self) -> dict:
        s = self.db.kv_get("projection", None) or {}
        own = s.get("rates") or {}                            # taux choisis à la main ; les autres suivent le pays et les marchés
        auto = pays.auto_rates(self.country(), self.src, DEFAULT_RATES)
        return {"rates": {k: own.get(k, auto.get(k, {}).get("rate", v)) for k, v in DEFAULT_RATES.items()},
                "own_rates": sorted(k for k in own if k in DEFAULT_RATES),
                "auto": auto, "country": pays.country(self.country()), "accounts": s.get("accounts") or {},
                "inflation": s.get("inflation") or {"mode": "auto", "value": DEFAULT_INFLATION}, "years": int(s.get("years") or 20),
                "until": s["until"] if (s.get("until") or "") > dt.date.today().strftime("%Y-%m") else None, "follow": s.get("follow"), "growth": float(s.get("growth") or 0)}

    def rate_of(self, a: dict, s: dict) -> float:
        """Le rendement d'un compte : le sien, sinon celui du produit réglementé qui porte son nom (LEP, LDDS…), sinon celui de son type."""
        own = (s["accounts"].get(a["id"]) or {}).get("rate")
        if own is not None:
            return own
        if a["type"] == "livret" and "livret" not in s["own_rates"]:
            for r in s["country"].get("regulated") or []:
                if re.search(rf"\b{re.escape(r['name'])}\b", a["name"], re.I):
                    return r["rate"]
        return s["rates"].get(a["type"], 0.0)

    def taxed(self, kind: str) -> Optional[float]:
        return pays.tax_rate(self.country(), kind)

    def country(self) -> str:
        return (self.db.kv_get("profile", None) or {}).get("country") or "FR"

    def save(self, body: dict) -> dict:
        self._store(body)
        return self.compute()

    @atomic
    def _store(self, body: dict) -> None:
        old = self.db.kv_get("projection", None) or {}
        s = {"rates": dict(old.get("rates") or {}), "accounts": old.get("accounts") or {},
             "inflation": old.get("inflation") or {"mode": "auto", "value": DEFAULT_INFLATION}, "years": int(old.get("years") or 20),
             "until": old.get("until"), "follow": old.get("follow"), "growth": float(old.get("growth") or 0)}
        if "rates" in body:
            for k, v in (body["rates"] or {}).items():
                if k in TYPES:
                    if v in (None, "", "auto"):
                        s["rates"].pop(k, None)              # retour au taux automatique
                    else:
                        s["rates"][k] = _pct(v)
        if "accounts" in body:
            ids = {a["id"] for a in self.acc._list()}
            for aid, v in (body["accounts"] or {}).items():
                if aid not in ids:
                    continue
                cur = s["accounts"].get(aid, {})
                if "rate" in v:
                    cur["rate"] = None if v["rate"] in (None, "") else _pct(v["rate"])
                if "monthly" in v:
                    m = 0.0 if v["monthly"] in (None, "") else _amount(v["monthly"])
                    if abs(m) > 1_000_000:
                        raise ValueError("Versement mensuel trop grand.")
                    cur["monthly"] = round(m, 2)
                if "share" in v:
                    cur["share"] = None if v["share"] in (None, "") else _pct(v["share"], 0, 100)
                s["accounts"][aid] = cur
        if "inflation" in body:
            i = body["inflation"] or {}
            mode = i.get("mode", "auto")
            if mode not in ("auto", "manuel", "aucune"):
                raise ValueError("Mode d'inflation inconnu.")
            s["inflation"] = {"mode": mode, "value": _pct(i.get("value", s["inflation"].get("value", DEFAULT_INFLATION)), -5, 30)}
        if "years" in body:
            y = int(body["years"])
            if not 1 <= y <= 50:
                raise ValueError("Entre 1 et 50 ans.")
            s["years"], s["until"] = y, None
        if body.get("until"):
            s["until"] = _coming(body["until"])
        if "follow" in body:
            s["follow"] = None if body["follow"] is None else bool(body["follow"])
        if "growth" in body:
            s["growth"] = _pct(body["growth"] or 0, 0, 20)
        self.db.kv_set("projection", s)

    def inflation(self, s: dict) -> dict:
        i = s["inflation"]
        if i["mode"] == "aucune":
            return {"value": 0.0, "source": "aucune"}
        if i["mode"] == "auto" and self.src is not None and self.src.installed("eurostat"):
            try:
                own = pays.country(self.country())["eurostat"]
                last = self.src.inflation(self.country() if own else "FR")["last"]
                return {"value": float(last["value"]), "source": "Eurostat" if own else "Eurostat (France)", "month": last["month"]}
            except Exception:                                   # noqa: BLE001  source en panne : taux choisi
                pass
        return {"value": float(i.get("value", DEFAULT_INFLATION)), "source": "taux choisi"}

    def attempt(self, body: dict) -> dict:
        """« Et si… » : la même projection avec d'autres montants, sans rien enregistrer."""
        rate = body.get("rate")
        return self.compute(what={**tried(body), **({"rate": _pct(rate)} if rate not in (None, "") else {})})

    def compute(self, years: Optional[int] = None, until: Optional[str] = None, what: Optional[dict] = None) -> dict:
        """`years` ou `until` (« 2031-08 ») : l'horizon, sinon celui des réglages. `what` : des montants essayés sans rien enregistrer
        (net, living, cushion, amount, raises : ceux du plan du mois ; rate : le rendement des placements)."""
        s, now = self.settings(), idx(dt.date.today().strftime("%Y-%m"))
        until = _coming(until) if until else None if years else s["until"]
        n = min(LONGEST, max(1, idx(until) - now)) if until else (years or s["years"]) * 12
        infl = self.inflation(s)
        goals = [g for g in (self.goals.list() if self.goals else []) if g.get("accounts") and not g["reached"]]
        far = max([n] + [min(LONGEST, idx(g["date"][:7]) - now) for g in goals if g.get("date")])
        accs, own = self.acc.list(), s["accounts"]
        fixed = any((own.get(a["id"]) or {}).get("monthly") for a in accs if a["group"] != "dettes")
        rate = (what or {}).pop("rate", None)
        flows = self.plan.flows(far + 1, s["growth"], what) if self.plan is not None else None
        known, follow = flows is not None, s["follow"] if s["follow"] is not None else not fixed
        if not follow and not what:
            flows = None
        rows = []
        for a in accs:
            o = own.get(a["id"]) or {}
            fed = flows is not None and (a["id"] in flows["parts"] or a["id"] in flows["livrets"])
            if a["balance"] is None and not o.get("monthly") and not fed:
                continue
            r = self.rate_of(a, s)
            if rate is not None and a["type"] in INVESTED:
                r = rate
            rows.append({"id": a["id"], "name": a["name"], "type": a["type"], "type_label": a["type_label"], "group": a["group"], "debt": a["group"] == "dettes",
                         "balance": a["balance"] or 0.0, "rate": r, "own_rate": o.get("rate") is not None, "monthly": o.get("monthly", 0.0), "share": o.get("share")})
        if not rows:
            flows = None
        if flows is not None:                                     # pas encore de livret ou de placement où verser : l'épargne se compte à part
            rows.append({"id": NEW, "name": "Épargne à venir", "type": "livret", "type_label": TYPES["livret"][0], "group": TYPES["livret"][1], "debt": False, "balance": 0.0,
                         "rate": s["rates"]["livret"], "own_rate": False, "monthly": 0.0, "share": None})
        end_of, paid_in, first = {}, dict.fromkeys((r["id"] for r in rows), 0.0), dict.fromkeys((r["id"] for r in rows), 0.0)
        track = {g["id"]: [] for g in goals}

        def run(delta: float, upto: int) -> list[tuple]:
            vals, put, todo = {r["id"]: r["balance"] for r in rows}, dict.fromkeys((r["id"] for r in rows), 0.0), list((flows or {}).get("rows") or [])
            total = lambda: sum(-vals[r["id"]] if r["debt"] else vals[r["id"]] for r in rows)                      # noqa: E731
            invested = total()
            out = [(invested, invested)]

            def give(aid: str, amount: float) -> float:
                nonlocal invested
                amount = max(-vals[aid], amount)
                vals[aid] += amount
                put[aid] += amount
                invested += amount
                return amount

            def pour(x: dict) -> None:
                left, parts = x["livrets"], flows["parts"]
                rest = x["rest"] if parts else 0.0
                left += 0.0 if parts else x["rest"]
                for aid, cap in flows["livrets"].items():
                    left -= give(aid, min(left, max(0.0, cap - vals[aid])) if cap and left > 0 else left)
                    if abs(left) < .005:
                        break
                if left > 0 and parts:                              # les livrets sont pleins : le reste va aux placements
                    rest, left = rest + left, 0.0
                for aid, p in parts.items():
                    give(aid, rest * p)
                give(NEW, left)

            for m in range(1, upto + 1):
                up = (1 + s["growth"] / 100) ** ((m - 1) // 12)
                for r in rows:
                    v = vals[r["id"]]
                    if r["debt"]:                                 # la dette produit des intérêts, la mensualité la réduit
                        # sans mensualité notée, on ne sait pas comment elle est remboursée : elle reste stable (au lieu
                        # de gonfler de ses intérêts comme si rien n'était jamais payé)
                        if r["monthly"]:
                            if v > 0:
                                invested += min(r["monthly"], v)
                            vals[r["id"]] = max(0.0, v * (1 + r["rate"] / 100) ** (1 / 12) - r["monthly"]) if v > 0 else 0.0
                        continue
                    vals[r["id"]] = v * (1 + (r["rate"] + (delta if r["rate"] > 0 else 0)) / 100) ** (1 / 12)
                    if flows is None and r["monthly"]:
                        give(r["id"], r["monthly"] * up)
                while todo and idx(todo[0]["month"]) <= now + m:
                    pour(todo.pop(0))
                out.append((total(), invested))
                if delta == 0.0:
                    for g in goals:
                        track[g["id"]].append(sum((-1 if r["debt"] else 1) * vals[r["id"]] for r in rows if r["id"] in g["accounts"]))
                    if m == min(12, n):
                        first.update({k: v / m for k, v in put.items()})
                    if m == n:
                        end_of.update(vals)
                        paid_in.update(put)
            return out

        central, low, high = run(0.0, far), run(-SPREAD, n), run(SPREAD, n)
        point = lambda m: {"month": key(now + m), "year": (now + m) // 12, "n": round(m / 12, 2), "nominal": round(central[m][0], 2),       # noqa: E731
                           "real": round(central[m][0] / (1 + infl["value"] / 100) ** (m / 12), 2), "invested": round(central[m][1], 2), "low": round(low[m][0], 2), "high": round(high[m][0], 2)}
        series = [point(m) for m in sorted({*range(0, n + 1, 12), n})]
        curve = [point(m) for m in range(n + 1)] if n <= 120 else series
        start, end = series[0]["nominal"], series[-1]
        hit = lambda vals, goal: next((m for m, v in enumerate(vals) if v >= goal), None)                          # noqa: E731
        path = [c[0] for c in central[:n + 1]]
        reached = [[(x, m) for x in scale if x > start and (m := hit(path, x)) is not None] for scale in MILESTONES]
        miles = [{"amount": x, "month": key(now + m), "year": (now + m) // 12} for x, m in next((l for l in reached if len(l) <= SHOWN), reached[-1][-SHOWN:])]
        dates = [{"month": r["from"], "kind": "salaire", "amount": r["net"]} for r in (flows or {}).get("raises") or []] + (self.ages() if self.ages else [])
        if flows and flows["full"]:
            dates.append({"month": flows["full"], "kind": "coussin", "amount": flows["target"]})
        aims = []
        for g in goals:
            m, d = hit(track[g["id"]], g["target"]), g["date"][:7] if g.get("date") else None
            at = track[g["id"]][idx(d) - now - 1] if d and 0 < idx(d) - now <= far else None
            x = {"id": g["id"], "name": g["name"], "target": g["target"], "month": d, "at": None if at is None else round(at, 2), "reached": key(now + m + 1) if m is not None else None}
            aims.append(x)
            if d and d > key(now):
                dates.append({**x, "kind": "objectif"})
        dates = sorted((d for d in dates if d["month"] <= key(now + far)), key=lambda d: d["month"])
        if flows is not None:
            for r in rows:
                if not r["debt"]:
                    r["monthly"] = round(first[r["id"]], 2)
            rows = [r for r in rows if r["id"] != NEW or end_of.get(NEW, 0) >= 1]
        final = end_of
        # Impôt dû si tout était vendu au bout de la projection : taux du pays, appliqué aux gains de chaque compte
        code, tax, taxed, by = self.country(), 0.0, False, {a["id"]: a for a in accs}
        for r in rows:
            t = pays.tax_rate(code, r["type"])
            if r["debt"] or t is None:
                continue
            gain = final.get(r["id"], 0.0) - r["balance"] - paid_in[r["id"]]
            if gain > 0:
                due = self.due(by.get(r["id"]), gain, n / 12) if self.due else None                     # un PEA de plus de cinq ans est moins imposé
                tax += gain * t / 100 if due is None else due
                taxed = True
        return {"settings": s, "years": None if until else n // 12, "until": key(now + n), "months": n, "inflation": infl, "accounts": rows, "series": series, "curve": curve, "milestones": miles,
                "dates": dates, "goals": aims, "plan": {"known": known, "on": flows is not None, **({k: flows[k] for k in ("net", "living", "target", "amount", "raises")} if flows else {})},
                "ready": round(sum(final.get(r["id"], 0.0) for r in rows if r["group"] not in ("biens", "dettes")), 2),
                "end": end, "gains": round(end["nominal"] - end["invested"], 2),
                "tax": round(tax, 2) if taxed else None, "after_tax": round(end["nominal"] - tax, 2) if taxed else None, "monthly_total": round(sum(r["monthly"] for r in rows if not r["debt"]), 2),
                "types": [{"id": k, "label": v[0]} for k, v in TYPES.items()]}
