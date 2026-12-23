"""Qualité d'une entreprise : rentabilité, cash et solidité financière du dernier exercice."""
from __future__ import annotations

from typing import Optional

from .models import Fundamentals, YearData, safe_div

NOT_APPLICABLE_SECTORS = {"Financial Services", "Financial"}      # banques, assurances : ces ratios n'ont pas de sens
MIN_COMPUTABLE = 4          # nombre minimal de critères calculables
MIN_WEIGHT_SHARE = 0.60     # part minimale du poids total calculable
# Critère : (poids, bon, acceptable) ; quand « bon » est sous « acceptable », moins vaut mieux.
RULES = {
    "gross_profitability": (20, 0.30, 0.15),     # marge brute / total des actifs (Novy-Marx)
    "roce": (20, 0.20, 0.10),                    # résultat d'exploitation / (actifs - dettes à court terme)
    "fcf_conversion": (20, 0.80, 0.50),          # part du bénéfice qui devient du cash
    "interest_coverage": (10, 15.0, 5.0),        # résultat d'exploitation / charges d'intérêts
    "debt_to_ebitda": (15, 2.0, 4.0),            # années de résultat nécessaires pour rembourser la dette
    "asset_growth": (15, 0.15, 0.30),            # les sociétés qui investissent prudemment ont mieux fait
}


def _ebitda(y: YearData) -> Optional[float]:
    base = y.ebit if y.ebit is not None else y.operating_income
    if base is None:
        return None
    return base + (y.da or 0.0)


def metric(key: str, y: YearData, previous: Optional[YearData]) -> Optional[float]:
    """Calcule un critère (None si les données manquent)."""
    base_ebit = y.operating_income if y.operating_income is not None else y.ebit
    if key == "gross_profitability":
        return safe_div(y.gross_profit, y.total_assets)
    if key == "roce":
        if y.total_assets is None or y.current_liabilities is None:
            return None
        return safe_div(base_ebit, y.total_assets - y.current_liabilities)
    if key == "fcf_conversion":
        if y.fcf is None or y.net_income is None:
            return None
        if y.net_income <= 0:
            return 0.0 if y.fcf <= 0 else None
        return y.fcf / y.net_income
    if key == "interest_coverage":
        if base_ebit is None or y.interest_expense is None or abs(y.interest_expense) < 1e-9:
            return None
        return base_ebit / abs(y.interest_expense)
    if key == "debt_to_ebitda":
        ebitda = _ebitda(y)
        if y.total_debt is None or ebitda is None:
            return None
        return y.total_debt / ebitda if ebitda > 0 else float("inf")
    if key == "asset_growth":
        if previous is None or y.total_assets is None or previous.total_assets in (None, 0):
            return None
        return y.total_assets / previous.total_assets - 1
    return None


def grade(f: Fundamentals) -> str:
    """« solide », « correct », « fragile », ou « non évaluable » quand les données manquent."""
    if f.sector in NOT_APPLICABLE_SECTORS or not f.years:
        return "non évaluable"
    n = weight = points = 0.0
    for key, (w, good, fair) in RULES.items():
        v = metric(key, f.years[0], f.years[1] if len(f.years) > 1 else None)
        if v is None:
            continue
        more = good > fair                                  # plus la valeur est haute, mieux c'est
        n, weight = n + 1, weight + w
        points += w * (1.0 if (v >= good if more else v <= good) else 0.5 if (v >= fair if more else v <= fair) else 0.0)
    if n < MIN_COMPUTABLE or weight < MIN_WEIGHT_SHARE * sum(r[0] for r in RULES.values()):
        return "non évaluable"
    score = round(points / weight * 100)
    return "solide" if score >= 75 else "correct" if score >= 50 else "fragile"
