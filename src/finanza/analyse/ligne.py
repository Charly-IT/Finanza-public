"""Une action détenue : la garder, l'alléger ou la vendre, d'après une règle fixée à l'avance.

Le seuil de sortie part du prix moyen, moins 4 fois l'amplitude habituelle d'une séance (ATR). Il suit ensuite le cours : plus haute
clôture depuis l'achat, moins 12 fois cette amplitude. Le plus élevé des deux compte. Un fonds n'en a pas : il se garde sur la durée.
Finanza conseille, il ne passe aucun ordre."""
from __future__ import annotations

import re
from typing import Optional

from .models import Prices

FIRST, TRAIL = 4.0, 12.0            # en nombre d'amplitudes d'une séance
MAX_PCT = 25.0                      # poids d'une action dans les placements au-delà duquel l'alléger
PEA = re.compile(r"\bpea\b|plan d.?[ée]pargne en actions", re.I)


def atr(p: Prices, upto: Optional[str] = None, n: int = 14) -> Optional[float]:
    """Amplitude habituelle d'une séance (moyenne de Wilder), aujourd'hui ou telle qu'à une date passée."""
    size = sum(1 for d in p.dates if d <= upto) if upto else len(p)
    if size <= n:
        return None
    tr = [max(p.high[i] - p.low[i], abs(p.high[i] - p.close[i - 1]), abs(p.low[i] - p.close[i - 1])) for i in range(1, size)]
    v = sum(tr[:n]) / n
    for x in tr[n:]:
        v = (v * (n - 1) + x) / n
    return v


def floor(p: Prices, pru: Optional[float], since: str, bought: bool, mine: Optional[float] = None) -> Optional[dict]:
    """Le seuil de sortie. `bought` : `since` est la vraie date d'achat ; sinon c'est le jour où Finanza a découvert la ligne, et une
    ligne déjà en perte ce jour-là part de son cours du moment, pas de son prix moyen."""
    now = atr(p)
    if not now or not pru:
        return None
    seen = [c for d, c in zip(p.dates, p.close) if d >= since]
    then = next((c for d, c in zip(reversed(p.dates), reversed(p.close)) if d <= since), None)
    base = pru if bought or then is None else min(pru, then)
    first = mine or base - FIRST * (atr(p, since) or now)
    trail = max(seen) - TRAIL * now if seen else None
    best = max((x for x in (first, trail) if x is not None and x > 0), default=None)
    if best is None:
        return None
    return {"stop": round(best, 4), "kind": "choisi" if mine and best == mine else "suiveur" if best == trail else "achat", "high": round(max(seen), 4) if seen else None}


def advice(price: Optional[float], qty: float, stop: Optional[float], weight: Optional[float], fragile: bool = False, grave: Optional[str] = None) -> dict:
    """Que faire de la ligne : {action: vendre | alleger | garder, why, sell : quantité à vendre}."""
    if stop and price and price <= stop:
        return {"action": "vendre", "why": "seuil", "sell": qty}
    if grave or fragile:
        return {"action": "alleger", "why": "nouvelle" if grave else "qualite", "sell": round(qty / 2, 4)}
    if weight is not None and weight > MAX_PCT:
        return {"action": "alleger", "why": "poids", "sell": round(qty * (1 - MAX_PCT / weight), 4)}
    return {"action": "garder", "why": "", "sell": 0.0}
