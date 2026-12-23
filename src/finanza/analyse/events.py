"""Publication des résultats : une publication proche peut faire sauter le cours, dans les deux sens."""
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
