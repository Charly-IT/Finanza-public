"""Bilan de la semaine : patrimoine et variation, budget plaisir, paye, dépenses planifiées, coussin, résultats des titres suivis.

Une phrase par sujet, seulement s'il y a quelque chose à dire. Le texte part en notification (alerts.py) : chaque phrase se traduit
seule, et rien n'est demandé à un service extérieur pour l'écrire."""
from __future__ import annotations

import datetime as dt
from typing import Optional

from .pays import _fr


def day(d: str, today: dt.date) -> str:
    """« 5 janvier » ; l'année seulement quand elle n'est pas évidente."""
    t = _fr(d)
    return t if (dt.date.fromisoformat(d) - today).days > 300 else t[:-5]


def due(o: dict, today: dt.date, money) -> str:
    """« Pneus, 5 janvier : 200 €, déjà de côté. »"""
    miss = round(o["amount"] - o["saved"], 2)
    return f"{o['name']}, {day(o['date'], today)} : {money(o['amount'])}, " + ("déjà de côté." if miss < 1 else f"il manque {money(miss)}.")


def week_of(now: dt.datetime) -> Optional[str]:
    """La semaine dont le bilan peut partir : dès le dimanche 18 h, et encore le lundi si le PC était éteint."""
    if now.weekday() == 6 and now.hour >= 18:
        return "%d-S%02d" % now.date().isocalendar()[:2]
    if now.weekday() == 0:
        return "%d-S%02d" % (now.date() - dt.timedelta(days=1)).isocalendar()[:2]
    return None


def current_week(today: Optional[dt.date] = None) -> str:
    return "%d-S%02d" % (today or dt.date.today()).isocalendar()[:2]


def text(accounts, plan, money, watched: tuple = (), today: Optional[dt.date] = None) -> str:
    today, out = today or dt.date.today(), []
    w = accounts.wealth()
    if w["with_balance"]:
        ref = (today - dt.timedelta(days=7)).isoformat()
        old = [p["value"] for p in w["series"] if p["date"] <= ref]
        diff = w["total"] - old[-1] if old else None
        out.append(f"Patrimoine : {money(w['total'])}" + (f", {'+' if diff >= 0 else '−'}{money(abs(diff))} en 7 jours." if diff is not None else "."))
    p = plan.compute(today)
    if p["pay"]["known"] and p["capacity"]:
        left = round(p["capacity"] - p["done"], 2)
        if p["pay"]["arrived"]:
            if left >= 1:
                out.append(f"Paye du mois : encore {money(left)} à mettre de côté.")
        elif p["pay"]["days"] <= 10:
            out.append(f"Paye {'demain' if p['pay']['days'] == 1 else 'dans %d jours' % p['pay']['days']} : {money(p['capacity'])} à mettre de côté.")
    f = p["fun"]
    if f:
        out.append(f"{f['name']} : il reste {money(f['left'])} pour {f['days']} jours." if f["left"] >= 0 else f"{f['name']} : budget dépassé de {money(-f['left'])}.")
    soon = (today + dt.timedelta(days=14)).isoformat()
    out += [due(o, today, money) for o in plan.planned.rows(on=today) if o["date"] <= soon][:3]
    if p["cushion_target"] and p["cushion"] < p["cushion_target"] - 1:
        out.append(f"Coussin de sécurité : {money(p['cushion'])} sur {money(p['cushion_target'])}.")
    near = (today + dt.timedelta(days=8)).isoformat()
    out += [f"Résultats de {x['name']} : {day(x['next_results'], today)}." for x in sorted(watched, key=lambda x: x.get("next_results") or "")
            if today.isoformat() <= (x.get("next_results") or "") <= near][:3]
    return " ".join(out)
