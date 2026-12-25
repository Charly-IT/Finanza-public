"""Plan d'achat : où placer l'argent du mois, entre un ETF Monde (le cœur) et une action du moment (le satellite).

- Le cœur s'achète chaque mois, quel que soit le marché : acheter régulièrement évite de tout investir au pire jour.
- Une action n'est achetée que si son avis dit « Investir », qu'elle n'a pas déjà flambé, qu'elle ne publie pas ses résultats dans les
  jours qui viennent et qu'aucune mauvaise nouvelle ne vient de tomber. Sinon l'argent attend, et part sur le cœur au bout de trois mois.
- On se rapproche de la répartition choisie avec les nouveaux versements seulement : aucune vente, donc ni frais ni impôt déclenchés.
- PEA : actions entières de sociétés européennes. Compte-titres : fractions possibles selon le courtier.
Finanza ne passe aucun ordre : c'est une liste à faire soi-même, et aucune règle ne garantit un gain."""
from __future__ import annotations

import datetime as dt
import re
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

from ..accounts import _amount
from ..db import atomic
from ..sources import SourceError
from .avis import BUY
from .ligne import PEA
from .service import clean

KEY = "achat"
EARN_WAIT_DAYS = 5                  # résultats dans moins de 5 jours : on attend la publication
ABOVE_ZONE = 0.08                   # plus de 8 % au-dessus du prix visé : trop cher pour l'instant
MAX_WEIGHT = 15.0                   # une ligne qui pèse déjà 15 % des placements n'est pas renforcée
MAX_FEE_PCT = 2.5                   # au-delà, les frais mangent trop de l'achat
FEES = {"pea_pct": 0.5, "pea_min": 0.0, "cto_pct": 0.05, "cto_min": 0.95, "cto_fractions": True}
CORE_PCT = 80.0
# ETF actions monde proposé au départ, selon le pays ; l'utilisateur choisit le sien
CORES = {"FR": "WPEA.PA", "GB": "SWDA.L", "CH": "SWDA.SW", "US": "VT", "CA": "XEQT.TO"}
CORE_DEFAULT = "IWDA.AS"
FUND = re.compile(r"\b(etf|ucits|ishares|amundi|lyxor|vanguard|spdr|xtrackers|invesco|msci|ftse|tracker|index|indiciel)\b", re.I)
BROAD = re.compile(r"world|monde|acwi|all[- ]?country|all[- ]?world|emerging|\bem\b|émerg|emerg|global", re.I)
PEA_COUNTRIES = {"france", "germany", "italy", "netherlands", "spain", "belgium", "ireland", "portugal", "finland", "austria", "luxembourg", "greece",
                 "denmark", "sweden", "poland", "czech republic", "czechia", "hungary", "romania", "bulgaria", "croatia", "slovakia", "slovenia",
                 "estonia", "latvia", "lithuania", "cyprus", "malta", "iceland", "liechtenstein", "norway"}


def pea_ok(ticker: str, country: Optional[str]) -> bool:
    """Société européenne cotée en Europe : éligible au PEA en règle générale."""
    return "." in ticker and (country or "").strip().lower() in PEA_COUNTRIES


def is_core(line: dict, core: str) -> bool:
    n = line.get("name") or ""
    return line["ticker"].upper() == core.upper() or bool(FUND.search(n) and BROAD.search(n))


def split(deposit: float, core_value: float, sat_value: float, core_pct: float) -> tuple[float, float]:
    """Un versement réparti pour se rapprocher de la cible sans rien vendre : (cœur, satellite)."""
    need = core_pct / 100 * (core_value + sat_value + deposit) - core_value
    to_core = round(min(deposit, max(0.0, need)), 2)
    return to_core, round(deposit - to_core, 2)


def mood(regime: Optional[dict], fear: Optional[float]) -> dict:
    """Humeur du marché, et ce qu'elle change au plan."""
    state = (regime or {}).get("state")
    if (fear is not None and fear <= 25) or state == "Défensif":
        return {"level": "peur", "label": "Le marché a peur", "fear": fear, "regime": state, "strict": True,
                "text": "L'ETF s'achète comme prévu. Pour les actions, les règles se resserrent : seulement celles qui ne sont pas au plus haut."}
    if fear is not None and fear >= 75:
        return {"level": "euphorie", "label": "Le marché s'emballe", "fear": fear, "regime": state, "strict": True,
                "text": "L'ETF s'achète comme prévu. Pour les actions, pas de course après ce qui a déjà flambé."}
    if state == "Prudent":
        return {"level": "calme", "label": "Marché hésitant", "fear": fear, "regime": state, "strict": True,
                "text": "L'ETF s'achète comme prévu. Pour les actions, on évite celles qui ont déjà beaucoup monté."}
    return {"level": "calme", "label": "Marché normal", "fear": fear, "regime": state, "strict": False, "text": "Le plan s'applique tel quel."}


def fees_of(f: Optional[dict]) -> dict:
    out = dict(FEES)
    for k, v in (f or {}).items():
        if k == "cto_fractions":
            out[k] = bool(v)
        elif k in FEES and v not in (None, ""):
            try:
                out[k] = min(100.0, max(0.0, float(str(v).replace(",", "."))))
            except ValueError:
                raise ValueError("Frais invalides.")
    return out


def fee(where: str, amount: float, f: dict) -> float:
    return round(max(f[f"{where}_min"], amount * f[f"{where}_pct"] / 100), 2)


def _money(v: float) -> str:
    return f"§{v:.2f}§"                                      # mis en forme par l'interface, dans la devise affichée


def judge(c: dict, md: dict) -> tuple[Optional[float], list[str], Optional[str]]:
    """Note une action candidate : (note, raisons pour, raison d'attendre)."""
    if c.get("decision") != BUY:
        return None, [], "Son avis ne dit plus « Investir »"
    px, entry = c.get("price"), c.get("entry")
    if not px:
        return None, [], "Cours indisponible"
    if (c.get("weight") or 0) >= MAX_WEIGHT:
        return None, [], f"Pèse déjà {c['weight']:.0f} % de tes placements"
    ed = c.get("earn_days")
    if ed is not None and 0 <= ed <= EARN_WAIT_DAYS:
        return None, [], "Résultats aujourd'hui : on achète après la publication" if ed == 0 else \
            f"Résultats dans {ed} jour{'s' if ed > 1 else ''} : on achète après la publication"
    if c.get("bad_news"):
        return None, [], "Mauvaise nouvelle cette semaine"
    why = [f"Avis Investir, note {c.get('score') or 0:.0f} sur 100"]
    s, strict = float(c.get("score") or 0), bool(md.get("strict"))
    gap, month = c.get("gap"), c.get("month")
    if month is not None and month > (12 if strict else 20):
        return None, [], f"A pris {month:.0f} % en un mois : on évite d'acheter au plus haut"
    if gap is not None and gap > (15 if strict else 25):
        return None, [], f"{gap:.0f} % au-dessus de sa moyenne 200 jours : trop étirée pour l'instant"
    if entry and px > entry * (1 + (0 if strict else ABOVE_ZONE)):
        return None, [], f"Au-dessus du prix visé ({_money(entry)} au plus) : on attend un repli"
    if gap is None and strict:
        return None, [], "Historique de cours indisponible, et le marché demande de la prudence"
    if gap is not None:
        s += 6 if gap <= 5 else 0
        why.append(f"{gap:.0f} % au-dessus de sa moyenne 200 jours" if gap > 5 else "Cours proche de sa moyenne 200 jours" if gap >= -5
                   else f"{abs(gap):.0f} % sous sa moyenne 200 jours")
    if c.get("dip"):
        s += 3
        why.append("En repli récent")
    if c.get("good_news"):
        s += min(4, c["good_news"])
        why.append("Actualités récentes plutôt bonnes")
    if c.get("upside"):
        why.append(f"Objectif moyen des analystes : {c['upside']:+.0f} %")
    if ed is not None and ed <= 21:
        why.append(f"Résultats dans {ed} jours")
    if c.get("pea"):
        s += 2                                              # à qualité égale, le PEA (moins d'impôt) passe devant
    return s, why, None


def _qty(amount: float, px: float, where: str, f: dict) -> tuple[float, float]:
    """(quantité, montant hors frais) achetables avec cet argent, frais compris."""
    room = amount - fee(where, amount, f)
    if room <= 0 or not px:
        return 0, 0.0
    if where == "cto" and f["cto_fractions"]:
        return round(room / px, 4), round(room, 2)
    q = int(room // px)
    return q, round(q * px, 2)


def plan(deposit: float, cash: float, core: dict, cands: list[dict], md: dict, f: dict, pea: bool = True, cto: bool = True) -> dict:
    """Les achats du mois. `cash` : espèces qui attendent déjà sur le compte principal (PEA s'il existe, sinon compte-titres)."""
    main = "pea" if pea else "cto"
    orders: list[dict] = []
    left = {"pea": 0.0, "cto": 0.0}

    def order(kind, where, c, q, amount, why):
        orders.append({"kind": kind, "where": where, "ticker": c["ticker"], "name": c.get("name") or c["ticker"], "qty": q, "price": c["price"],
                       "amount": amount, "fee": fee(where, amount, f), "why": why})
        return amount + orders[-1]["fee"]

    to_core, to_sat = core["to_core"], core["to_sat"]
    left[main] = to_core
    q, amount = _qty(to_core, core.get("price") or 0, main, f)
    if q:
        left[main] = to_core - order("core", main, core, q, amount, ["Sa part est sous ta cible : tout y va ce mois-ci" if deposit and not to_sat
                                                                   else "L'ETF s'achète chaque mois, quel que soit le marché"])
    ranked, waits = [], []
    for c in cands:
        s, why, wait = judge(c, md)
        if wait:
            waits.append({"ticker": c["ticker"], "name": c.get("name") or c["ticker"], "why": wait, "detail": c.get("bad_news") if wait.startswith("Mauvaise") else None})
        else:
            ranked.append((s, c, why))
    ranked.sort(key=lambda r: (-r[0], r[1]["ticker"]))
    pool, chosen, reserve = round(to_sat + cash, 2), False, None
    for _s, c, why in ranked[:6] if to_sat > 0 else ():
        where = "pea" if pea and c.get("pea") else "cto"
        if where == "cto" and not cto:
            continue
        money = pool if where == main else to_sat               # vers l'autre compte, seul l'argent du mois part
        q, amount = _qty(money, c["price"], where, f)
        if q and fee(where, amount, f) <= amount * MAX_FEE_PCT / 100:
            spent = order("sat", where, c, q, amount, why)
            pool = pool - spent if where == main else cash
            left["cto"] += 0 if where == main else to_sat - spent
            chosen, reserve = True, None
            break
        if reserve is None:
            whole = where == "pea" or not f["cto_fractions"]
            need = c["price"] if whole else 0.0
            need = max(need, f[f"{where}_min"] / MAX_FEE_PCT * 100)
            reserve = {"ticker": c["ticker"], "name": c.get("name") or c["ticker"], "where": where, "whole": whole,
                       "missing": round(max(1.0, need + fee(where, need, f) - money), 2)}
    note = None
    if not chosen and to_sat > 0 and cash >= 2 * to_sat:        # troisième mois d'attente : tout part sur le cœur
        q, amount = _qty(pool, core.get("price") or 0, main, f)
        if q:
            pool -= order("core", main, core, q, amount, ["Trois mois sans action qui convienne : l'argent en attente passe sur l'ETF"])
    left[main] += max(0.0, pool)
    after = round(max(0.0, left["pea"]) + max(0.0, left["cto"]), 2)
    if not chosen and to_sat > 0 and pool >= 1:
        note = "Aucune action ne convient ce mois-ci : leur part attend en espèces. Si rien ne se présente en trois mois, elle part sur l'ETF."
    elif after >= 1 and not orders and core.get("price"):
        note = f"{core.get('name') or core['ticker']} coûte {_money(core['price'])} la part : l'argent du mois attend en espèces et s'ajoute au prochain versement."
    elif after >= 1:
        note = "Le reste attend en espèces et s'ajoute au prochain versement."
    other = round(to_sat, 2) if pea and any(o["where"] == "cto" for o in orders) else 0.0
    return {"orders": orders, "waits": waits[:8], "reserve": reserve, "note": note, "cash_after": after,
            "total": round(sum(o["amount"] + o["fee"] for o in orders), 2), "main": main, "transfers": {"main": round(deposit - other, 2), "cto": other}}


class BuyPlan:
    def __init__(self, db, accounts, analyse, ideas, month_plan, workspace, fear=None, news=None):
        self.db, self.acc, self.ana, self.ideas, self.plan, self.ws = db, accounts, analyse, ideas, month_plan, workspace
        self.fear, self.news = fear, news                       # indice de peur des actions ; ton de l'actualité d'une société

    # --- réglages --------------------------------------------------------------------------------------
    def _wallets(self, accs: list[dict], s: dict) -> tuple[Optional[dict], Optional[dict]]:
        """Le PEA et le compte-titres : ceux choisis, sinon reconnus à leur nom."""
        stock = [a for a in accs if a["type"] == "bourse"]
        by = {a["id"]: a for a in stock}
        pea = by.get(s.get("pea")) or (next((a for a in stock if PEA.search(a["name"])), None) if self.ws.profile()["country"] == "FR" else None)
        cto = by.get(s.get("cto")) or next((a for a in stock if a is not pea and not PEA.search(a["name"])), None)
        return pea, cto

    def settings(self) -> dict:
        s = self.db.kv_get(KEY, None) or {}
        return {"core": s.get("core") or "", "core_pct": s.get("core_pct", CORE_PCT), "fees": fees_of(s.get("fees")), "pea": s.get("pea"), "cto": s.get("cto")}

    @atomic
    def save(self, body: dict) -> dict:
        s = self.db.kv_get(KEY, None) or {}
        if "core" in body:
            s["core"] = clean(body["core"]) if str(body["core"] or "").strip() else ""
        if "core_pct" in body:
            v = _amount(body["core_pct"])
            if not 0 <= v <= 100:
                raise ValueError("La part de l'ETF va de 0 à 100 %.")
            s["core_pct"] = v
        if isinstance(body.get("fees"), dict):
            s["fees"] = fees_of({**(s.get("fees") or {}), **body["fees"]})
        self.db.kv_set(KEY, s)
        return s

    # --- le plan -----------------------------------------------------------------------------------------
    def _core(self, lines: list[dict], s: dict, country: str) -> str:
        if s["core"]:
            return s["core"]
        held = [x for x in lines if is_core(x, "")]
        return held[0]["ticker"] if held else CORES.get(country, CORE_DEFAULT)

    def share(self) -> Optional[dict]:
        """La part d'ETF Monde de l'enveloppe principale, et celle que vise le plan d'achat."""
        s, accs = self.settings(), self.acc.list()
        pea, cto = self._wallets(accs, s)
        lines = self.ana.held([x for x in (pea or cto,) if x])
        core = self._core(lines, s, self.ws.profile()["country"])
        total, mine = sum(x["value"] for x in lines), sum(x["value"] for x in lines if is_core(x, core))
        return {"pct": round(mine / total * 100, 1), "target": s["core_pct"]} if total > 0 and mine > 0 else None

    def month_amount(self) -> tuple[float, Optional[str]]:
        """Ce que le plan du mois envoie en bourse, et le mois concerné."""
        p = self.plan.compute()
        ids = {a["id"] for a in self.acc.list() if a["type"] == "bourse"}
        return round(sum(x["amount"] for x in p["steps"] if x["kind"] == "placement" and x["account"] in ids), 2), p["month"]

    def _candidates(self, core: str, weights: dict, home: str) -> list[dict]:
        out, today = [], dt.date.today()
        for r in self.ideas.rows():
            t = r["ticker"]
            a = self.ana._cached(t) if r["decision"] == BUY and t.upper() != core.upper() else None
            if not a:
                continue
            try:
                k = self.ana.src.convert(1.0, a.get("currency") or home, home)
            except SourceError:
                continue
            fig, nxt = a.get("figures") or {}, ((a.get("events") or {}).get("next") or {}).get("date")
            out.append({"ticker": t, "name": r["name"], "decision": a.get("decision"), "score": a.get("score"), "price": a["price"] * k if a.get("price") else None,
                        "entry": a["entry_price"] * k if a.get("entry_price") else None, "dip": (a.get("dip") or {}).get("cause") == "peur",
                        "upside": a.get("target_upside_pct"), "gap": fig.get("trend_gap_pct"), "month": fig.get("month_pct"),
                        "earn_days": (dt.date.fromisoformat(nxt) - today).days if nxt else None, "weight": weights.get(t.upper()),
                        "pea": pea_ok(t, a.get("country"))})
        return out

    def _read_news(self, cands: list[dict], md: dict, top: int = 6) -> None:
        """Actualité de la semaine, seulement pour les mieux placées : c'est parmi elles que le plan choisit."""
        if not self.news:
            return
        ranked = sorted(((s, c) for c in cands if (s := judge(c, md)[0]) is not None), key=lambda x: (-x[0], x[1]["ticker"]))[:top]
        if ranked:
            with ThreadPoolExecutor(top) as ex:
                for (_s, c), t in zip(ranked, ex.map(lambda x: self.news(x[1]["ticker"], x[1]["name"]), ranked)):
                    c["good_news"], c["bad_news"] = t.get("good"), t.get("bad")

    def state(self, amount=None) -> dict:
        s, p = self.settings(), self.ws.profile()
        home, accs = p["currency"], self.acc.list()
        month = None
        planned, month = self.month_amount()
        deposit = planned if amount in (None, "") else _amount(amount)
        if deposit < 0:
            raise ValueError("Le montant doit être positif.")
        pea, cto = self._wallets(accs, s)
        main = pea or cto
        lines = self.ana.held([main] if main else [])
        total = sum(x["value"] for x in self.ana.held(accs))
        weights = {x["ticker"].upper(): x["value"] / total * 100 for x in self.ana.held(accs)} if total else {}
        ticker = self._core(lines, s, p["country"])
        core_v = sum(x["value"] for x in lines if is_core(x, ticker))
        sat_v = sum(x["value"] for x in lines) - core_v
        cash = sum(x["value"] or 0 for x in ((main or {}).get("auto") or {}).get("lines") or [] if x.get("kind") == "devise")
        to_core, to_sat = split(deposit, core_v, sat_v, s["core_pct"])
        try:
            q = self.ana.src.quote(ticker)
            core = {"ticker": ticker, "name": next((x["name"] for x in lines if x["ticker"] == ticker), None) or q["name"],
                    "price": self.ana.src.convert(q["price"], q["currency"], home)}
        except SourceError as e:
            core = {"ticker": ticker, "name": ticker, "price": None, "error": str(e)}
        fear = None
        if self.fear:
            try:
                fear = self.fear()
            except SourceError:
                pass
        md = mood(self.ana.regime(), fear)
        cands = self._candidates(ticker, weights, home)
        self._read_news(cands, md)
        inv = core_v + sat_v
        return {**plan(deposit, cash, {**core, "to_core": to_core, "to_sat": to_sat}, cands, md, s["fees"], pea=bool(pea) or not cto and p["country"] == "FR", cto=bool(cto) or not pea),
                "deposit": round(deposit, 2), "planned": planned, "month": month, "cash": round(cash, 2), "mood": md, "core": core, "to_core": to_core, "to_sat": to_sat,
                "core_pct_now": round(core_v / inv * 100, 1) if inv else None, "settings": {**s, "core": ticker, "core_name": core["name"]}, "candidates": len(cands),
                "ideas_at": self.ideas._saved().get("at"), "searching": self.ideas.job is not None,
                "names": {"pea": pea["name"] if pea else "PEA", "cto": cto["name"] if cto else "Compte-titres"}, "has": {"pea": bool(pea), "cto": bool(cto)}}
