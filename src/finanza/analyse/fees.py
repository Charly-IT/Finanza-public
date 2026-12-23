"""Frais estimés d'un aller-retour : courtage, taxes sur les transactions, écart acheteur/vendeur."""
from __future__ import annotations

BROKERAGE = 0.001        # 0,1 % par ordre : ordre de grandeur d'un courtier en ligne
SPREAD = 0.001           # écart acheteur/vendeur, par sens
# Taxes sur les transactions selon la place de cotation : (sens, taux). À revérifier chaque année.
TRANSACTION_TAXES: dict[str, tuple[str, float]] = {
    ".PA": ("buy", 0.004),   # taxe sur les transactions financières française
    ".MI": ("buy", 0.002),   # Italie
    ".MC": ("buy", 0.002),   # Espagne
    ".KS": ("sell", 0.002),  # Corée du Sud
}


def transaction_tax(ticker: str, value: float, side: str) -> float:
    """Taxe sur les transactions selon la place de cotation (suffixe du symbole)."""
    for suffix, (tax_side, rate) in TRANSACTION_TAXES.items():
        if ticker.upper().endswith(suffix) and tax_side == side:
            return value * rate
    return 0.0


def trade_costs(ticker: str, value: float) -> tuple[float, float]:
    """(frais de l'achat, coût d'un achat suivi d'une vente au même cours en % du montant)."""
    if value <= 0:
        return 0.0, 0.0
    tax = transaction_tax(ticker, value, "buy")
    total = 2 * value * (BROKERAGE + SPREAD) + tax + transaction_tax(ticker, value, "sell")
    return value * BROKERAGE + tax, round(total / value * 100, 3)
