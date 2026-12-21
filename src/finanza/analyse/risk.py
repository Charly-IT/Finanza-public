"""Porte 5 : risque, taille de position et frais."""
from __future__ import annotations

import math
from typing import Optional

from .fees import round_trip_cost
from .models import Prices
from .params import Params


def atr(prices: Prices, period: int = 14) -> Optional[float]:
    """Average True Range (lissage de Wilder)."""
    n = len(prices)
    if n < period + 1:
        return None
    trs = []
    for i in range(1, n):
        h, l, pc = prices.high[i], prices.low[i], prices.close[i - 1]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    value = sum(trs[:period]) / period
    for tr in trs[period:]:
        value = (value * (period - 1) + tr) / period
    return value


def position_plan(ticker: str, price: Optional[float], atr_value: Optional[float], params: Params,
                  quote_to_eur: float = 1.0, entry: Optional[float] = None) -> dict:
    """Taille de position par risque fixe : on fixe ce que l'on accepte de perdre, pas ce que l'on investit."""
    if params.capital_reference <= 0:
        return {"status": "non évaluable",
                "reasons": ["Renseigne ton capital de référence dans Réglages pour calculer la taille de position."]}
    entry_price = entry if entry else price
    if entry_price is None or entry_price <= 0 or atr_value is None or atr_value <= 0 or quote_to_eur <= 0:
        return {"status": "non évaluable", "reasons": ["Cours ou volatilité (ATR) indisponible : taille non calculable."]}

    capital_local = params.capital_reference / quote_to_eur       # capital exprimé en devise de cotation
    risk_amount_local = capital_local * params.risk_per_position_pct / 100
    stop_distance = params.atr_multiple * atr_value
    stop = entry_price - stop_distance
    if stop <= 0:
        return {"status": "non évaluable", "reasons": ["La sortie calculée serait négative : volatilité trop forte pour ce cours."]}

    fractional = bool(params.fractional_shares)
    cut = (lambda x: math.floor(x * 100) / 100) if fractional else math.floor   # fractions au centième de titre
    shares_by_risk = cut(risk_amount_local / stop_distance)
    shares_by_cap = cut(capital_local * params.max_position_pct / 100 / entry_price)
    shares = min(shares_by_risk, shares_by_cap)
    limited_by = "risque" if shares_by_risk <= shares_by_cap else "poids maximum"

    base = {
        "entry": round(entry_price, 2), "stop": round(stop, 2), "atr": round(atr_value, 2),
        "stop_distance": round(stop_distance, 2),
        "stop_distance_pct": round(stop_distance / entry_price * 100, 2),
        "risk_budget_eur": round(params.capital_reference * params.risk_per_position_pct / 100, 2),
        "min_capital_for_one_share_eur": round(stop_distance * quote_to_eur / (params.risk_per_position_pct / 100), 0),
    }
    if shares < (0.01 if fractional else 1):
        base.update({
            "status": "taille trop petite", "shares": 0,
            "reasons": [f"Avec un risque de {params.risk_per_position_pct:g} % par position, un seul titre dépasse déjà "
                        f"le risque accepté : il faudrait un capital de référence d'environ "
                        f"{base['min_capital_for_one_share_eur']:.0f} € ou une sortie plus proche."],
        })
        return base

    value_local = shares * entry_price
    actual_risk_local = shares * stop_distance
    cost = round_trip_cost(ticker, entry_price, shares, params)
    ratio = cost["total"] / actual_risk_local if actual_risk_local > 0 else None
    heavy = ratio is not None and ratio > params.max_fee_to_risk_ratio
    reasons = [f"Sortie à {params.atr_multiple:g} x ATR sous l'entrée ({base['stop_distance_pct']:.1f} % de baisse) ; "
               f"{shares:g} titre(s){' (fraction)' if shares != int(shares) else ''}, limité par le {limited_by}."]
    if heavy:
        reasons.append(f"Les frais aller-retour ({cost['total']:.2f}) représentent {ratio * 100:.0f} % du risque accepté : "
                       "trop lourd pour ce montant.")
    base.update({
        "status": "frais trop lourds" if heavy else "ok",
        "shares": shares, "fractional": shares != int(shares), "limited_by": limited_by,
        "position_value": round(value_local, 2),
        "position_value_eur": round(value_local * quote_to_eur, 2),
        "position_pct_of_capital": round(value_local * quote_to_eur / params.capital_reference * 100, 1),
        "risk_eur": round(actual_risk_local * quote_to_eur, 2),
        "costs": cost,
        "fee_to_risk_ratio": None if ratio is None else round(ratio, 3),
        "breakeven_move_pct": cost["pct_of_position"],
        "reasons": reasons,
    })
    return base
