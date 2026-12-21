"""Frais aller-retour : courtage, taxes sur les transactions, écart acheteur/vendeur."""
from __future__ import annotations

from .params import FEE_PROFILES, TRANSACTION_TAXES, Params


EURO_SUFFIXES = (".PA", ".AS", ".DE", ".MI", ".MC", ".BR", ".LS", ".HE", ".VI", ".IR")


def resolve_profile(profile_key: str, ticker: str = "") -> str:
    """Le profil « automatique » choisit la grille selon la place de cotation ; les autres sont fixes."""
    if not FEE_PROFILES.get(profile_key, {}).get("auto"):
        return profile_key
    t = ticker.upper()
    if "." not in t:
        return "ibkr_fixed_us"
    return "ibkr_fixed_europe" if t.endswith(EURO_SUFFIXES) else "estimation_pct"


def trade_fee(profile_key: str, value: float, shares: float, ticker: str = "") -> float:
    """Courtage d'un seul sens, dans la devise de cotation."""
    profile = FEE_PROFILES.get(resolve_profile(profile_key, ticker))
    if profile is None or value <= 0:
        return 0.0
    fee = value * profile["pct"] + shares * profile["per_share"]
    fee = max(fee, profile["min_fee"])
    if profile["max_pct"] is not None:
        fee = min(fee, value * profile["max_pct"]) if fee > profile["min_fee"] else fee
    return fee


def transaction_tax(ticker: str, value: float, side: str) -> float:
    """Taxe sur les transactions selon la place de cotation (suffixe du symbole)."""
    for suffix, (tax_side, rate) in TRANSACTION_TAXES.items():
        if ticker.upper().endswith(suffix) and tax_side == side:
            return value * rate
    return 0.0


def round_trip_cost(ticker: str, price: float, shares: float, params: Params) -> dict:
    """Coût total d'un achat suivi d'une vente au même cours, dans la devise de cotation."""
    value = price * shares
    if value <= 0 or shares <= 0:
        return {"total": 0.0, "pct_of_position": 0.0, "brokerage": 0.0, "taxes": 0.0, "spread": 0.0}
    brokerage = trade_fee(params.fee_profile, value, shares, ticker) * 2
    taxes = transaction_tax(ticker, value, "buy") + transaction_tax(ticker, value, "sell")
    spread = value * (params.spread_pct / 100.0) * 2
    total = brokerage + taxes + spread
    return {
        "total": round(total, 2),
        "pct_of_position": round(total / value * 100, 3),
        "brokerage": round(brokerage, 2),
        "taxes": round(taxes, 2),
        "spread": round(spread, 2),
    }
