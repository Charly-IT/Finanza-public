"""Expatriation : comparer des destinations. Pour chacune, le salaire net, les dépenses sur place, l'installation, ce qui peut
s'épargner, et la somme à avoir avant de partir, rapprochée de l'épargne que la projection prévoit ce mois-là.

Les montants sont notés dans la monnaie du pays et convertis au cours du jour (Frankfurter, Banque centrale européenne).
Cotisations et impôt : un pourcentage du brut, ou un barème par tranches."""
from __future__ import annotations

import datetime as dt
import re
import secrets
from typing import Optional

from .accounts import _amount, _name
from .db import atomic
from .prevues import idx, key
from .projection import LONGEST, _coming, _pct
from .sources import SourceError

LIST, KEY = "destinations", "expat"
MAX = 12
CALM = 6                       # mois de dépenses à avoir d'avance pour partir sans compter sur le salaire


def _rows(rows) -> list[dict]:
    out = [{"name": _name(r.get("name")), "amount": round(_amount(r.get("amount") or 0), 2)} for r in (rows or [])[:20]]
    if any(r["amount"] < 0 for r in out):
        raise ValueError("Le montant doit être positif.")
    return [r for r in out if r["name"] and r["amount"]]


def _scale(s) -> Optional[dict]:
    """Barème par tranches : {"steps": [[largeur ou None, taux], …], "allow": abattement, "cap": plafond en % du revenu}, par an."""
    if not s:
        return None
    steps = [[None if w is None else abs(_amount(w)), _pct(r, 0, 70)] for w, r in (s.get("steps") or [])[:12]]
    return {"steps": steps, "allow": abs(_amount(s.get("allow") or 0)), "cap": _pct(s["cap"], 0, 70) if s.get("cap") else None} if steps else None


def income_tax(s: dict, year: float) -> float:
    """Impôt d'une année d'après un barème."""
    left, tax = max(0.0, year - s["allow"]), 0.0
    for width, rate in s["steps"]:
        part = left if width is None else min(left, width)
        tax, left = tax + part * rate / 100, left - part
    return min(tax, max(0.0, year) * s["cap"] / 100) if s.get("cap") else tax


def view(d: dict) -> dict:
    """Budget sur place d'une destination, dans sa monnaie."""
    gross = d["gross"] / 12 if d["per"] == "an" else d["gross"]
    social = gross * d["social"] / 100
    if d.get("social_cap"):
        social = min(social, d["social_cap"])
    tax = income_tax(d["scale"], (gross - social) * 12) / 12 if d.get("scale") and d["tax"] is None else gross * (d["tax"] or 0) / 100
    spend, upfront = d["rent"] + sum(c["amount"] for c in d["costs"]), d["rent"] * d["upfront"]
    setup, net = upfront + sum(c["amount"] for c in d["setup"]), gross - social - tax
    save = net - spend if gross else None
    return {**d, "gross_month": round(gross, 2), "social_month": round(social, 2), "tax_month": round(tax, 2), "net": round(net, 2), "spend": round(spend, 2), "advance": round(upfront, 2),
            "install": round(setup, 2), "save": None if save is None else round(save, 2), "save_pct": round(save / net * 100) if save is not None and net > 0 else None,
            "least": round(setup + spend, 2), "calm": round(setup + CALM * spend, 2)}


class Expat:
    def __init__(self, db, sources, projection):
        self.db, self.src, self.proj = db, sources, projection

    def _all(self) -> list[dict]:
        return self.db.kv_get(LIST, None) or []

    def _body(self, b: dict, cur: Optional[dict] = None) -> dict:
        d = {"name": "", "country": "", "currency": self.src.home(), "gross": 0.0, "per": "an", "social": 0.0, "social_cap": None, "tax": None, "scale": None,
             "rent": 0.0, "upfront": 0.0, "costs": [], "setup": [], "note": "", **(cur or {})}
        if "name" in b or not cur:
            d["name"] = _name(b.get("name"))
            if not d["name"]:
                raise ValueError("Donne un nom à la destination.")
        if "country" in b:
            c = str(b["country"] or "").upper()
            if c and not re.fullmatch(r"[A-Z]{2}", c):
                raise ValueError("Pays invalide.")
            d["country"] = c
        if "currency" in b:
            c = str(b["currency"] or "").upper()
            if not re.fullmatch(r"[A-Z]{3}", c):
                raise ValueError("Devise invalide : trois lettres, par exemple CHF.")
            d["currency"] = c
        for k in ("gross", "rent", "social_cap"):
            if k in b:
                d[k] = round(_amount(b[k] or 0), 2) or (None if k == "social_cap" else 0.0)
                if (d[k] or 0) < 0:
                    raise ValueError("Le montant doit être positif.")
        if "per" in b:
            d["per"] = "mois" if b["per"] == "mois" else "an"
        if "social" in b:
            d["social"] = _pct(b["social"] or 0, 0, 70)
        if "tax" in b:
            d["tax"] = None if b["tax"] in (None, "") else _pct(b["tax"], 0, 70)
        if "scale" in b:
            d["scale"] = _scale(b["scale"])
        if "upfront" in b:
            d["upfront"] = _pct(b["upfront"] or 0, 0, 24)
        for k in ("costs", "setup"):
            if k in b:
                d[k] = _rows(b[k])
        if "note" in b:
            d["note"] = str(b["note"] or "").strip()[:400]
        return d

    @atomic
    def _store(self, body: dict, did: Optional[str] = None) -> None:
        l = self._all()
        if did is None:
            if len(l) >= MAX:
                raise ValueError(f"{MAX} destinations au plus.")
            l.append({"id": "d" + secrets.token_hex(4), **self._body(body)})
        else:
            i = next((i for i, d in enumerate(l) if d["id"] == did), None)
            if i is None:
                raise KeyError(did)
            l[i] = self._body(body, l[i])
        self.db.kv_set(LIST, l)

    def add(self, body: dict) -> dict:
        self._store(body)
        return self.state()

    def update(self, did: str, body: dict) -> dict:
        self._store(body, did)
        return self.state()

    @atomic
    def delete(self, did: str) -> None:
        l = self._all()
        if all(d["id"] != did for d in l):
            raise KeyError(did)
        self.db.kv_set(LIST, [d for d in l if d["id"] != did])

    @atomic
    def leave(self, body: dict) -> None:
        """Le mois du départ."""
        self.db.kv_set(KEY, {"date": _coming(body["date"]) if body.get("date") else None})

    def state(self) -> dict:
        home, now, date = self.src.home(), dt.date.today().strftime("%Y-%m"), (self.db.kv_get(KEY, None) or {}).get("date")
        months = idx(date) - idx(now) if date else 0
        ready = self.proj.compute(None, date)["ready"] if 0 < months <= LONGEST else None
        rates, items = {}, []
        for d in self._all():
            c = d["currency"]
            if c not in rates:
                try:
                    rates[c] = self.src.convert(1.0, c, home)
                except SourceError:
                    rates[c] = None
            v, k = view(d), rates[c]
            v["home"] = {f: None if v[f] is None else round(v[f] * k, 2) for f in ("net", "spend", "save", "install", "least", "calm", "rent")} if k else None
            if v["home"] and ready is not None:
                gap = v["home"]["calm"] - ready
                v["ready"] = {"ok": gap <= 0, "missing": round(max(0.0, gap), 2), "pct": min(100, round(ready / v["home"]["calm"] * 100)) if v["home"]["calm"] > 0 else 100}
            items.append(v)
        best = max((v for v in items if v["home"] and v["home"]["save"] is not None), key=lambda v: v["home"]["save"], default=None)
        return {"date": date if months > 0 else None, "months": max(0, months), "ready": ready, "currency": home, "calm": CALM, "items": items,
                "first": key(idx(now) + 1), "best": {"name": best["name"], "save": best["home"]["save"]} if best and len(items) > 1 and best["home"]["save"] > 0 else None}
