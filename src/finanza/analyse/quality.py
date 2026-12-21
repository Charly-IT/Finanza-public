"""Porte 2 : qualité de l'entreprise (rentabilité, cash, solidité financière)."""
from __future__ import annotations

from typing import Optional

from .models import Fundamentals, YearData, safe_div
from .params import QUALITY_RULES, QualityRule

# Secteurs pour lesquels ces ratios n'ont pas de sens (banques, assurances).
NOT_APPLICABLE_SECTORS = {"Financial Services", "Financial"}
MIN_COMPUTABLE = 4          # nombre minimal de critères calculables
MIN_WEIGHT_SHARE = 0.60     # part minimale du poids total calculable


def _ebitda(y: YearData) -> Optional[float]:
    base = y.ebit if y.ebit is not None else y.operating_income
    if base is None:
        return None
    return base + (y.da or 0.0)


def metric_for_year(key: str, y: YearData, previous: Optional[YearData]) -> Optional[float]:
    """Calcule un indicateur pour un exercice donné (None si les données manquent)."""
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
        if base_ebit is None or y.interest_expense is None:
            return None
        if abs(y.interest_expense) < 1e-9:
            return None
        return base_ebit / abs(y.interest_expense)
    if key == "debt_to_ebitda":
        ebitda = _ebitda(y)
        if y.total_debt is None or ebitda is None:
            return None
        if ebitda <= 0:
            return float("inf")
        return y.total_debt / ebitda
    if key == "asset_growth":
        if previous is None or y.total_assets is None or previous.total_assets in (None, 0):
            return None
        return y.total_assets / previous.total_assets - 1
    return None


def _status(rule: QualityRule, value: Optional[float]) -> str:
    if value is None:
        return "na"
    if rule.higher_is_better:
        if value >= rule.ok:
            return "ok"
        if value >= rule.warn:
            return "warn"
        return "bad"
    if value <= rule.ok:
        return "ok"
    if value <= rule.warn:
        return "warn"
    return "bad"


def _threshold_text(rule: QualityRule) -> str:
    def fmt(v: float) -> str:
        return f"{v * 100:.0f} %" if rule.unit == "pct" else f"{v:g}x"

    if rule.higher_is_better:
        return f"bon : au moins {fmt(rule.ok)} ; acceptable : au moins {fmt(rule.warn)}"
    return f"bon : au plus {fmt(rule.ok)} ; acceptable : au plus {fmt(rule.warn)}"


def assess_quality(f: Fundamentals) -> dict:
    """Évalue la qualité sur le dernier exercice et affiche l'historique disponible."""
    if f.sector in NOT_APPLICABLE_SECTORS:
        return {
            "grade": "non évaluable",
            "score": None,
            "criteria": [],
            "reasons": ["Les ratios de qualité utilisés ici ne s'appliquent pas aux banques et assurances."],
            "years_used": 0,
        }

    years = f.years
    if not years:
        return {"grade": "non évaluable", "score": None, "criteria": [],
                "reasons": ["Aucun bilan disponible pour cette société."], "years_used": 0}

    criteria = []
    total_weight = 0.0
    computable_weight = 0.0
    points = 0.0
    computable = 0
    for rule in QUALITY_RULES:
        total_weight += rule.weight
        latest = metric_for_year(rule.key, years[0], years[1] if len(years) > 1 else None)
        history = []
        for i, y in enumerate(years[:4]):
            prev = years[i + 1] if i + 1 < len(years) else None
            history.append({"year": y.year, "value": _clean(metric_for_year(rule.key, y, prev))})
        status = _status(rule, latest)
        if status != "na":
            computable += 1
            computable_weight += rule.weight
            points += rule.weight * {"ok": 1.0, "warn": 0.5, "bad": 0.0}[status]
        criteria.append({
            "key": rule.key,
            "label": rule.label,
            "value": _clean(latest),
            "unit": rule.unit,
            "status": status,
            "threshold": _threshold_text(rule),
            "hint": rule.hint,
            "history": history,
        })

    if computable < MIN_COMPUTABLE or computable_weight < MIN_WEIGHT_SHARE * total_weight:
        return {
            "grade": "non évaluable",
            "score": None,
            "criteria": criteria,
            "reasons": [f"Seulement {computable} critère(s) sur {len(QUALITY_RULES)} calculable(s) : "
                        "les données sont insuffisantes pour noter la qualité."],
            "years_used": len(years),
        }

    score = round(points / computable_weight * 100)
    grade = "solide" if score >= 75 else "correct" if score >= 50 else "fragile"
    reasons = []
    for c in criteria:
        if c["status"] == "bad":
            reasons.append(f"{c['label']} faible ({_fmt(c)}).")
        elif c["status"] == "ok" and c["key"] in ("roce", "gross_profitability", "fcf_conversion"):
            reasons.append(f"{c['label']} solide ({_fmt(c)}).")
    return {"grade": grade, "score": score, "criteria": criteria, "reasons": reasons,
            "years_used": len(years)}


def _clean(value: Optional[float]) -> Optional[float]:
    if value is None:
        return None
    if value in (float("inf"), float("-inf")) or value != value:
        return None
    return round(value, 4)


def _fmt(c: dict) -> str:
    v = c["value"]
    if v is None and c["status"] == "bad":
        return "non calculable, résultat négatif"
    if v is None:
        return "n.d."
    return f"{v * 100:.1f} %" if c["unit"] == "pct" else f"{v:.1f}x"
