"""Régime de marché : un thermomètre simple du contexte, calculé sur l'indice de référence.

Ce n'est pas une prévision. Un marché sous sa moyenne mobile à 200 jours, en fort repli ou très agité a historiquement
rendu les achats plus risqués (les titres chutent plus souvent ensemble). Le régime ne bloque rien tout seul : il
s'affiche pour que tu ajustes ta prudence (nouveaux achats plus petits ou différés, stops resserrés)."""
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
    """`close` : cours de clôture de l'indice, du plus ancien au plus récent (≥ 200 séances pour un verdict)."""
    if len(close) < 200:
        return {"available": False, "state": "Indisponible", "cls": "g-unk",
                "message": "Historique de l'indice insuffisant (moins de 200 séances) : régime non évalué."}
    last = close[-1]
    ma50, ma200 = sma(close, 50), sma(close, 200)
    year = close[-252:]
    high = max(year)
    drawdown = (last / high - 1) * 100
    rets = _returns(close)
    vol20 = _vol(rets[-20:])
    vols = [v for v in (_vol(rets[i - 20:i]) for i in range(20, len(rets) + 1, 5)) if v is not None]
    vol_med = median(vols) if vols else None
    calm = vol20 is None or vol_med is None or vol20 < 1.5 * vol_med
    checks = [
        ("L'indice est au-dessus de sa moyenne à 200 jours", last > ma200),
        ("La moyenne à 50 jours est au-dessus de celle à 200 jours", ma50 > ma200),
        ("L'indice est au-dessus de sa moyenne à 50 jours", last > ma50),
        ("Le repli depuis le plus haut de 12 mois reste inférieur à 10 %", drawdown > -10),
        ("L'agitation (volatilité 20 jours) n'est pas anormalement élevée", calm),
    ]
    score = sum(1 for _, ok in checks if ok)
    if score >= 4:
        state, cls = "Favorable", "g-good"
        advice = "Contexte porteur : tes règles habituelles s'appliquent."
    elif score >= 2:
        state, cls = "Prudent", "g-mid"
        advice = ("Contexte mitigé : privilégie des achats un peu plus petits, évite de courir après un titre qui "
                  "a déjà beaucoup monté et surveille tes stops.")
    else:
        state, cls = "Défensif", "g-bad"
        advice = ("Contexte dégradé : les actions tombent plus souvent ensemble. Évite d'ouvrir de nouvelles lignes "
                  "ou réduis fortement leur taille, et ne renforce pas une ligne qui baisse.")
    return {
        "available": True, "state": state, "cls": cls, "score": score, "score_max": len(checks), "advice": advice,
        "last": round(last, 2), "ma50": round(ma50, 2), "ma200": round(ma200, 2),
        "dist_ma200_pct": round((last / ma200 - 1) * 100, 1), "drawdown_pct": round(drawdown, 1),
        "vol20_pct": None if vol20 is None else round(vol20, 1),
        "vol_median_pct": None if vol_med is None else round(vol_med, 1),
        "checks": [{"label": label, "ok": bool(ok)} for label, ok in checks],
    }
