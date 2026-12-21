"""Ta performance comparée à un ETF Monde.

Question posée : « si chaque euro que tu as investi avait acheté un ETF MSCI World le même jour, aurais-tu plus ou
moins aujourd'hui ? ». Même argent, mêmes dates : seule la façon d'investir change. Le taux de rendement annuel
(TRI, ou XIRR) tient compte des dates des versements.
"""
from __future__ import annotations

import bisect
import datetime as dt
from typing import Optional


def _d(x) -> dt.date:
    return x if isinstance(x, dt.date) else dt.date.fromisoformat(str(x)[:10])


def xirr(flows: list[tuple], end: dt.date, end_value: float) -> Optional[float]:
    """Taux annuel r tel que la valeur finale égale les versements capitalisés à r. flows : (date, montant versé)."""
    fl = [(_d(d), float(a)) for d, a in flows if a]
    if not fl or end_value is None:
        return None
    t0 = min(d for d, _ in fl)
    if (end - t0).days < 30:
        return None

    def npv(r: float) -> float:
        return end_value - sum(a * (1 + r) ** ((end - d).days / 365.25) for d, a in fl)

    lo, hi = -0.99, 10.0
    f_lo, f_hi = npv(lo), npv(hi)
    if f_lo * f_hi > 0:
        return None
    for _ in range(200):
        mid = (lo + hi) / 2
        f = npv(mid)
        if abs(f) < 1e-6:
            break
        if (f > 0) == (f_lo > 0):
            lo, f_lo = mid, f
        else:
            hi = mid
    return round(mid * 100, 2)


def price_on(dates: list[str], closes: list[float], day: dt.date) -> Optional[float]:
    """Cours du premier jour de cotation à partir de `day` (sinon le dernier connu)."""
    i = bisect.bisect_left(dates, day.isoformat())
    if i < len(dates):
        return closes[i]
    return closes[-1] if closes else None


def compare(flows: list[tuple], value_now: float, bench: dict, today: Optional[dt.date] = None) -> dict:
    """flows : (date, montant) ; montant > 0 = argent investi, < 0 = argent retiré.
    bench : {"dates": [...], "close": [...]} (cours journaliers de l'ETF de comparaison)."""
    today = today or dt.date.today()
    fl = sorted(((_d(d), float(a)) for d, a in flows if a), key=lambda x: x[0])
    ds, cs = bench["dates"], bench["close"]
    units, invested, rows = 0.0, 0.0, []
    for d, a in fl:
        p = price_on(ds, cs, d)
        if not p:
            continue
        units += a / p
        invested += a
    last = cs[-1] if cs else None
    bench_value = units * last if last else None
    # courbe mois par mois : versé cumulé et valeur qu'aurait l'ETF Monde
    if fl:
        m = dt.date(fl[0][0].year, fl[0][0].month, 1)
        while m <= today:
            nxt = dt.date(m.year + (m.month == 12), m.month % 12 + 1, 1)
            end = min(nxt - dt.timedelta(days=1), today)
            u = sum(a / (price_on(ds, cs, d) or 1) for d, a in fl if d <= end)
            inv = sum(a for d, a in fl if d <= end)
            i = bisect.bisect_right(ds, end.isoformat()) - 1
            px = cs[i] if i >= 0 else None
            rows.append({"date": end.isoformat(), "invested": round(inv, 2), "bench": round(u * px, 2) if px else None})
            m = nxt
    diff = None if bench_value is None or value_now is None else round(value_now - bench_value, 2)
    return {
        "invested": round(invested, 2), "value": round(value_now, 2) if value_now is not None else None,
        "bench_value": round(bench_value, 2) if bench_value is not None else None, "diff": diff,
        "gain": round(value_now - invested, 2) if value_now is not None else None,
        "gain_pct": round((value_now / invested - 1) * 100, 1) if invested and value_now is not None else None,
        "bench_gain_pct": round((bench_value / invested - 1) * 100, 1) if invested and bench_value else None,
        "xirr": xirr(fl, today, value_now) if value_now is not None else None,
        "bench_xirr": xirr(fl, today, bench_value) if bench_value else None,
        "first": fl[0][0].isoformat() if fl else None, "series": rows, "flows": len(fl),
    }
