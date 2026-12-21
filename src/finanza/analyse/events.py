"""Événements datés : publication des résultats. Une publication proche est un risque de saut de cours
(dans les deux sens) que ni le stop ni l'analyse ne couvrent : le cours peut s'ouvrir bien au-delà du stop."""
from __future__ import annotations

import datetime as dt
from typing import Optional


def earnings_window(dates: list[str], today: Optional[dt.date] = None) -> dict:
    """`dates` : dates de résultats connues (passées et à venir), AAAA-MM-JJ. Renvoie la prochaine et la dernière."""
    today = today or dt.date.today()
    parsed = []
    for d in dates or []:
        try:
            parsed.append(dt.date.fromisoformat(str(d)[:10]))
        except ValueError:
            continue
    future = sorted(d for d in parsed if d >= today)
    past = sorted((d for d in parsed if d < today), reverse=True)
    nxt = {"date": future[0].isoformat(), "days": (future[0] - today).days} if future else None
    last = {"date": past[0].isoformat(), "days_ago": (today - past[0]).days} if past else None
    return {"next": nxt, "last": last}


def earnings_warning(window: dict, warn_days: int) -> Optional[str]:
    nxt, last = window.get("next"), window.get("last")
    if nxt and nxt["days"] <= warn_days:
        when = "aujourd'hui" if nxt["days"] == 0 else "demain" if nxt["days"] == 1 else f"dans {nxt['days']} jours"
        return (f"Résultats {when} ({nxt['date']}) : le cours peut sauter dans un sens ou l'autre, "
                "au-delà de ton stop. Pour un nouvel achat, attendre la publication ou réduire la taille.")
    if last and last["days_ago"] <= 2:
        return f"Résultats publiés il y a {last['days_ago']} jour(s) ({last['date']}) : laisse le marché digérer avant d'agir."
    return None
