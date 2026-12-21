"""Porte 4 : confirmation par le marché (momentum 12-1, état de panique, liens client-fournisseur)."""
from __future__ import annotations

import math
from typing import Optional

from .models import Prices
from .params import Params

TRADING_DAYS_YEAR = 252
TRADING_DAYS_MONTH = 21


def momentum_12_1(closes: list[float]) -> Optional[float]:
    """Rendement sur 12 mois en excluant le dernier mois (convention de la littérature)."""
    if len(closes) < TRADING_DAYS_YEAR + 1:
        return None
    start = closes[-(TRADING_DAYS_YEAR + 1)]
    end = closes[-(TRADING_DAYS_MONTH + 1)]
    if start <= 0:
        return None
    return end / start - 1


def period_return(closes: list[float], days: int) -> Optional[float]:
    if len(closes) < days + 1 or closes[-(days + 1)] <= 0:
        return None
    return closes[-1] / closes[-(days + 1)] - 1


def annualized_vol(closes: list[float], days: int = TRADING_DAYS_MONTH) -> Optional[float]:
    if len(closes) < days + 1:
        return None
    window = closes[-(days + 1):]
    rets = [window[i] / window[i - 1] - 1 for i in range(1, len(window)) if window[i - 1] > 0]
    if len(rets) < 2:
        return None
    mean = sum(rets) / len(rets)
    var = sum((r - mean) ** 2 for r in rets) / (len(rets) - 1)
    return math.sqrt(var) * math.sqrt(TRADING_DAYS_YEAR)


def market_panic(bench: Prices, params: Params) -> dict:
    """Phase de panique : marché en baisse sur 12 mois et forte volatilité récente.

    Les chutes du momentum se produisent surtout dans ces phases (Daniel et Moskowitz).
    """
    year_ret = period_return(bench.close, TRADING_DAYS_YEAR)
    vol = annualized_vol(bench.close)
    if year_ret is None or vol is None:
        return {"panic": False, "known": False, "year_return": None, "volatility": None}
    return {"panic": year_ret < 0 and vol > params.panic_vol_threshold, "known": True,
            "year_return": round(year_ret, 4), "volatility": round(vol, 4)}


def client_signal(own: Prices, clients: dict[str, Prices], weights: dict[str, Optional[float]],
                  params: Params) -> Optional[dict]:
    """Compare le dernier mois du fournisseur à celui de ses clients (Cohen et Frazzini)."""
    own_ret = period_return(own.close, TRADING_DAYS_MONTH)
    if own_ret is None or not clients:
        return None
    items = []
    for ticker, series in clients.items():
        r = period_return(series.close, TRADING_DAYS_MONTH)
        if r is not None:
            items.append((ticker, r, weights.get(ticker)))
    if not items:
        return None
    known = [(t, r, w) for t, r, w in items if w]
    if known and len(known) == len(items):
        total = sum(w for _, _, w in known)
        client_ret = sum(r * w for _, r, w in known) / total
    else:
        client_ret = sum(r for _, r, _ in items) / len(items)
    gap = client_ret - own_ret
    if client_ret >= params.client_move_threshold and gap >= params.client_gap_threshold:
        state, text = "retard", (f"Les clients ont gagné {client_ret * 100:.1f} % en un mois, le fournisseur "
                                 f"{own_ret * 100:.1f} % : son cours pourrait réagir avec retard.")
    elif client_ret <= -params.client_move_threshold and -gap >= params.client_gap_threshold:
        state, text = "rattrapage", (f"Les clients ont perdu {abs(client_ret) * 100:.1f} % en un mois, le fournisseur "
                                     f"{own_ret * 100:.1f} % : son cours pourrait baisser à son tour.")
    else:
        state, text = "aucun", "Pas d'écart notable entre le dernier mois du fournisseur et celui de ses clients."
    return {"state": state, "text": text, "client_return": round(client_ret, 4),
            "own_return": round(own_ret, 4),
            "clients": [{"ticker": t, "return": round(r, 4)} for t, r, _ in items]}


def assess_confirmation(own: Prices, bench: Prices, clients: dict[str, Prices],
                        weights: dict[str, Optional[float]], params: Params) -> dict:
    mom = momentum_12_1(own.close)
    bench_mom = momentum_12_1(bench.close)
    panic = market_panic(bench, params)
    client = client_signal(own, clients, weights, params)
    reasons: list[str] = []

    if mom is None:
        return {"status": "non évaluable", "momentum": None, "benchmark_momentum": _r(bench_mom),
                "relative": None, "panic": panic, "client": client,
                "reasons": ["Moins d'un an d'historique de cours : le momentum n'est pas calculable."]}

    rel = None if bench_mom is None else mom - bench_mom
    if mom > 0 and (rel is None or rel >= 0):
        status = "favorable"
        reasons.append(f"Le cours progresse sur 12 mois hors dernier mois ({mom * 100:.1f} %)"
                       + (f", mieux que l'ETF monde ({bench_mom * 100:.1f} %)." if bench_mom is not None else "."))
    elif mom < 0 and (rel is None or rel < 0):
        status = "défavorable"
        reasons.append(f"Le cours recule sur 12 mois hors dernier mois ({mom * 100:.1f} %), "
                       "moins bien que l'ETF monde.")
    else:
        status = "neutre"
        reasons.append(f"Momentum mitigé : {mom * 100:.1f} % sur 12 mois hors dernier mois"
                       + (f" contre {bench_mom * 100:.1f} % pour l'ETF monde." if bench_mom is not None else "."))

    if panic["panic"]:
        reasons.append("Le marché est en phase de panique (baisse sur 12 mois et forte volatilité) : "
                       "le momentum est moins fiable, la confirmation est plafonnée à « neutre ».")
        if status == "favorable":
            status = "neutre"
    if client and client["state"] != "aucun":
        reasons.append(client["text"])
    return {"status": status, "momentum": _r(mom), "benchmark_momentum": _r(bench_mom),
            "relative": _r(rel), "panic": panic, "client": client, "reasons": reasons}


def _r(v: Optional[float]) -> Optional[float]:
    return None if v is None else round(v, 4)
