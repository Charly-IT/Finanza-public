"""Porte 3 : que suppose le prix ? (DCF inversé confronté aux taux de base)."""
from __future__ import annotations

from typing import Optional

from .models import Fundamentals, YearData, safe_div
from .params import Params

G_MIN, G_MAX, G_STEP = -0.10, 0.60, 0.005

# Taux de base de Mauboussin (The Base Rate Book, 1 000 plus grandes sociétés mondiales,
# 1950-2015, chiffre d'affaires en dollars 2015) : part des sociétés dont le chiffre d'affaires
# a progressé de plus de 20 % par an pendant 10 ans, selon le chiffre d'affaires de départ.
BASE_RATE_NOTE = ("Taux de base (Mauboussin, 1950-2015) : 18,1 % des sociétés partant de moins de "
                  "325 M$ de chiffre d'affaires ont dépassé 20 % par an pendant 10 ans, 3,0 % entre "
                  "1,25 et 2 Md$, et aucune en partant de 50 Md$.")


def base_rate_share_above_20(revenue_usd: Optional[float]) -> Optional[float]:
    """Borne haute connue de la part de sociétés ayant tenu plus de 20 %/an pendant 10 ans."""
    if revenue_usd is None or revenue_usd <= 0:
        return None
    if revenue_usd < 325e6:
        return 0.181
    if revenue_usd < 1.25e9:
        return None          # tranche intermédiaire : pas de chiffre fiable
    if revenue_usd < 50e9:
        return 0.030         # 3,0 % (tranche 1,25-2 Md$), décroissant avec la taille
    return 0.0               # aucune société en partant de 50 Md$


def revenue_cagr(years: list[YearData], span: int = 3) -> Optional[float]:
    """Croissance annuelle composée du chiffre d'affaires sur `span` ans (ou moins si peu de données)."""
    pts = [y.revenue for y in years if y.revenue is not None and y.revenue > 0]
    if len(pts) < 2:
        return None
    n = min(span, len(pts) - 1)
    newest, oldest = pts[0], pts[n]
    return (newest / oldest) ** (1.0 / n) - 1


def _op_margin(y: YearData) -> Optional[float]:
    op = y.operating_income if y.operating_income is not None else y.ebit
    return safe_div(op, y.revenue)


def _effective_tax(years: list[YearData], default: float) -> float:
    rates = []
    for y in years[:3]:
        if y.tax_provision is not None and y.pretax_income and y.pretax_income > 0:
            t = y.tax_provision / y.pretax_income
            if 0.05 <= t <= 0.45:
                rates.append(t)
    return sum(rates) / len(rates) if rates else default


def _sales_to_capital(years: list[YearData], lo: float, hi: float) -> float:
    vals = []
    for y in years[:3]:
        v = safe_div(y.revenue, y.invested_capital)
        if v is not None and v > 0:
            vals.append(v)
    s2c = sum(vals) / len(vals) if vals else 1.5
    return min(max(s2c, lo), hi)


def dcf_equity_value(g: float, rev0: float, margin: float, tax: float, s2c: float,
                     wacc: float, g_term: float, years: int, net_debt: float,
                     terminal_roic: Optional[float] = None) -> float:
    """Valeur des capitaux propres si le chiffre d'affaires croît de `g` par an pendant `years` ans."""
    pv = 0.0
    rev_prev = rev0
    for t in range(1, years + 1):
        rev = rev_prev * (1 + g)
        nopat = rev * margin * (1 - tax)
        reinvest = max((rev - rev_prev) / s2c, 0.0)
        pv += (nopat - reinvest) / (1 + wacc) ** t
        rev_prev = rev
    nopat_next = rev_prev * (1 + g_term) * margin * (1 - tax)
    # Au-delà de l'horizon, la croissance ne crée (presque) plus de valeur : par défaut le rendement
    # du capital retombe au coût du capital, comme dans la méthode de Mauboussin et Rappaport.
    roic_t = terminal_roic if terminal_roic else wacc
    fcff_next = nopat_next * (1 - g_term / roic_t)
    pv += fcff_next / (wacc - g_term) / (1 + wacc) ** years
    return pv - net_debt


def solve_implied_growth(target_equity: float, rev0: float, margin: float, tax: float, s2c: float,
                         wacc: float, g_term: float, years: int, net_debt: float,
                         terminal_roic: Optional[float] = None) -> dict:
    """Trouve la croissance annuelle du chiffre d'affaires que le prix suppose.

    Parcourt une grille puis affine par dichotomie. Renvoie la plus petite solution.
    """
    def f(g: float) -> float:
        return dcf_equity_value(g, rev0, margin, tax, s2c, wacc, g_term, years, net_debt, terminal_roic) - target_equity

    n_steps = int(round((G_MAX - G_MIN) / G_STEP))
    prev_g = G_MIN
    prev_f = f(prev_g)
    if prev_f >= 0:
        return {"status": "below_range", "g": None}
    for i in range(1, n_steps + 1):
        g = G_MIN + i * G_STEP
        cur_f = f(g)
        if prev_f < 0 <= cur_f:
            lo, hi = prev_g, g
            for _ in range(60):
                mid = (lo + hi) / 2
                if f(mid) < 0:
                    lo = mid
                else:
                    hi = mid
            return {"status": "ok", "g": (lo + hi) / 2}
        prev_g, prev_f = g, cur_f
    return {"status": "above_range", "g": None}


def assess_valuation(f: Fundamentals, params: Params, fin_to_usd: float = 1.0) -> dict:
    """Verdict sur ce que le cours suppose : plausible, exigeant, improbable ou non évaluable."""
    years = f.years
    if not years or years[0].revenue is None or years[0].revenue <= 0:
        return _unavailable("Chiffre d'affaires indisponible : le DCF inversé n'est pas calculable.")
    if f.market_cap is None or f.market_cap <= 0:
        return _unavailable("Capitalisation boursière indisponible : le DCF inversé n'est pas calculable.")

    latest = years[0]
    margin_now = _op_margin(latest)
    margins = [m for m in (_op_margin(y) for y in years[:4]) if m is not None]
    margin_avg = sum(margins) / len(margins) if margins else None
    if margin_now is None or margin_now <= 0:
        return _unavailable("Marge d'exploitation nulle ou négative : un DCF simple n'a pas de sens ici.")

    tax = _effective_tax(years, params.tax_rate_default)
    s2c = _sales_to_capital(years, params.sales_to_capital_min, params.sales_to_capital_max)
    debt = latest.total_debt or 0.0
    cash = latest.cash or 0.0
    net_debt = debt - cash
    rev0 = latest.revenue

    scenarios = []
    for label, margin in (("marge actuelle", margin_now), ("marge moyenne", margin_avg)):
        if margin is None or margin <= 0:
            continue
        sol = solve_implied_growth(f.market_cap, rev0, margin, tax, s2c, params.wacc,
                                   params.terminal_growth, params.horizon_years, net_debt,
                                   params.wacc + params.terminal_roic_spread)
        scenarios.append({"label": label, "margin": round(margin, 4),
                          "status": sol["status"], "implied_growth": _r(sol["g"])})
    # Deux scénarios identiques n'apportent rien : on garde le premier.
    if len(scenarios) == 2 and abs(scenarios[0]["margin"] - scenarios[1]["margin"]) < 1e-4:
        scenarios = scenarios[:1]

    usable = [s for s in scenarios if s["status"] == "ok"]
    hist = revenue_cagr(years, 3)
    rev_usd = rev0 * fin_to_usd
    share = base_rate_share_above_20(rev_usd)

    if not usable:
        if any(s["status"] == "above_range" for s in scenarios):
            verdict = "improbable"
            reasons = [f"Même {G_MAX * 100:.0f} % de croissance annuelle du chiffre d'affaires ne justifie pas le cours actuel."]
        elif any(s["status"] == "below_range" for s in scenarios):
            verdict = "plausible"
            reasons = ["Le cours est inférieur à la valeur de l'entreprise même avec une forte baisse du chiffre d'affaires."]
        else:
            return _unavailable("Le DCF inversé n'a pas pu être résolu.")
        implied = None
    else:
        implied = max(s["implied_growth"] for s in usable)
        verdict, reasons = _verdict(implied, hist, share, params.horizon_years, rev_usd)

    entry_target = None
    if usable and implied is not None and verdict in ("exigeant", "improbable") and f.price:
        top = max(usable, key=lambda x: x["implied_growth"])
        entry_target = _entry_target(f, params, top["margin"], tax, s2c, net_debt, rev0, hist, rev_usd)

    return {
        "verdict": verdict,
        "implied_growth": _r(implied),
        "entry_target": entry_target,
        "historical_growth": _r(hist),
        "scenarios": scenarios,
        "base_rate_share": share,
        "base_rate_note": BASE_RATE_NOTE,
        "assumptions": {
            "wacc": params.wacc, "terminal_growth": params.terminal_growth,
            "terminal_roic_spread": params.terminal_roic_spread,
            "horizon_years": params.horizon_years, "tax_rate": round(tax, 3),
            "sales_to_capital": round(s2c, 2), "net_debt": round(net_debt, 0),
            "market_cap": round(f.market_cap, 0), "revenue": round(rev0, 0),
            "currency": f.currency,
        },
        "reasons": reasons,
    }


def _entry_target(f: Fundamentals, params: Params, margin: float, tax: float, s2c: float, net_debt: float,
                  rev0: float, hist: Optional[float], rev_usd: Optional[float]) -> Optional[dict]:
    """Prix auquel le cours ne demanderait plus qu'une croissance « plausible » (même seuil que le verdict)."""
    g = max(hist if hist is not None else 0.0, 0.08)
    cap = 0.145 if (rev_usd is not None and rev_usd >= 100e9) else 0.195   # sous les seuils « improbable »
    g = min(g, cap)
    equity = dcf_equity_value(g, rev0, margin, tax, s2c, params.wacc, params.terminal_growth,
                              params.horizon_years, net_debt, params.wacc + params.terminal_roic_spread)
    if equity <= 0 or equity >= f.market_cap:
        return None
    target = f.price * equity / f.market_cap
    drop = (1 - target / f.price) * 100
    return {"price": round(target, 2), "drop_pct": round(drop, 1), "growth_threshold": round(g, 4),
            "realistic": drop <= 40.0}


def _verdict(implied: float, hist: Optional[float], share: Optional[float], horizon: int,
             rev_usd: Optional[float] = None) -> tuple[str, list[str]]:
    hist_txt = f"{hist * 100:.1f} %" if hist is not None else "n.d."
    base = (f"Le cours suppose environ {implied * 100:.1f} % de croissance annuelle du chiffre d'affaires "
            f"pendant {horizon} ans ; la société a fait {hist_txt} par an sur la période récente.")
    if implied >= 0.30:
        return "improbable", [base, "Une croissance de 30 % par an sur 10 ans n'a pratiquement aucun précédent."]
    if rev_usd is not None and rev_usd >= 100e9 and implied >= 0.15:
        return "improbable", [base, "Aucune société partie de plus de 100 Md$ de ventes n'avait tenu plus de 15 % par an "
                                    "sur 10 ans dans les données de Mauboussin (seule Amazon a depuis fait exception)."]
    if implied >= 0.20 and share is not None and share <= 0.031:
        return "improbable", [base, f"Soutenir plus de 20 % par an pendant 10 ans est rare : {share * 100:.1f} % des sociétés de cette taille ou plus."]
    if implied > max(hist if hist is not None else 0.0, 0.08):
        return "exigeant", [base, "Le prix suppose une croissance supérieure à celle déjà réalisée : peu de marge d'erreur."]
    return "plausible", [base, "Cette attente est cohérente avec ce que la société a déjà réalisé."]


def _unavailable(reason: str) -> dict:
    return {"verdict": "non évaluable", "implied_growth": None, "historical_growth": None,
            "scenarios": [], "base_rate_share": None, "base_rate_note": BASE_RATE_NOTE,
            "assumptions": {}, "reasons": [reason]}


def _r(v: Optional[float]) -> Optional[float]:
    return None if v is None else round(v, 4)
