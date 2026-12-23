"""Avis sur un ETF, un fonds ou une crypto : ici, pas de comptes de société à lire. On regarde ce qu'il a rapporté face
au marché mondial, ce qu'il coûte, comment il se comporte aujourd'hui et le risque qu'il fait courir.
Même sortie que l'avis d'une action (décision, note, piliers), pour la même page."""
from __future__ import annotations

import datetime as dt
import math
import re
from typing import Optional

from .avis import BUY, NO, TREND, UNKNOWN, WAIT, Pillar, _n, _sg
from .models import Prices

LEVER = re.compile(r"\b(2x|3x|-1x|-2x|-3x|leveraged|ultra|short|inverse|daily|bear|bull)\b", re.I)


def _ret(c: list[float], days: int) -> Optional[float]:
    return c[-1] / c[-days - 1] - 1 if len(c) > days and c[-days - 1] else None


def _cagr(c: list[float], dates: list[str], years: int) -> Optional[float]:
    if not c or not dates:
        return None
    end = dt.date.fromisoformat(dates[-1])
    lim = (end - dt.timedelta(days=int(365.25 * years))).isoformat()
    old = [(d, v) for d, v in zip(dates, c) if d <= lim]
    if not old or (dt.date.fromisoformat(dates[0]) > dt.date.fromisoformat(lim) + dt.timedelta(days=20)):
        return None
    return (c[-1] / old[-1][1]) ** (1 / years) - 1 if old[-1][1] else None


def _drawdown(c: list[float]) -> Optional[float]:
    peak, worst = 0.0, 0.0
    for v in c:
        peak = max(peak, v)
        if peak:
            worst = min(worst, v / peak - 1)
    return worst if c else None


def _vol(c: list[float], n: int = 252) -> Optional[float]:
    """Volatilité annualisée ; n = jours de cotation dans une année (365 pour une crypto)."""
    s = c[-n - 1:]
    r = [s[i] / s[i - 1] - 1 for i in range(1, len(s)) if s[i - 1]]
    if len(r) < 20:
        return None
    m = sum(r) / len(r)
    return math.sqrt(sum((x - m) ** 2 for x in r) / (len(r) - 1)) * math.sqrt(n)


def judge_fund(kind: str, name: str, prices: Prices, bench: Prices, fees: Optional[float] = None,
               regime: Optional[dict] = None, weekly: bool = False) -> dict:
    """kind : « ETF », « MUTUALFUND » ou « CRYPTOCURRENCY ». prices / bench : cours journaliers sur 5 ans."""
    c, d = prices.close, prices.dates
    crypto = kind == "CRYPTOCURRENCY"
    past, now, risk = Pillar("Le passé"), Pillar("Aujourd'hui"), Pillar("Coût et risque")
    if len(c) < 120:
        return {"decision": UNKNOWN, "score": None, "headline": f"Pas assez d'historique de cours sur {name} pour se prononcer.",
                "points": None, "pepite": False, "potentiel": None, "pillars": [], "thesis": {}, "change_mind": [], "horizon": "", "kind": kind}

    # ---------- le passé : ce qu'il a rapporté, face au marché mondial ----------
    vetoes, waits = [], []
    c5, b5 = _cagr(c, d, 5), _cagr(bench.close, bench.dates, 5) if len(bench) else None
    c3 = _cagr(c, d, 3)
    yd = 365 if crypto else 252                     # jours de cotation par an
    ref, yrs = (c5, 5) if c5 is not None else (c3, 3) if c3 is not None else (_ret(c, yd), 1)
    bref = (b5 if yrs == 5 else _cagr(bench.close, bench.dates, 3) if yrs == 3 else _ret(bench.close, 252)) if len(bench) else None
    if ref is not None:
        txt = f"{_sg(ref * 100, 1)} % " + (f"par an sur {yrs} ans" if yrs > 1 else "sur un an")
        if bref is not None and not crypto:
            gap = ref - bref
            txt += f" (marché mondial : {_sg(bref * 100, 1)} %)"
            past.add(2 if gap >= .01 else 1 if gap >= -.01 else 0 if gap >= -.03 else -2, 2, txt, "perf")
        else:
            past.add(1 if ref > 0 else -2, 2, txt, "perf")
    dd = _drawdown(c)
    if dd is not None:
        past.add(1 if dd > -.25 else 0 if dd > -.40 else -1, 1, f"Pire chute sur la période : {_n(dd * 100, 0)} %", "drawdown")

    # ---------- aujourd'hui : tendance et contexte ----------
    ma200 = sum(c[-200:]) / 200 if len(c) >= 200 else None      # même repère pour tous : 200 séances
    price = c[-1]
    if ma200:
        gap = price / ma200 - 1
        if gap > .15:
            now.add(-1, 1, f"{_n(gap * 100, 0)} % au-dessus de sa moyenne 200 jours : il a beaucoup monté récemment", "stretch")
            waits.append("Il a beaucoup monté ces derniers mois : acheter en plusieurs fois limite le risque d'entrer au plus haut.")
        elif gap >= 0:
            now.add(1, 1, "Tendance de fond haussière (au-dessus de sa moyenne 200 jours)", "trend")
        else:
            now.add(0 if not crypto else -1, 1, f"Sous sa moyenne 200 jours ({_n(gap * 100, 1)} %) : la tendance a faibli", "trend")
    r1 = _ret(c, yd)
    if r1 is not None:
        now.add(1 if r1 > 0 else 0, 1, f"Sur un an : {_sg(r1 * 100)} %", "1y")
    st = (regime or {}).get("state")
    if st and not crypto:
        now.add(-1 if st == "Défensif" else 0, 1, f"Marché mondial : tendance {TREND[st]}", "market")

    # ---------- coût et risque ----------
    vol = _vol(c, yd)
    if fees is not None and not crypto:
        risk.add(2 if fees <= .003 else 1 if fees <= .006 else -1 if fees <= .012 else -2, 2,
                 f"Frais annuels : {_n(fees * 100, 2)} %" + (" (bas)" if fees <= .003 else " (élevés)" if fees > .012 else ""), "fees")
        if fees > .015:
            vetoes.append(f"Frais de {_n(fees * 100, 1)} % par an : un ETF équivalent moins cher fera mieux sur la durée.")
    if vol is not None:
        lim = (.6, .9) if crypto else (.18, .30)
        risk.add(1 if vol <= lim[0] else 0 if vol <= lim[1] else -2, 1,
                 f"Variations : {_n(vol * 100, 0)} % par an" + (" (forte agitation)" if vol > lim[1] else ""), "vol")
    if LEVER.search(name or ""):
        vetoes.append("Produit à effet de levier ou inversé : fait pour quelques jours, il perd de la valeur s'il est gardé longtemps.")
        risk.add(-2, 2, "Effet de levier ou position inversée", "lever")
    if crypto:
        risk.add(-1, 1, "Aucun revenu ni bénéfice derrière le prix : sa valeur dépend de la demande", "crypto")

    scores = [p.score() for p in (past, now, risk) if p.score() is not None]
    score = round(.4 * (past.score() or 50) + .25 * (now.score() or 50) + .35 * (risk.score() or 50)) if scores else None
    if vetoes:
        decision = NO
    elif crypto:
        decision = WAIT if (score or 0) >= 45 else NO
        waits.insert(0, "Actif très agité : n'y mets que ce que tu acceptes de voir baisser de moitié, en achats réguliers plutôt qu'en une fois.")
    elif (score or 0) >= 65 and not waits:
        decision = BUY
    elif (score or 0) >= 50:
        decision = WAIT
    else:
        decision = NO

    pos = [l["text"] for p in (past, now, risk) for l in p.lines if l["s"] > 0]
    neg = [l["text"] for p in (past, now, risk) for l in p.lines if l["s"] < 0]
    points = None
    if decision == NO:
        head = "Non. " + (vetoes[0] if vetoes else "Trop de points faibles : " + ", ".join(x.split(" (")[0].lower() for x in neg[:2]) + ".")
        points = None if vetoes else {"label": "Trop de points faibles", "items": neg[:2]}
    elif decision == WAIT:
        head = "Pas maintenant. " + (waits[0] if waits else "Le dossier est correct, sans être assez convaincant aujourd'hui.")
    else:
        head = "Oui. " + ("Points forts : " + ", ".join(x.split(" (")[0].lower() for x in pos[:3]) + "." if pos else "")
        points = {"label": "Points forts", "items": pos[:3]} if pos else None
    change = ["Il passe durablement sous sa moyenne 200 jours."] if decision == BUY else []
    if not crypto:
        change.append("Ses frais augmentent ou un équivalent nettement moins cher existe.")
    return {"decision": decision, "score": score, "headline": head, "points": points, "pepite": False, "potentiel": None,
            "pillars": [past.out(), now.out(), risk.out()], "vetoes": vetoes, "waits": waits, "entry_price": None,
            "thesis": {"pourquoi": pos[:4], "risques": neg[:3] or ["Aucun point faible majeur dans les données disponibles."]},
            "change_mind": change, "horizon": "5 ans et plus" if not crypto else "long terme, petite part", "kind": kind,
            "fees": fees, "volatility": vol, "drawdown": dd, "cagr": ref, "cagr_years": yrs}
