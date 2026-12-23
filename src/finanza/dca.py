"""Achats réguliers (DCA) : un montant fixe, à date fixe, sur une action, un ETF ou une crypto.

Finanza ne passe aucun ordre : l'ordre automatique se règle chez le courtier ou la plateforme. Ici, chaque échéance passée se
note toute seule au cours du jour, ce qui donne le prix moyen et la plus-value du plan ; un achat manqué se retire d'un clic.
Le simulateur rejoue le même plan sur le passé et le compare à un achat en une fois."""
from __future__ import annotations

import bisect
import datetime as dt
import secrets

from .accounts import _amount, _name
from .analyse.perf import xirr
from .analyse.service import clean
from .db import atomic
from .sources import SourceError

KEY = "dca"
EVERY = {"semaine": "chaque semaine", "mois": "chaque mois"}


def _add_month(d: dt.date, day: int) -> dt.date:
    y, m = d.year + d.month // 12, d.month % 12 + 1
    last = (dt.date(y + m // 12, m % 12 + 1, 1) - dt.timedelta(days=1)).day
    return dt.date(y, m, min(day, last))


def due_dates(start: dt.date, every: str, end: dt.date) -> list[dt.date]:
    out, d = [], start
    while d <= end and len(out) < 2000:
        out.append(d)
        d = d + dt.timedelta(days=7) if every == "semaine" else _add_month(d, start.day)
    return out


def next_date(start: dt.date, every: str, today: dt.date) -> dt.date:
    d = start
    while d <= today:
        d = d + dt.timedelta(days=7) if every == "semaine" else _add_month(d, start.day)
    return d


class Dca:
    def __init__(self, db, accounts, analyse):
        self.db, self.acc, self.ana = db, accounts, analyse

    def _all(self) -> list[dict]:
        return self.db.kv_get(KEY, None) or []

    def _series(self, ticker: str, days: int) -> tuple[list[str], list[float], str]:
        rng = "1y" if days < 350 else "5y" if days < 1800 else "10y" if days < 3600 else "max"
        p = self.ana.y.prices(ticker, rng)
        if not p.close:
            raise SourceError(f"Aucun cours trouvé pour {ticker}.")
        return p.dates, p.close, self.ana.src.quote(ticker)["currency"]

    # --- plans ---------------------------------------------------------------------------------------
    def add(self, body: dict) -> list[dict]:
        t = clean(body.get("ticker"))
        amount = _amount(body.get("amount"))
        if amount <= 0:
            raise ValueError("Le montant doit être positif.")
        every = body.get("every")
        if every not in EVERY:
            raise ValueError("Choisis une fréquence.")
        try:
            start = dt.date.fromisoformat(str(body.get("start") or dt.date.today()))
        except ValueError:
            raise ValueError("Date invalide.")
        if start < dt.date.today() - dt.timedelta(days=365 * 15):
            raise ValueError("Date trop ancienne.")
        q = self.ana.src.quote(t)                       # vérifie que le titre existe
        aid = body.get("account") or None
        if aid and aid not in {a["id"] for a in self.acc._list()}:
            raise ValueError("Compte introuvable.")
        self._append({"id": "d" + secrets.token_hex(4), "ticker": t, "name": _name(body.get("name")) or _name(q["name"]), "amount": amount, "every": every,
                      "start": start.isoformat(), "account": aid, "currency": q["currency"], "on": True, "buys": [], "skipped": []})
        self.record()
        return self.list()

    @atomic
    def _append(self, plan: dict) -> None:
        plans = self._all()
        if len(plans) >= 30:
            raise ValueError("30 plans au plus.")
        self.db.kv_set(KEY, [*plans, plan])

    def update(self, pid: str, body: dict) -> list[dict]:
        self._change(pid, body)
        return self.list()

    @atomic
    def _change(self, pid: str, body: dict) -> None:
        plans = self._all()
        p = next((x for x in plans if x["id"] == pid), None)
        if p is None:
            raise KeyError(pid)
        if "amount" in body:
            a = _amount(body["amount"])
            if a <= 0:
                raise ValueError("Le montant doit être positif.")
            p["amount"] = a
        if "on" in body:
            p["on"] = bool(body["on"])
            if not p["on"]:
                p["stopped"] = dt.date.today().isoformat()
            elif p.pop("stopped", None):                # reprise : les échéances de la pause ne comptent pas
                have = {b["d"] for b in p["buys"]}
                p["skipped"] = sorted(set(p["skipped"]) | {d.isoformat() for d in due_dates(dt.date.fromisoformat(p["start"]), p["every"], dt.date.today()) if d.isoformat() not in have})
        if "skip" in body:                              # achat non fait : retiré, et jamais renoté
            p["skipped"] = sorted({*p["skipped"], str(body["skip"])[:10]})
            p["buys"] = [b for b in p["buys"] if b["d"] != body["skip"]]
        self.db.kv_set(KEY, plans)

    def delete(self, pid: str) -> list[dict]:
        with self.db.lock:
            plans = [x for x in self._all() if x["id"] != pid]
            if len(plans) == len(self._all()):
                raise KeyError(pid)
            self.db.kv_set(KEY, plans)
        return self.list()

    def record(self) -> int:
        """Tâche de fond : note les échéances passées au cours du jour. Rien n'est noté tant que la séance n'a pas eu lieu."""
        plans, n, today = self._all(), 0, dt.date.today()
        news: dict = {}
        for p in plans:
            if not p["on"]:
                continue
            start = dt.date.fromisoformat(p["start"])
            have = {b["d"] for b in p["buys"]} | set(p["skipped"])
            todo = [d for d in due_dates(start, p["every"], today) if d.isoformat() not in have]
            if not todo:
                continue
            try:
                ds, cs, _ = self._series(p["ticker"], (today - todo[0]).days + 10)
            except (SourceError, ValueError):
                continue
            for d in todo:
                i = bisect.bisect_left(ds, d.isoformat())        # jour de bourse fermé : la séance suivante
                if i < len(ds) and cs[i]:
                    news.setdefault(p["id"], []).append({"d": d.isoformat(), "px": round(cs[i], 6), "amount": p["amount"], "q": round(p["amount"] / cs[i], 8)})
        if news:
            with self.db.lock:
                plans = self._all()                      # relu : un plan a pu changer pendant la lecture des cours
                for p in plans:
                    have = {b["d"] for b in p["buys"]} | set(p["skipped"])
                    fresh = [b for b in news.get(p["id"], []) if b["d"] not in have]
                    p["buys"] = sorted(p["buys"] + fresh, key=lambda b: b["d"])
                    n += len(fresh)
                self.db.kv_set(KEY, plans)
        return n

    def list(self) -> list[dict]:
        out, names = [], {a["id"]: a["name"] for a in self.acc.list(archived=True)}
        for p in self._all():
            invested, qty = sum(b["amount"] for b in p["buys"]), sum(b["q"] for b in p["buys"])
            r = {**p, "buys": list(reversed(p["buys"][-60:])), "count": len(p["buys"]), "invested": round(invested, 2), "qty": round(qty, 8),
                 "account_name": names.get(p.get("account")), "every_label": EVERY[p["every"]], "avg": round(invested / qty, 4) if qty else None,
                 "next": next_date(dt.date.fromisoformat(p["start"]), p["every"], dt.date.today()).isoformat() if p["on"] else None,
                 "price": None, "value": None, "gain": None, "gain_pct": None}
            try:
                r["price"] = self.ana.src.quote(p["ticker"])["price"]
                r["value"] = round(qty * r["price"], 2)
                r["gain"] = round(r["value"] - invested, 2)
                r["gain_pct"] = round(r["gain"] / invested * 100, 1) if invested else None
            except (SourceError, ValueError):
                pass
            out.append(r)
        return out

    # --- simulateur ------------------------------------------------------------------------------------
    def simulate(self, ticker: str, amount, every: str = "mois", years: int = 5) -> dict:
        t, amount = clean(ticker), _amount(amount)
        if amount <= 0 or every not in EVERY or not 1 <= int(years) <= 20:
            raise ValueError("Indique un montant positif et une durée de 1 à 20 ans.")
        today = dt.date.today()
        ds, cs, cur = self._series(t, int(years) * 366)
        start = max(today - dt.timedelta(days=round(int(years) * 365.25)), dt.date.fromisoformat(ds[0]))
        qty, paid, flows, series = 0.0, 0.0, [], []
        for d in due_dates(start, every, today):
            i = bisect.bisect_left(ds, d.isoformat())
            if i >= len(ds):
                break
            qty, paid = qty + amount / cs[i], paid + amount
            flows.append((ds[i], amount))
            series.append({"date": ds[i], "paid": round(paid, 2), "value": round(qty * cs[i], 2)})
        if len(series) < 3:
            raise SourceError("Historique trop court pour ce titre.")
        last, first = cs[-1], cs[bisect.bisect_left(ds, start.isoformat())]
        value = qty * last
        series.append({"date": ds[-1], "paid": round(paid, 2), "value": round(value, 2)})
        worst = min((p["value"] / p["paid"] - 1 for p in series), default=0)
        r = xirr(flows, today, value)
        return {"ticker": t, "currency": cur, "years": round((today - start).days / 365.25, 1), "paid": round(paid, 2), "value": round(value, 2),
                "gain_pct": round((value / paid - 1) * 100, 1), "year_pct": round(r, 1) if r is not None else None, "lump": round(paid / first * last, 2),
                "avg": round(paid / qty, 4), "price": round(last, 4), "worst_pct": round(worst * 100, 1), "series": series[::max(1, len(series) // 200)], "count": len(flows)}

    def due(self, days: int = 1) -> list[dict]:
        """Échéances des prochains jours, pour les rappels."""
        today = dt.date.today()
        out = []
        for p in self._all():
            if p["on"]:
                n = next_date(dt.date.fromisoformat(p["start"]), p["every"], today - dt.timedelta(days=1))
                if (n - today).days <= days:
                    out.append({**p, "date": n.isoformat()})
        return out
