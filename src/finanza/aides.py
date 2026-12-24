"""Prime d'activité (France) : estimation d'après les fiches de paye, avec la formule publique de la Caf.

Le barème est dans regles_pays.json (il change chaque 1er avril) et se relit chaque jour sur GitHub. Seule la Caf fixe le montant réel."""
from __future__ import annotations

from typing import Optional

from . import pays
from .db import atomic

KEY = "aides"
SITUATION = {"seul": True, "apprenti": False, "loge": False}      # seul et sans enfant ; apprenti ou étudiant ; logé gratuitement, propriétaire ou aide au logement
NEAR = 1.6                                                          # au-delà de 1,6 smic, une personne seule n'y a plus droit : la carte ne s'affiche pas


def bonus(r: float, b: dict) -> float:
    """Bonification individuelle, qui monte avec le revenu."""
    if r <= b["bonus_from"]:
        return 0.0
    if r <= b["smic"]:
        return b["bonus_smic"] * (r - b["bonus_from"]) / (b["smic"] - b["bonus_from"])
    if r >= b["bonus_top"]:
        return b["bonus_max"]
    return b["bonus_smic"] + (b["bonus_max"] - b["bonus_smic"]) * (r - b["smic"]) / (b["bonus_top"] - b["smic"])


class Aids:
    def __init__(self, db, ws, payroll):
        self.db, self.ws, self.pay = db, ws, payroll

    def _months(self) -> list[dict]:
        """Revenu retenu par la Caf, mois par mois : le net social de la fiche ; à défaut, le net avant impôt."""
        by: dict = {}
        for x in self.pay.state()["slips"]:
            v = x.get("social") or x.get("net") or (x.get("paid") or 0) + (x.get("tax") or 0)
            m = by.setdefault(x["month"], {"month": x["month"], "income": 0.0, "exact": True})
            m["income"], m["exact"] = m["income"] + v, m["exact"] and bool(x.get("social"))
        return [{**m, "income": round(m["income"], 2)} for _k, m in sorted(by.items())][-3:]

    def state(self) -> Optional[dict]:
        c = pays.country(self.ws.profile()["country"])
        b, sit, ms = (c.get("aids") or {}).get("prime"), {**SITUATION, **(self.db.kv_get(KEY, None) or {})}, self._months()
        if not b or not ms:
            return None
        avg = sum(m["income"] for m in ms) / len(ms)
        if avg > NEAR * b["smic"]:
            return None
        out = {"situation": sit, "since": b["since"], "months": ms, "income": round(avg, 2), "floor": b["student"], "amount": None, "status": "inconnu", "approx": len(ms) < 3 or not all(m["exact"] for m in ms), "low": []}
        if not sit["seul"]:
            return out
        v = b["base"] + b["share"] * avg + bonus(avg, b) - avg - (b["housing"] if sit["loge"] else 0)
        v = round(v, 2) if v >= b["min"] else 0.0
        low = [m["month"] for m in ms if m["income"] <= b["student"]] if sit["apprenti"] else []
        return {**out, "amount": v, "low": low, "status": "seuil" if low else "oui" if v else "non"}

    @atomic
    def save(self, body: dict) -> Optional[dict]:
        self.db.kv_set(KEY, {**SITUATION, **(self.db.kv_get(KEY, None) or {}), **{k: bool(body[k]) for k in SITUATION if k in body}})
        return self.state()
