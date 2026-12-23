"""Régime de marché : un thermomètre simple du contexte, calculé sur l'indice mondial. Ce n'est pas une prévision : un marché
sous sa moyenne à 200 jours, en fort repli ou très agité a historiquement rendu les achats plus risqués."""
from __future__ import annotations

import math
from statistics import median
from typing import Optional


def sma(values: list[float], n: int) -> Optional[float]:
    if n <= 0 or len(values) < n:
        return None
    return sum(values[-n:]) / n


def _returns(values: list[float]) -> list[float]:
    return [math.log(b / a) for a, b in zip(values, values[1:]) if a > 0 and b > 0]


def _vol(rets: list[float]) -> Optional[float]:
    if len(rets) < 5:
        return None
    m = sum(rets) / len(rets)
    var = sum((r - m) ** 2 for r in rets) / (len(rets) - 1)
    return math.sqrt(var) * math.sqrt(252) * 100


def market_regime(close: list[float]) -> dict:
    """`close` : cours de clôture de l'indice, du plus ancien au plus récent (au moins 200 séances)."""
    if len(close) < 200:
        return {}
    ma50, ma200 = sma(close, 50), sma(close, 200)
    rets = _returns(close)
    vol20 = _vol(rets[-20:])
    vols = [v for v in (_vol(rets[i - 20:i]) for i in range(20, len(rets) + 1, 5)) if v is not None]
    score = sum((close[-1] > ma200, ma50 > ma200, close[-1] > ma50,
                 close[-1] / max(close[-252:]) - 1 > -0.10,                              # repli depuis le plus haut de 12 mois
                 vol20 is None or not vols or vol20 < 1.5 * median(vols)))               # agitation habituelle
    return {"state": "Favorable" if score >= 4 else "Prudent" if score >= 2 else "Défensif", "score": score}
