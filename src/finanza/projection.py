"""Projection du patrimoine et règles de calcul.

Règles (modifiables) : un rendement annuel par type de compte, remplaçable compte par compte ; un versement mensuel
par compte (pour un emprunt : la mensualité, qui fait baisser la dette) ; l'inflation, lue chez Eurostat si la source
est installée, sinon un taux choisi. La projection donne, année après année, le patrimoine en euros courants et en
euros d'aujourd'hui (corrigé de l'inflation), ce qui a été versé, et trois scénarios : prudent, central, favorable."""
from __future__ import annotations

import datetime as dt
from typing import Optional

from .accounts import TYPES, Accounts, _amount
from .db import Database, atomic
from . import pays

DEFAULT_RATES = {"courant": 0.0, "livret": 2.0, "epargne": 2.5, "bourse": 6.0, "assurance_vie": 3.5, "retraite": 5.0,
                 "crypto": 5.0, "immobilier": 2.0, "autre": 0.0, "emprunt": 3.5}
SPREAD = 2.0                    # écart des scénarios prudent / favorable, en points, sur les placements
DEFAULT_INFLATION = 2.0
MILESTONES = (10_000, 25_000, 50_000, 100_000, 250_000, 500_000, 1_000_000, 2_000_000)


def _pct(v, lo=-50.0, hi=50.0) -> float:
    x = _amount(v)
    if not lo <= x <= hi:
        raise ValueError(f"Un taux doit être compris entre {lo:g} % et {hi:g} %.")
    return round(x, 2)


class Projection:
    def __init__(self, db: Database, accounts: Accounts, sources=None):
        self.db, self.acc, self.src = db, accounts, sources

    def settings(self) -> dict:
        s = self.db.kv_get("projection", None) or {}
        own = s.get("rates") or {}                            # taux choisis à la main ; les autres suivent le pays et les marchés
        auto = pays.auto_rates(self.country(), self.src, DEFAULT_RATES)
        return {"rates": {k: own.get(k, auto.get(k, {}).get("rate", v)) for k, v in DEFAULT_RATES.items()},
                "own_rates": sorted(k for k in own if k in DEFAULT_RATES),
                "auto": auto, "country": pays.country(self.country()), "accounts": s.get("accounts") or {},
                "inflation": s.get("inflation") or {"mode": "auto", "value": DEFAULT_INFLATION}, "years": int(s.get("years") or 20)}

    def country(self) -> str:
        return (self.db.kv_get("profile", None) or {}).get("country") or "FR"

    def save(self, body: dict) -> dict:
        self._store(body)
        return self.compute()

    @atomic
    def _store(self, body: dict) -> None:
        old = self.db.kv_get("projection", None) or {}
        s = {"rates": dict(old.get("rates") or {}), "accounts": old.get("accounts") or {},
             "inflation": old.get("inflation") or {"mode": "auto", "value": DEFAULT_INFLATION}, "years": int(old.get("years") or 20)}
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
            s["years"] = y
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

    def compute(self, years: Optional[int] = None) -> dict:
        s = self.settings()
        years = years or s["years"]
        infl = self.inflation(s)
        accs = [a for a in self.acc.list() if a["balance"] is not None or (s["accounts"].get(a["id"]) or {}).get("monthly")]
        rows = []
        for a in accs:
            o = s["accounts"].get(a["id"]) or {}
            rate = o.get("rate") if o.get("rate") is not None else s["rates"].get(a["type"], 0.0)
            rows.append({"id": a["id"], "name": a["name"], "type": a["type"], "type_label": a["type_label"], "debt": a["group"] == "dettes",
                         "balance": a["balance"] or 0.0, "rate": rate, "own_rate": o.get("rate") is not None, "monthly": o.get("monthly", 0.0)})

        final: dict = {}

        def run(delta: float) -> list[dict]:
            vals = {r["id"]: r["balance"] for r in rows}
            invested = sum(-r["balance"] if r["debt"] else r["balance"] for r in rows)
            out = [{"year": 0, "nominal": round(invested, 2), "invested": round(invested, 2)}]
            for m in range(1, years * 12 + 1):
                for r in rows:
                    v = vals[r["id"]]
                    if r["debt"]:                                 # la dette produit des intérêts, la mensualité la réduit
                        # sans mensualité notée, on ne sait pas comment elle est remboursée : elle reste stable (au lieu
                        # de gonfler de ses intérêts comme si rien n'était jamais payé)
                        if r["monthly"]:
                            v = max(0.0, v * (1 + r["rate"] / 100) ** (1 / 12) - r["monthly"]) if v > 0 else 0.0
                        if vals[r["id"]] > 0:
                            invested += min(r["monthly"], vals[r["id"]])
                    else:
                        rr = r["rate"] + (delta if r["rate"] > 0 else 0)
                        v = v * (1 + rr / 100) ** (1 / 12) + r["monthly"]
                        invested += r["monthly"]
                    vals[r["id"]] = v
                if m % 12 == 0:
                    tot = sum(-v if r["debt"] else v for r, v in ((r, vals[r["id"]]) for r in rows))
                    out.append({"year": m // 12, "nominal": round(tot, 2), "invested": round(invested, 2)})
            if delta == 0.0:
                final.update(vals)
            return out

        central, low, high = run(0.0), run(-SPREAD), run(SPREAD)
        y0 = dt.date.today().year
        series = []
        for c, lo_, hi_ in zip(central, low, high):
            k = (1 + infl["value"] / 100) ** c["year"]
            series.append({"year": y0 + c["year"], "n": c["year"], "nominal": c["nominal"], "real": round(c["nominal"] / k, 2),
                           "invested": c["invested"], "low": lo_["nominal"], "high": hi_["nominal"]})
        start = series[0]["nominal"]
        miles = []
        for mlt in MILESTONES:
            if mlt <= start:
                continue
            hit = next((p for p in series if p["nominal"] >= mlt), None)
            if hit:
                miles.append({"amount": mlt, "year": hit["year"]})
            if len(miles) >= 3:
                break
        end = series[-1]
        # Impôt dû si tout était vendu au bout de la projection : taux du pays, appliqué aux gains de chaque compte
        code, tax, taxed = self.country(), 0.0, False
        for r in rows:
            t = pays.tax_rate(code, r["type"])
            if r["debt"] or t is None:
                continue
            gain = final.get(r["id"], 0.0) - r["balance"] - r["monthly"] * years * 12
            if gain > 0:
                tax += gain * t / 100
                taxed = True
        return {"settings": s, "years": years, "inflation": infl, "accounts": rows, "series": series, "milestones": miles,
                "end": end, "gains": round(end["nominal"] - end["invested"], 2),
                "tax": round(tax, 2) if taxed else None, "after_tax": round(end["nominal"] - tax, 2) if taxed else None, "monthly_total": round(sum(r["monthly"] for r in rows if not r["debt"]), 2),
                "types": [{"id": k, "label": v[0]} for k, v in TYPES.items()]}
