"""Impôts : calendrier fiscal du pays, choses à faire, et comparaison des enveloppes (PEA ou compte-titres, ISA, CELI…).

Les dates viennent de regles_pays.json, relu chaque jour sur GitHub. Une date estimée est signalée comme telle. Les
échéances se cochent, et se rappellent d'elles-mêmes par notification une semaine avant (alerte « Impôts »)."""
from __future__ import annotations

import datetime as dt
import re
import secrets
from typing import Optional

from . import pays
from .accounts import _amount
from .db import atomic
from .declaration import PEA, Declaration, gain_tax

KEY = "impots"
# Campagne française 2026 (ouverture ; limites en ligne des zones 1, 2 et 3). Les années suivantes sont estimées : même jour de la semaine.
FR_REF = (dt.date(2026, 4, 9), (dt.date(2026, 5, 21), dt.date(2026, 5, 28), dt.date(2026, 6, 4)))


def _shift(ref: dt.date, year: int) -> dt.date:
    d = ref.replace(year=year)
    k = (ref.weekday() - d.weekday()) % 7
    return d + dt.timedelta(days=k - 7 if k > 3 else k)


def _later(d: dt.date, years: int) -> dt.date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:                                     # 29 février
        return d.replace(year=d.year + years, day=28)


def zone_fr(dep: str) -> Optional[int]:
    d = (dep or "").strip().upper()
    if d in ("2A", "2B"):
        return 2
    if not re.fullmatch(r"\d{1,3}", d):
        return None
    n = int(d)
    if n <= 0 or 95 < n < 971 or n > 976:
        return None
    return 1 if n <= 19 else 2 if n <= 54 else 3


def _roll(d: dt.date) -> dt.date:
    while d.weekday() > 4:
        d += dt.timedelta(days=1)
    return d


def after_tax(e: dict, start: float, monthly: float, years: int, rate: float, age: float = 0) -> dict:
    """Valeur nette d'impôt après une vente totale au bout de `years` ans. Ce qui dépasse un plafond n'est pas versé.
    age : années déjà passées depuis l'ouverture de l'enveloppe."""
    k = (1 + (rate - e.get("fees", 0.0)) / 100) ** (1 / 12)
    v = paid = year_paid = 0.0
    drag, free = e.get("drag", 0.0) / 100 / 12, e.get("drag_free", 0.0)
    for m in range(years * 12):
        if m % 12 == 0:
            year_paid = 0.0
        want = monthly + (start if m == 0 else 0)
        if e.get("cap") is not None:
            want = min(want, max(0.0, e["cap"] - paid))
        if e.get("year_cap") is not None:
            want = min(want, max(0.0, e["year_cap"] - year_paid))
        paid, year_paid = paid + want, year_paid + want
        v = (v + want) * k
        v -= max(0.0, v - free) * drag
    gain = max(0.0, v - paid)
    tax = gain_tax(e, gain, years + (age if e.get("early") else 0))
    return {"paid": round(paid, 2), "gross": round(v, 2), "tax": round(tax, 2), "net": round(v - tax, 2),
            "capped": paid + 1 < start + monthly * 12 * years}


class Taxes:
    def __init__(self, db, ws, accounts, src=None, ibkr=None):
        self.db, self.ws, self.acc, self.src = db, ws, accounts, src
        self.decl = Declaration(db, ws, accounts, ibkr, src) if ibkr is not None else None

    def _st(self) -> dict:
        s = self.db.kv_get(KEY, None) or {}
        return {"done": s.get("done") or {}, "custom": s.get("custom") or [], "dep": s.get("dep") or "", "losses": s.get("losses") or 0, "costs": s.get("costs") or {}}

    @staticmethod
    def _kind(a: dict) -> Optional[str]:
        return "pea" if a["type"] == "bourse" and PEA.search(a["name"]) else "av" if a["type"] == "assurance_vie" else None

    def _ages(self, today: dt.date) -> list[dict]:
        """France : les enveloppes dont l'ancienneté compte, d'après la date d'ouverture notée sur le compte."""
        out = []
        for a in self.acc.list():
            kind = self._kind(a)
            if not kind or not a.get("opened"):
                continue
            d, n = dt.date.fromisoformat(a["opened"]), 5 if kind == "pea" else 8
            out.append({"id": a["id"], "kind": kind, "name": a["name"], "years": n, "age": round((today - d).days / 365.25, 2), "date": _later(d, n)})
        return out

    def ages(self) -> list[dict]:
        """Les anniversaires d'enveloppes à venir, pour les dates clés de la projection."""
        today = dt.date.today()
        return [{"month": a["date"].strftime("%Y-%m"), "kind": "age", "name": a["name"], "years": a["years"]}
                for a in (self._ages(today) if self.ws.profile()["country"] == "FR" else ()) if a["date"] > today]

    def due(self, a: Optional[dict], gain: float, years: float) -> Optional[float]:
        """Impôt sur le gain d'un compte vendu dans `years` ans, quand son ancienneté compte (PEA, assurance vie) ; None : taux de son type."""
        kind = self._kind(a) if a and self.ws.profile()["country"] == "FR" else None
        env = next((e for e in pays.country("FR").get("compare") or [] if e["id"] == kind), None)
        if env is None:
            return None
        age = (dt.date.today() - dt.date.fromisoformat(a["opened"])).days / 365.25 if a.get("opened") else 0.0
        return gain_tax(env, gain, age + years)

    # --- calendrier ----------------------------------------------------------------------------
    def calendar(self, today: Optional[dt.date] = None) -> dict:
        today = today or dt.date.today()
        s, code = self._st(), self.ws.profile()["country"]
        c = pays.country(code)
        rows, kinds = [], {a["type"] for a in self.acc.list()}

        def put(rid, d, text, est=False, note="", custom=False, far=False, only=()):      # only : comptes sans lesquels la date ne concerne pas l'utilisateur
            if today - dt.timedelta(days=20) <= d and (far or d <= today + dt.timedelta(days=400)):
                key = rid if custom else f"{d.year}:{rid}"
                rows.append({"key": key, "date": d.isoformat(), "days": (d - today).days, "text": text, "note": note, "estimated": est,
                             "done": bool(s["done"].get(key)), "custom": custom, "mine": not only or bool(kinds & set(only))})

        stock, coins = self.decl.abroad() if self.decl and code == "FR" else ([], [])
        for y in range(today.year - 1, today.year + 3):
            if code == "FR":
                est, z = y != 2026, zone_fr(s["dep"])
                put("fr-open", _shift(FR_REF[0], y), "Ouverture de la déclaration de revenus en ligne", est)
                lim = _shift(FR_REF[1][(z or 1) - 1], y)
                put("fr-limit", lim, "Date limite de la déclaration en ligne", est,
                    f"Zone {z}." if z else "Zone 1, la plus précoce : indique ton département pour avoir ta date.")
                if stock:
                    put("fr-3916t", lim, "Déclarer les comptes-titres ouverts à l'étranger (formulaire 3916-bis)", est, f"{', '.join(stock)}, même sans opération.")
                if self.decl and self.decl.sold(y - 1):
                    put("fr-2074", lim, "Déclarer les ventes de titres de l'année (formulaire 2074)", est, "Une ligne par vente : voir l'onglet Déclaration.")
                if coins:
                    put("fr-3916", lim, "Déclarer les comptes crypto ouverts à l'étranger (formulaire 3916-bis)", est, f"{', '.join(coins)}, même vides.")
                if any(a["type"] == "crypto" for a in self.acc.list()):
                    put("fr-2086", lim, "Déclarer les ventes de cryptos de l'année (formulaire 2086)", est, "Seulement si tu as vendu contre des euros.")
            for r in c["calendar"]:
                if r.get("year") and r["year"] > y:
                    continue
                d = dt.date(y, *map(int, r["md"].split("-")))
                put(r["id"], _roll(d) if r.get("roll") else d, r["text"], bool(r.get("est")) or bool(r.get("year") and r["year"] != y), r.get("note", ""), only=r.get("for") or ())
        for u in c["upcoming"]:
            put("loi", dt.date.fromisoformat(u["date"]), u["text"])
        for a in self._ages(today) if code == "FR" else ():
            put(f"{a['kind']}-{a['id']}", a["date"], f"{a['name']} : {a['years']} ans",
                note="Un retrait ne ferme plus le plan, et les gains ne paient que les prélèvements sociaux." if a["kind"] == "pea" else "Abattement annuel sur les gains retirés.", far=True)
        for x in s["custom"]:
            put(x["id"], dt.date.fromisoformat(x["date"]), x["text"], custom=True)
        rows.sort(key=lambda r: (r["date"], r["key"]))
        rows = [r for r in rows if r["days"] >= 0 or not (r["done"] or r["key"].endswith((":loi", ":fr-open")))]
        return {"country": {"code": code, "name": c["name"]}, "items": rows, "dep": s["dep"], "taxes": c["taxes"], "source": c["tax_source"],
                "rules_version": c["rules_version"], "next": next((r for r in rows if r["mine"] and not r["done"] and r["days"] >= 0), None)}

    @atomic
    def save(self, body: dict) -> dict:
        s = self._st()
        if "dep" in body:
            d = str(body["dep"] or "").strip().upper()
            if d and zone_fr(d) is None:
                raise ValueError("Département inconnu (exemples : 13, 2A, 974).")
            s["dep"] = d
        if "key" in body:
            k = str(body["key"])[:60]
            if body.get("done"):
                s["done"][k] = True
            else:
                s["done"].pop(k, None)
        if "losses" in body:
            v = _amount(body["losses"] or 0)
            if v < 0:
                raise ValueError("Indique un montant positif.")
            s["losses"] = round(v, 2)
        if "cost" in body:                                        # prix de revient d'une vente dont l'achat manque
            k, v = str((body["cost"] or {}).get("id") or "")[:60], (body["cost"] or {}).get("amount")
            if not re.fullmatch(r"\d{4}-\d\d-\d\d:.+", k):
                raise ValueError("Vente inconnue.")
            if v in (None, ""):
                s["costs"].pop(k, None)
            elif _amount(v) < 0:
                raise ValueError("Indique un montant positif.")
            else:
                s["costs"][k] = round(_amount(v), 2)
        if "add" in body:
            a = body["add"] or {}
            try:
                d = dt.date.fromisoformat(str(a.get("date")))
            except ValueError:
                raise ValueError("Date invalide.")
            t = re.sub(r"[<>\x00-\x1f]", "", str(a.get("text") or "")).strip()[:120]
            if not t:
                raise ValueError("Indique ce qu'il faut faire.")
            if len(s["custom"]) >= 100:
                raise ValueError("100 échéances au plus.")
            s["custom"].append({"id": "x" + secrets.token_hex(4), "date": d.isoformat(), "text": t})
        if "remove" in body:
            s["custom"] = [x for x in s["custom"] if x["id"] != body["remove"]]
        self.db.kv_set(KEY, s)
        return self.calendar()

    # --- enveloppes ------------------------------------------------------------------------------
    def compare(self, start=5000, monthly=200, years=10, rate=None) -> dict:
        start, monthly, years = _amount(start), _amount(monthly), int(years)
        if start < 0 or monthly < 0 or not 1 <= years <= 50 or start + monthly <= 0:
            raise ValueError("Indique un montant positif et une durée de 1 à 50 ans.")
        code = self.ws.profile()["country"]
        c = pays.country(code)
        src = "taux choisi"
        if rate in (None, ""):
            a = pays.auto_rates(code, self.src, {"bourse": 6.0})["bourse"]
            rate = round(a["rate"] + c["drag"].get("bourse", 0.0), 2)      # l'impôt annuel est compté à part, enveloppe par enveloppe
            src = a["source"].split(", moins")[0]
        rate = _amount(rate)
        if not -20 <= rate <= 30:
            raise ValueError("Rendement entre -20 % et 30 %.")
        ages = {}
        for a in self._ages(dt.date.today()) if code == "FR" else ():
            ages[a["kind"]] = max(a["age"], ages.get(a["kind"], 0))
        rows = []
        for e in c["compare"]:
            r = {k: e.get(k) for k in ("id", "name", "note", "info")}
            if not e.get("info"):
                r.update(after_tax(e, start, monthly, years, rate, ages.get(e["id"], 0)))
            rows.append(r)
        ratio = lambda r: r["net"] / r["paid"] if r["paid"] else 0  # noqa: E731  à versement égal, sinon un plafond fausserait la comparaison
        sims = sorted((r for r in rows if "net" in r), key=ratio, reverse=True)
        best = sims[0] if len(sims) > 1 and ratio(sims[0]) - ratio(sims[-1]) > 1e-4 else None
        saved = round((ratio(best) - ratio(sims[-1])) * best["paid"], 2) if best else None
        return {"rows": rows, "best": best["id"] if best else None, "worst": sims[-1]["name"] if best else None, "saved": saved,
                "rate": rate, "rate_source": src, "start": start, "monthly": monthly, "years": years, "aged": bool(ages), "movable": self.decl.movable() if self.decl else []}

    # --- déclaration -------------------------------------------------------------------------------
    def report(self, year: Optional[int] = None) -> dict:
        return self.decl.report(self._st(), year)

    def line_add(self, body: dict) -> dict:
        self.decl.add(body)
        return self.report(int(str(body.get("date"))[:4]))

    def line_delete(self, rid: str, year: Optional[int] = None) -> dict:
        self.decl.delete(rid)
        return self.report(year)
