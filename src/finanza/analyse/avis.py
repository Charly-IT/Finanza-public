"""Avis d'investisseur : passé, présent, futur, puis une réponse nette (Investir / Attendre / Ne pas investir).

Chaque pilier aligne des constats (✓ point fort, ⚠ point d'attention, ✗ point faible) qui valent des points.
Le score de chaque pilier va de 0 à 100 ; la note finale les pondère, puis des règles de prudence tranchent :
- un vrai problème (annonce grave à la SEC, entreprise fragile, prévisions qui s'effondrent) interdit l'achat ;
- une baisse du cours alors que les prévisions de bénéfices tiennent est traitée comme une peur du marché (bonus) ;
- une baisse qui suit des prévisions en recul est traitée comme justifiée (malus) ;
- des résultats imminents ou un marché en mode défensif font attendre, même pour une très bonne société.
Rien n'est garanti : l'avis dit ce que ferait un investisseur méthodique avec ces données, pas ce que fera le cours.
"""
from __future__ import annotations

import datetime as dt
from typing import Optional

from .models import Fundamentals, Prices

W_PAST, W_NOW, W_FUTURE = 0.35, 0.30, 0.35
BUY, WAIT, NO, UNKNOWN = "Investir", "Attendre", "Ne pas investir", "Pas assez de données"


def _n(v: float, d: int = 1) -> str:
    return f"{v:,.{d}f}".replace(",", " ").replace(".", ",")


def _md(v: float) -> str:
    """Montant en milliards ou millions, à la française."""
    if v >= 1e9:
        return f"{_n(v / 1e9, 0)} Md"
    return f"{_n(v / 1e6, 0)} M"


class Pillar:
    def __init__(self, name: str):
        self.name, self.lines, self.pts, self.max = name, [], 0.0, 0.0

    def add(self, pts: float, best: float, text: str, key: str = "") -> None:
        """pts : points obtenus ; best : points d'un constat parfait (sert d'échelle)."""
        self.pts += pts
        self.max += best
        self.lines.append({"s": 1 if pts > 0 else (-1 if pts < 0 else 0), "text": text, "key": key})

    @property
    def known(self) -> int:
        return len(self.lines)

    def score(self) -> Optional[float]:
        if not self.max:
            return None
        # -max → 0, 0 → 50, +max → 100
        return max(0.0, min(100.0, 50 + 45 * self.pts / self.max))

    def out(self) -> dict:
        s = self.score()
        order = sorted(self.lines, key=lambda l: -l["s"])
        return {"name": self.name, "score": None if s is None else round(s), "lines": order}


def _ret(close: list[float], days: int) -> Optional[float]:
    if len(close) <= days or not close[-days - 1]:
        return None
    return close[-1] / close[-days - 1] - 1


def _ma(close: list[float], n: int) -> Optional[float]:
    return sum(close[-n:]) / n if len(close) >= n else None


def _price_on(prices: Prices, ym: str) -> Optional[float]:
    """Cours de clôture le plus proche de la fin d'un mois « AAAA-MM »."""
    target = f"{ym}-31"
    best = None
    for d, c in zip(prices.dates, prices.close):
        if d <= target:
            best = c
        else:
            break
    return best


def _pe_history(f: Fundamentals, prices: Prices, fin_to_quote: float) -> tuple[Optional[float], Optional[float]]:
    """PER actuel et PER moyen des exercices passés, avec le nombre d'actions d'aujourd'hui (approximation)."""
    if not f.years or not f.market_cap or not f.price:
        return None, None
    shares = f.market_cap / f.price              # capitalisation en devise des comptes / cours → parts × (fin/quote)
    ni0 = f.years[0].net_income
    pe_now = f.market_cap / ni0 if ni0 and ni0 > 0 else None
    hist = []
    for y in f.years[1:4]:
        px = _price_on(prices, y.year)
        if px and y.net_income and y.net_income > 0:
            hist.append(px * shares / y.net_income)
    # le PER courant utilise le dernier exercice : on compare à la même mesure dans le passé (prix de fin d'exercice)
    px0 = _price_on(prices, f.years[0].year)
    if px0 and ni0 and ni0 > 0:
        hist.insert(0, px0 * shares / ni0)
    avg = sum(hist) / len(hist) if len(hist) >= 2 else None
    return pe_now, avg


def judge(f: Fundamentals, prices: Prices, bench: Prices, quality: dict, pro: dict, ctx: Optional[dict] = None,
          extra: Optional[dict] = None, fin_to_usd: float = 1.0, earnings_wait_days: int = 7,
          today: Optional[dt.date] = None) -> dict:
    ctx, extra, pro = ctx or {}, extra or {}, pro or {}
    today = today or dt.date.today()
    close = prices.close
    price = f.price or (close[-1] if close else None)
    past, now, fut = Pillar("Le passé"), Pillar("Aujourd'hui"), Pillar("L'avenir")

    # ---------- LE PASSÉ : l'entreprise a-t-elle fait ses preuves ? ----------
    cap_usd = (f.market_cap or 0) * fin_to_usd
    if cap_usd:
        if cap_usd >= 200e9:
            past.add(2, 2, f"Géant mondial : {_md(cap_usd)} $ de capitalisation", "size")
        elif cap_usd >= 20e9:
            past.add(1, 2, f"Grande entreprise : {_md(cap_usd)} $ de capitalisation", "size")
        elif cap_usd >= 2e9:
            past.add(0, 2, f"Entreprise moyenne : {_md(cap_usd)} $ de capitalisation", "size")
        else:
            past.add(-1, 2, f"Petite capitalisation ({_md(cap_usd)} $) : plus fragile", "size")
    ys = [y for y in f.years if y.revenue]
    cagr = None
    if len(ys) >= 3:
        n = len(ys) - 1
        first, last = ys[-1].revenue, ys[0].revenue
        if first and first > 0 and last > 0:
            cagr = (last / first) ** (1 / n) - 1
            txt = f"Chiffre d'affaires {'+' if cagr >= 0 else ''}{_n(cagr * 100, 0)} % par an sur {n} ans"
            past.add(2 if cagr >= .15 else 1 if cagr >= .05 else 0 if cagr >= 0 else -2, 2, txt, "growth")
    g = quality.get("grade")
    if g in ("solide", "correct", "fragile"):
        past.add({"solide": 2, "correct": 1, "fragile": -2}[g], 2,
                 {"solide": "Très rentable (qualité solide)", "correct": "Rentabilité correcte",
                  "fragile": "Rentabilité fragile"}[g], "quality")
    y0 = f.years[0] if f.years else None
    if y0 and y0.revenue and y0.operating_income is not None:
        om = y0.operating_income / y0.revenue
        past.add(1 if om >= .2 else 0 if om >= .05 else -2, 1, f"Marge d'exploitation de {_n(om * 100, 0)} %", "margin")
    fcfs = [y.fcf for y in f.years[:4] if y.fcf is not None]
    if len(fcfs) >= 2:
        if all(v > 0 for v in fcfs):
            past.add(1, 1, f"Génère du cash chaque année ({len(fcfs)} ans sur {len(fcfs)})", "fcf")
        elif fcfs[0] < 0:
            past.add(-1, 1, "Brûle du cash sur le dernier exercice", "fcf")
        else:
            past.add(0, 1, "Cash généré irrégulier", "fcf")
    if y0 and (y0.ebit or y0.operating_income):
        ebit = y0.ebit or y0.operating_income
        net_debt = (y0.total_debt or 0) - (y0.cash or 0)
        if net_debt <= 0:
            past.add(1, 1, "Plus de trésorerie que de dettes", "debt")
        elif ebit > 0:
            lev = net_debt / ebit
            past.add(0 if lev <= 2.5 else -1 if lev <= 4 else -2, 1, f"Dette nette = {_n(lev, 1)} années de résultat", "debt")
        else:
            past.add(-2, 1, "Endettée et sans résultat d'exploitation", "debt")
    r5, b5 = _ret(close, min(len(close) - 1, 1260)), _ret(bench.close, min(len(bench.close) - 1, 1260))
    yrs = round(min(len(close) - 1, 1260) / 252, 1) if close else 0
    if r5 is not None and b5 is not None and yrs >= 2:
        ex = (r5 - b5) * 100
        past.add(1 if ex >= 20 else -1 if ex <= -20 else 0, 1,
                 f"Bourse sur {_n(yrs, 0)} ans : {'+' if r5 >= 0 else ''}{_n(r5 * 100, 0)} % (indice {'+' if b5 >= 0 else ''}{_n(b5 * 100, 0)} %)", "track")

    # ---------- AUJOURD'HUI : le prix et le moment ----------
    dd = None
    if len(close) >= 30:
        hi = max(close[-252:])
        dd = (close[-1] / hi - 1) * 100 if hi else None
        if dd is not None:
            if dd <= -30:
                now.add(1, 2, f"Cours {_n(abs(dd), 0)} % sous son plus haut d'un an : grosse décote", "drawdown")
            elif dd <= -12:
                now.add(1, 2, f"Cours {_n(abs(dd), 0)} % sous son plus haut d'un an", "drawdown")
            elif dd >= -3:
                now.add(0, 2, "Cours proche de son plus haut d'un an", "drawdown")
            else:
                now.add(0, 2, f"Cours {_n(abs(dd), 0)} % sous son plus haut d'un an", "drawdown")
    pe_now, pe_avg = _pe_history(f, prices, 1.0)
    if pe_now and pe_avg:
        r = pe_now / pe_avg
        txt = f"Prix / bénéfices {_n(pe_now, 0)}, contre {_n(pe_avg, 0)} en moyenne ces dernières années"
        now.add(2 if r <= .8 else 1 if r <= 1.05 else 0 if r <= 1.35 else -1, 2,
                txt + (" : moins cher que d'habitude" if r <= .95 else " : plus cher que d'habitude" if r >= 1.15 else ""), "pe_hist")
    elif pe_now is None and f.years and (f.years[0].net_income or 0) <= 0:
        now.add(-1, 2, "Pas de bénéfice : le prix repose entièrement sur l'avenir", "pe_hist")
    fpe, gr = pro.get("forward_pe"), pro.get("growth_next_pct")
    peg = None
    if fpe and fpe > 0 and gr and gr > 0:
        peg = fpe / gr
        if peg < .4 or fpe < 5:      # chiffre trop beau pour être fiable (donnée Yahoo incohérente) : compté prudemment
            now.add(1, 2, f"Prix / bénéfices attendus {_n(fpe, 0)} pour {_n(gr, 0)} % de croissance attendue (à vérifier : chiffre inhabituel)", "peg")
        else:
            now.add(2 if peg <= 1 else 1 if peg <= 1.8 else 0 if peg <= 3 else -1, 2,
                    f"Prix / bénéfices attendus {_n(fpe, 0)} pour {_n(gr, 0)} % de croissance attendue (ratio {_n(peg, 1)})", "peg")
    elif fpe and fpe > 0:
        now.add(1 if fpe <= 15 else 0 if fpe <= 30 else -1, 2, f"Prix / bénéfices attendus : {_n(fpe, 0)}", "peg")
    ma50, ma200 = _ma(close, 50), _ma(close, 200)
    if ma50 and ma200 and price:
        if price > ma50 and ma50 > ma200:
            now.add(1, 1, "Tendance haussière (au-dessus des moyennes 50 et 200 jours)", "trend")
        elif price > ma50:
            now.add(1, 1, "Le cours se reprend (repasse au-dessus de sa moyenne 50 jours)", "trend")
        elif price < ma200 * .85:
            now.add(-1, 1, "Le cours chute encore (15 % sous sa moyenne 200 jours)", "trend")
        else:
            now.add(0, 1, "Le cours n'a pas encore fini de baisser (sous sa moyenne 50 jours)", "trend")
    reg, st = (ctx.get("regime") or {}).get("state"), (ctx.get("stress") or {}).get("state")
    if reg or st:
        bad = reg == "Défensif" or st == "Stress"
        now.add(-1 if bad else 0, 1, "Marché : tendance " + {"Favorable": "favorable", "Prudent": "prudente", "Défensif": "défensive"}.get(reg, "non évaluée") + (f", stress {str(st).lower()}" if st else ""), "market")
    sp = pro.get("short_pct")
    if sp is not None and sp >= .1:
        now.add(-1, 1, f"{_n(sp * 100, 0)} % des actions vendues à découvert : des pros parient sur la baisse", "short")
    wr = extra.get("wiki_ratio")
    if wr and wr >= 3:
        now.add(-1, 1, f"Engouement soudain du public (×{_n(wr, 1)} de visites) : risque d'emballement", "hype")

    # ---------- L'AVENIR : ce qu'attendent ceux qui suivent la société ----------
    if gr is not None:
        fut.add(2 if gr >= 15 else 1 if gr >= 5 else 0 if gr >= 0 else -2, 2,
                f"Bénéfice par action attendu {'+' if gr >= 0 else ''}{_n(gr, 0)} % l'an prochain", "eps_growth")
    e90 = pro.get("eps_chg_90d_1y")
    if e90 is None:
        e90 = pro.get("eps_chg_90d_0y")
    if e90 is not None:
        fut.add(2 if e90 >= 3 else 1 if e90 >= 0 else 0 if e90 >= -3 else -2, 2,
                f"Prévisions de bénéfice {'relevées' if e90 >= 0 else 'abaissées'} de {_n(abs(e90), 1)} % en 3 mois", "revisions")
    rn = pro.get("rev_net_30d")
    if rn is not None:
        up, down = pro.get("rev_up_30d", 0), pro.get("rev_down_30d", 0)
        fut.add(1 if rn >= .3 else -1 if rn <= -.3 else 0, 1, f"Analystes ce mois : {up} hausse(s), {down} baisse(s) de prévision", "rev30")
    sa = pro.get("surprise_avg_pct")
    if sa is not None:
        fut.add(1 if sa >= 3 else -1 if sa < 0 else 0, 1,
                f"Derniers résultats {'au-dessus' if sa >= 0 else 'en dessous'} des attentes ({'+' if sa >= 0 else ''}{_n(sa, 0)} %)", "surprise")
    bn, ba = pro.get("bank_net"), pro.get("bank_actions_30d")
    if bn is not None and ba:
        fut.add(1 if bn >= .3 else -1 if bn <= -.3 else 0, 1,
                f"Banques sur 30 jours : {ba['upgrades'] + ba['target_raises']} relèvement(s), {ba['downgrades'] + ba['target_cuts']} abaissement(s)", "banks")
    bs = pro.get("bull_share")
    if bs is not None:
        fut.add(1 if bs >= .7 else -1 if bs <= .4 else 0, 1, f"{_n(bs * 100, 0)} % des analystes conseillent d'acheter", "consensus")
    if extra.get("sec_insider_buys"):
        fut.add(1, 1, f"Dirigeants acheteurs avec leur argent ({extra['sec_insider_buys']} achat(s) déclaré(s) à la SEC)", "insiders")
    for ev in (extra.get("sec_events") or [])[:2]:
        fut.add(0, 0, f"Annonce officielle récente : {ev}", "sec")
    tu = pro.get("target_upside_pct")

    # ---------- Synthèse ----------
    sp_, sn_, sf_ = past.score(), now.score(), fut.score()
    known = [(s, w) for s, w in ((sp_, W_PAST), (sn_, W_NOW), (sf_, W_FUTURE)) if s is not None]
    vetoes, waits = [], []
    dip = None
    if dd is not None and dd <= -15:
        rev = e90 if e90 is not None else 0
        if (sf_ or 0) >= 55 and rev >= -2:
            dip = {"cause": "peur", "text": f"Le cours a perdu {_n(abs(dd), 0)} % alors que les prévisions de bénéfices tiennent : "
                   "c'est le marché qui a peur, pas l'entreprise qui va mal."}
        elif rev <= -3:
            dip = {"cause": "fondamentaux", "text": f"Le cours a perdu {_n(abs(dd), 0)} % et les prévisions de bénéfices baissent : "
                   "la baisse a une vraie raison."}
        else:
            dip = {"cause": "incertain", "text": f"Le cours a perdu {_n(abs(dd), 0)} % sans signal net sur les bénéfices."}

    # ---------- Potentiel : jusqu'où ça peut aller (croissance, prévisions qui montent, prix raisonnable, place pour grandir) ----------
    pot, pot_why = 0, []
    if cagr is not None:
        pts = 25 if cagr >= .30 else 18 if cagr >= .20 else 10 if cagr >= .10 else 0
        pot += pts
        if pts >= 18:
            pot_why.append(f"ventes +{_n(cagr * 100, 0)} %/an")
    if gr is not None:
        pts = 20 if gr >= 30 else 12 if gr >= 15 else 5 if gr >= 5 else 0
        pot += pts
        if pts >= 12:
            pot_why.append(f"bénéfices attendus +{_n(gr, 0)} %")
    if e90 is not None:
        pts = 15 if e90 >= 5 else 10 if e90 >= 2 else 4 if e90 >= 0 else 0
        pot += pts
        if pts >= 10:
            pot_why.append("prévisions relevées")
    if peg is not None:
        pot += 5 if (peg < .4 or (fpe or 0) < 5) else 15 if peg <= .8 else 10 if peg <= 1.2 else 5 if peg <= 1.8 else 0
        if .4 <= peg <= 1.2 and (fpe or 0) >= 5:
            pot_why.append("prix raisonnable pour sa croissance")
    if cap_usd:
        pot += 10 if cap_usd <= 30e9 else 6 if cap_usd <= 150e9 else 2
    if ma50 and ma200 and price:
        if price > ma50 > ma200:
            pot += 10
            pot_why.append("le marché commence à suivre")
        elif price > ma50:
            pot += 6
        elif dd is not None and dd <= -20 and (e90 or 0) > 0:
            pot += 8
    if sa is not None and sa >= 5:
        pot += 5
    pot = min(100, pot)

    if len(known) < 2 or past.known < 3 or fut.known < 2:
        decision, score = UNKNOWN, None
    else:
        tot = sum(w for _, w in known)
        score = sum(s * w for s, w in known) / tot
        if dip and dip["cause"] == "peur":
            score += 5
        elif dip and dip["cause"] == "fondamentaux":
            score -= 8
        score = max(0.0, min(97.0, score))
        if extra.get("sec_critique"):
            vetoes.append("Annonce grave déclarée à la SEC (faillite, comptes non fiables, radiation ou dépréciation lourde).")
        if sp_ is not None and sp_ < 40:
            bad = [_short(l["text"]) for l in past.lines if l["s"] < 0][:3]
            vetoes.append("Entreprise en mauvaise santé aujourd'hui" + (f" : {', '.join(bad)}." if bad else "."))
        if sf_ is not None and sf_ < 40:
            vetoes.append("Les perspectives se dégradent : les analystes baissent leurs prévisions.")
        dte = pro.get("days_to_earnings")
        if dte is not None and 0 <= dte <= earnings_wait_days:
            waits.append(f"Résultats dans {dte} jour(s) : attends la publication, le cours peut bouger de 10 % dans un sens ou l'autre.")
        if reg == "Défensif":
            waits.append("Marché en mode défensif : pas de nouvel achat tant qu'il ne se reprend pas.")
        if (sn_ or 0) < 45:
            waits.append("Trop cher ou mauvais moment aujourd'hui : le prix ou la tendance ne suivent pas.")
        strong = score >= 72 and (sf_ or 0) >= 60 and (sp_ or 0) >= 55
        if vetoes or score < 55:
            decision = NO
        elif strong and not waits:
            decision = BUY
        else:
            decision = WAIT
            if not waits:
                waits.append("Bonne société, mais pas assez d'arguments réunis pour acheter maintenant.")
    pepite = decision == BUY and pot >= 65 and (sf_ or 0) >= 70

    # Prix auquel l'avis deviendrait plus favorable (quand c'est le prix qui bloque)
    entry = None
    if decision == WAIT and price and pe_now and pe_avg and pe_now > pe_avg * 1.05:
        entry = round(price * pe_avg / pe_now, 2)
    elif decision == WAIT and price and ma200 and price > ma200 * 1.15:
        entry = round(ma200, 2)

    pos = [l["text"] for p in (past, now, fut) for l in p.lines if l["s"] > 0]
    neg = [l["text"] for p in (past, now, fut) for l in p.lines if l["s"] < 0]
    headline = _headline(decision, f, dip, pos, neg, vetoes, waits, entry)
    if pepite:
        headline = "Oui, c'est une pépite : " + ", ".join(pot_why[:4]) + "." + (f" {dip['text']}" if dip and dip["cause"] == "peur" else "")
    thesis = _thesis(f, pos, neg, gr, e90)
    change = _change_mind(decision, e90, y0, price, ma200, dd)

    return {
        "decision": decision, "score": None if score is None else round(score), "headline": headline,
        "pepite": pepite, "potentiel": pot, "potentiel_why": pot_why,
        "pillars": [past.out(), now.out(), fut.out()],
        "dip": dip, "vetoes": vetoes, "waits": waits, "entry_price": entry,
        "target_upside_pct": None if tu is None else round(tu, 1),
        "thesis": thesis, "change_mind": change,
        "horizon": "3 à 5 ans", "price": price, "currency": f.quote_currency or f.currency,
        "as_of": today.isoformat(),
    }


def _short(t: str) -> str:
    t = t.split(" : ")[0]
    return t[0].lower() + t[1:] if t else t


def _headline(decision, f, dip, pos, neg, vetoes, waits, entry) -> str:
    name = f.name or f.ticker
    if decision == UNKNOWN:
        return f"Pas assez de données fiables sur {name} pour se prononcer."
    if decision == NO:
        why = vetoes[0] if vetoes else (dip["text"] if dip and dip["cause"] == "fondamentaux" else
                                        ("Trop de points faibles : " + ", ".join(_short(x) for x in neg[:2]) + ".") if neg else "Le dossier n'est pas assez solide.")
        return f"Non. {why}"
    if decision == WAIT:
        w = waits[0] if waits else "Pas encore le bon moment."
        return f"Pas maintenant. {w}" + (f" Prix d'achat plus intéressant : vers {_n(entry, 2)}." if entry else "")
    lead = dip["text"] if dip and dip["cause"] == "peur" else ("Points forts : " + ", ".join(_short(x) for x in pos[:3]) + ".")
    return f"Oui. {lead}"


def _thesis(f, pos, neg, gr, e90) -> dict:
    return {"pourquoi": pos[:4], "risques": neg[:3] or ["Aucun point faible majeur dans les données disponibles."],
            "secteur": " · ".join(x for x in (f.sector, f.industry) if x)}


def _change_mind(decision, e90, y0, price, ma200, dd) -> list[str]:
    out = ["Les prévisions de bénéfice de l'an prochain baissent de plus de 5 % en 3 mois."]
    if y0 and y0.revenue and y0.operating_income:
        om = y0.operating_income / y0.revenue
        out.append(f"La marge d'exploitation retombe sous {_n(max(om * .75, 0) * 100, 0)} % (elle est à {_n(om * 100, 0)} %).")
    out.append("Une annonce grave à la SEC ou un départ soudain de la direction.")
    if decision == "Investir" and ma200 and price:
        out.append(f"Le cours clôture durablement sous {_n(ma200 * .85, 2)} (15 % sous sa moyenne 200 jours).")
    return out
