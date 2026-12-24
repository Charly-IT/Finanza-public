"""Analyse d'actions : avis Investir / Attendre / Ne pas investir, liste de suivi, cours, et comparaison de tes
placements à un ETF Monde. Finanza conseille et calcule : il ne passe aucun ordre."""
from __future__ import annotations

import datetime as dt
import re
from typing import Optional

from ..db import atomic
from ..sources import SourceError
from . import avis as av
from . import perf
from .fees import trade_costs
from .events import earnings_window
from .fonds import judge_fund
from .quality import grade
from .regime import market_regime
from .yahoo import Yahoo

TICKER_RE = re.compile(r"[A-Z0-9.^=\-]{1,20}")
BENCH = "URTH"            # ETF MSCI World coté en dollars : le marché mondial, pour le contexte et la comparaison
WORLD_EUR = "IWDA.AS"     # le même indice, en euros : la comparaison de tes placements
AVIS_TTL = 6 * 3600
MAX_WATCH = 60
MAX_FLOWS = 600
RANGES = {"1j": ("1d", "5m"), "7j": ("7d", "1h"), "1m": ("1mo", "1d"), "3m": ("3mo", "1d"), "6m": ("6mo", "1d"), "1a": ("1y", "1d"), "5a": ("5y", "1wk"), "max": ("max", "1mo")}


def clean(ticker: str) -> str:
    t = str(ticker or "").strip().upper()
    if not TICKER_RE.fullmatch(t):
        raise ValueError("Symbole invalide (exemples : AAPL, MC.PA, IWDA.AS).")
    return t


def _corr(a, b) -> Optional[float]:
    """Corrélation des variations hebdomadaires de deux titres, sur leurs séances communes."""
    pa, pb = dict(zip(a.dates, a.close)), dict(zip(b.dates, b.close))
    ds = sorted(pa.keys() & pb.keys())[::5]
    if len(ds) < 40:
        return None
    x = [pa[j] / pa[i] - 1 for i, j in zip(ds, ds[1:])]
    y = [pb[j] / pb[i] - 1 for i, j in zip(ds, ds[1:])]
    mx, my = sum(x) / len(x), sum(y) / len(y)
    sx, sy = sum((v - mx) ** 2 for v in x) ** 0.5, sum((v - my) ** 2 for v in y) ** 0.5
    return sum((v - mx) * (w - my) for v, w in zip(x, y)) / (sx * sy) if sx and sy else None


class Analyse:
    def __init__(self, db, sources, yahoo: Optional[Yahoo] = None):
        self.db, self.src = db, sources
        self.y = yahoo or Yahoo(sources)

    # --- avis ---------------------------------------------------------------------------------------
    def regime(self) -> dict:
        try:
            return market_regime(self.y.prices(BENCH, "2y").close)
        except (SourceError, ValueError, ZeroDivisionError):
            return {}

    def avis(self, ticker: str, refresh: bool = False) -> dict:
        t = clean(ticker)
        if not refresh:
            hit = self.db.cache_get(f"avis:{t}", AVIS_TTL)
            if hit:
                return {**hit, "followed": self.followed(t)}
        md, pro = self.y.load(t, BENCH)
        f = md.fundamentals
        if not len(md.prices):
            raise SourceError(f"Aucun cours trouvé pour {t}.")
        try:
            p5, b5 = self.y.prices(t, "5y"), self.y.prices(BENCH, "5y")
        except SourceError:
            p5, b5 = md.prices, md.benchmark
        if not len(p5):
            p5 = md.prices
        if pro.get("days_to_earnings") is None:
            nxt = (earnings_window(md.earnings_dates) or {}).get("next") or {}
            if nxt.get("days") is not None:
                pro["days_to_earnings"] = nxt["days"]
        quality = {"grade": grade(f)}
        reg = market_regime(md.benchmark.close) if len(md.benchmark) else {}
        qt = pro.get("quote_type") or "EQUITY"
        if qt in ("ETF", "MUTUALFUND", "CRYPTOCURRENCY", "INDEX"):
            out = judge_fund(qt, f.name or t, p5, b5, pro.get("fees"), reg)
            quality = {}
        else:
            out = av.judge(f, p5, b5, quality, pro, ctx={"regime": reg}, fin_to_usd=md.fin_to_usd)
        close = md.prices.close
        prev = close[-2] if len(close) > 1 else None
        ma200 = sum(close[-200:]) / 200 if len(close) >= 200 else None
        y0 = f.years[0] if f.years else None
        out.update({
            "ticker": t, "name": f.name or t, "quote_type": qt, "sector": f.sector, "industry": f.industry, "country": f.country,
            "currency": f.quote_currency, "price": f.price, "change_pct": round((close[-1] / prev - 1) * 100, 2) if prev else None,
            "market_cap": f.market_cap, "financial_currency": f.currency,
            "figures": {
                "forward_pe": pro.get("forward_pe"), "target_upside_pct": pro.get("target_upside_pct"),
                "growth_next_pct": pro.get("growth_next_pct"), "analysts": pro.get("analysts"),
                "operating_margin_pct": round(y0.operating_income / y0.revenue * 100, 1) if y0 and y0.revenue and y0.operating_income is not None else None,
                "revenue": y0.revenue if y0 else None, "net_income": y0.net_income if y0 else None,
                "high_52w": max(md.prices.high[-252:]) if md.prices.high else None,
                "low_52w": min(md.prices.low[-252:]) if md.prices.low else None,
                "month_pct": round((close[-1] / close[-22] - 1) * 100, 1) if len(close) >= 22 and close[-22] else None,
                "trend_gap_pct": round((close[-1] / ma200 - 1) * 100, 1) if ma200 else None,        # écart à la moyenne 200 jours
                "quality": quality.get("grade"), "fees_pct": round(pro["fees"] * 100, 2) if pro.get("fees") is not None else None,
                "cagr_pct": round(out["cagr"] * 100, 1) if out.get("cagr") is not None else None, "cagr_years": out.get("cagr_years"),
                "volatility_pct": round(out["volatility"] * 100, 0) if out.get("volatility") is not None else None,
                "drawdown_pct": round(out["drawdown"] * 100, 0) if out.get("drawdown") is not None else None,
            },
            "consensus": {k: pro.get(k) for k in ("bull_share", "bull_share_chg", "rev_up_30d", "rev_down_30d", "eps_chg_90d_1y",
                                                  "surprise_avg_pct", "bank_actions_30d", "analysts", "target_upside_pct")},
            "events": earnings_window(md.earnings_dates), "regime": reg,
            "computed_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        })
        self.db.cache_set(f"avis:{t}", out)
        return {**out, "followed": self.followed(t)}

    def _cached(self, ticker: str) -> Optional[dict]:
        return self.db.cache_get(f"avis:{ticker}", 7 * 86400)

    def brief(self, ticker: str) -> Optional[dict]:
        a = self._cached(ticker)
        return {k: a.get(k) for k in ("decision", "score", "headline", "points", "pepite")} if a else None

    # --- cours --------------------------------------------------------------------------------------
    def chart(self, ticker: str, rng: str = "1a") -> dict:
        t = clean(ticker)
        r, iv = RANGES.get(rng, RANGES["1a"])
        import urllib.parse
        d = self.y._call(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(t)}?range={r}&interval={iv}",
                         {"1j": 300, "7j": 900, "1m": 900}.get(rng, 6 * 3600))
        res = (((d or {}).get("chart") or {}).get("result") or [None])[0] or {}
        q = ((res.get("indicators") or {}).get("quote") or [{}])[0]
        meta = res.get("meta") or {}
        k = 0.01 if meta.get("currency") in ("GBp", "ILA") else 1.0
        pts = []
        for i, ts in enumerate(res.get("timestamp") or []):
            vals = [((q.get(n) or [None] * (i + 1))[i:i + 1] or [None])[0] for n in ("open", "high", "low", "close")]
            if vals[3] is None:
                continue
            o, h, lo, c = (v * k if v is not None else vals[3] * k for v in vals)
            pts.append({"t": dt.datetime.fromtimestamp(ts, dt.timezone.utc).isoformat()[:19], "o": o, "h": h, "l": lo, "c": c})
        return {"ticker": t, "range": rng, "currency": "GBP" if meta.get("currency") == "GBp" else meta.get("currency"), "points": pts}

    # --- et si j'achète ? ------------------------------------------------------------------------------
    def simulate(self, ticker: str, amount, accounts: list[dict], cur: str, tax: Optional[float] = None, account: str = "", spent: Optional[float] = None) -> dict:
        """Ce qu'un achat changerait : poids, concentration, frais, impôt à la revente, pire chute déjà vécue. Aucune prévision."""
        from ..accounts import _amount
        t, amount = clean(ticker), _amount(amount)
        if amount <= 0:
            raise ValueError("Le montant doit être positif.")
        q = self.src.quote(t)
        fx = self.src.convert(1.0, q["currency"], cur) if q["currency"] != cur else 1.0
        px = q["price"] * fx
        qty = round(amount / px, 4)
        buy, both = trade_costs(t, amount)
        lines: dict = {}
        for a in accounts:
            for x in (a.get("auto") or {}).get("lines") or []:
                if x.get("symbol") and x.get("value"):
                    r = lines.setdefault(x["symbol"], {"name": x.get("name") or x["symbol"], "value": 0.0})
                    r["value"] += x["value"]
        invested = sum(a["balance"] or 0 for a in accounts if a["group"] == "placements")
        wealth = sum((a["balance"] or 0) * (-1 if a["group"] == "dettes" else 1) for a in accounts)
        cash = sum(a["balance"] or 0 for a in accounts if a["type"] in ("courant", "livret"))
        have = (lines.get(t) or {}).get("value", 0.0)
        # l'argent vient des liquidités si elles suffisent : le patrimoine ne change pas, seule sa répartition change
        weight, before = (have + amount) / (invested + amount) * 100, have / invested * 100 if invested else 0.0
        p = self.y.prices(t, "10y").close
        top = worst = 0.0
        for c in p:
            top = max(top, c)
            worst = min(worst, c / top - 1)
        year = p[-252:] if len(p) > 30 else p
        rets = [b / a - 1 for a, b in zip(year, year[1:]) if a]
        m = sum(rets) / len(rets) if rets else 0
        vol = (sum((r - m) ** 2 for r in rets) / len(rets)) ** 0.5 * (252 ** 0.5) if rets else None
        alike = []
        mine = self.y.prices(t, "2y")
        for s, x in sorted(lines.items(), key=lambda kv: -kv[1]["value"])[:6]:
            if s == t:
                continue
            try:
                c = _corr(mine, self.y.prices(s, "2y"))
            except (SourceError, ValueError):
                continue
            if c is not None and c >= 0.75:
                alike.append({"symbol": s, "name": x["name"], "corr": round(c, 2)})
        warn = []
        try:
            broad = self.avis(t)
        except (SourceError, ValueError, KeyError, ZeroDivisionError):
            broad = {}
        fund = broad.get("quote_type") in ("ETF", "MUTUALFUND")
        if weight > (60 if fund else 10):
            warn.append(f"Cette ligne pèserait {weight:.0f} % de tes placements." + ("" if fund else " Au-delà de 10 %, un seul titre pèse lourd."))
        if amount > cash:
            warn.append("Le montant dépasse tes liquidités et tes livrets.")
        elif spent and cash - amount < 3 * spent:
            warn.append(f"Il te resterait {(cash - amount) / spent:.1f} mois de dépenses d'avance.".replace(".", ",", 1))
        if alike:
            warn.append("Son cours bouge presque comme " + ", ".join(x["name"] for x in alike[:2]) + " : la diversification progresse peu.")
        if both > 1:
            warn.append(f"Les frais d'un aller-retour coûteraient {both:.1f} % du montant.".replace(".", ",", 1))
        gain = amount * 0.10
        return {"ticker": t, "name": q["name"], "price": q["price"], "currency": q["currency"], "amount": round(amount, 2), "qty": qty, "fees": round(buy, 2),
                "round_trip_pct": round(both, 2), "weight": round(weight, 1), "weight_before": round(before, 1),
                "wealth_pct": round((have + amount) / wealth * 100, 1) if wealth > 0 else None, "cash_after": round(cash - amount, 2),
                "worst_pct": round(worst * 100, 0) if p else None, "worst_loss": round(-(have + amount) * worst, 0) if p else None,
                "volatility_pct": round(vol * 100, 0) if vol else None, "alike": alike, "warnings": warn, "tax_rate": tax,
                "net_if_10": round(gain * (1 - (tax or 0) / 100), 2), "avis": self.brief(t) if broad else None}

    # --- titres détenus -----------------------------------------------------------------------------
    @staticmethod
    def held(accounts: list[dict]) -> list[dict]:
        """Actions et fonds détenus, tous comptes confondus, du plus gros au plus petit."""
        out: dict = {}
        for a in accounts:
            for x in (a.get("auto") or {}).get("lines") or []:
                t = str(x.get("symbol") or "").upper()
                if x.get("kind") != "bourse" or not x.get("value") or not TICKER_RE.fullmatch(t):
                    continue
                r = out.setdefault(t, {"ticker": t, "name": x.get("name") or t, "value": 0.0, "cost": 0.0, "price": x.get("price"),
                                       "currency": x.get("currency"), "change_pct": x.get("change_pct"), "accounts": []})
                r["value"] += x["value"]
                r["cost"] = None if r["cost"] is None or x.get("cost") is None else r["cost"] + x["cost"]
                r["accounts"].append(a["name"])
        rows = sorted(out.values(), key=lambda r: -r["value"])
        for r in rows:
            r["value"] = round(r["value"], 2)
            r["gain"] = None if r["cost"] is None else round(r["value"] - r["cost"], 2)
            r["gain_pct"] = round(r["gain"] / r["cost"] * 100, 1) if r["cost"] else None
        return rows

    def _next(self, ticker: str) -> Optional[str]:
        """La date des prochains résultats, telle que lue avec le dernier avis."""
        return (((self._cached(ticker) or {}).get("events") or {}).get("next") or {}).get("date")

    def mine(self, accounts: list[dict], prices: bool = True) -> list[dict]:
        """Mes titres, avec la courbe du mois et l'avis de Finanza."""
        rows = self.held(accounts)[:MAX_WATCH]
        if not prices:
            return [{**r, "next_results": self._next(r["ticker"])} for r in rows]
        try:
            q = {x["symbol"]: x for x in self.src.quotes([r["ticker"] for r in rows])} if rows else {}
        except (SourceError, ValueError, KeyError):
            q = {}
        return [{**r, "spark": (q.get(r["ticker"]) or {}).get("spark"), "avis": self.brief(r["ticker"]), "next_results": self._next(r["ticker"])} for r in rows]

    # --- liste de suivi -----------------------------------------------------------------------------
    def _watch(self) -> list[dict]:
        return self.db.kv_get("suivi", None) or []

    def followed(self, t: str) -> bool:
        return any(w["ticker"] == t for w in self._watch())

    def watch_list(self, prices: bool = True) -> list[dict]:
        items = self._watch()
        quotes = {}
        if items and prices:
            try:
                quotes = {q["symbol"]: q for q in self.src.quotes([w["ticker"] for w in items])}
            except (SourceError, ValueError, KeyError):
                quotes = {}
        out = []
        for w in items:
            q = quotes.get(w["ticker"]) or {}
            out.append({**w, "price": q.get("price"), "currency": q.get("currency"), "change_pct": q.get("change_pct"),
                        "spark": q.get("spark"), "avis": self.brief(w["ticker"]),
                        "next_results": self._next(w["ticker"])})
        return out

    def watch_add(self, ticker: str, name: str = "") -> list[dict]:
        t = clean(ticker)
        with self.db.lock:
            items = [w for w in self._watch() if w["ticker"] != t]
            if len(items) >= MAX_WATCH:
                raise ValueError(f"La liste de suivi est limitée à {MAX_WATCH} actions.")
            items.append({"ticker": t, "name": str(name or t).strip()[:80] or t, "added": dt.date.today().isoformat()})
            self.db.kv_set("suivi", items)
        return self.watch_list()

    def watch_remove(self, ticker: str) -> list[dict]:
        t = clean(ticker)
        with self.db.lock:
            self.db.kv_set("suivi", [w for w in self._watch() if w["ticker"] != t])
        return self.watch_list()

    def watch_refresh(self, limit: int = 3, held: tuple = ()) -> int:
        """Tâche de fond : garde à jour l'avis des titres suivis ou détenus (quelques-uns par tour, pour ménager Yahoo)."""
        done = 0
        for t in dict.fromkeys([w["ticker"] for w in self._watch()] + list(held)):
            if done >= limit:
                break
            if self.db.cache_get(f"avis:{t}", AVIS_TTL) is None:
                try:
                    self.avis(t, refresh=True)
                except (SourceError, ValueError, KeyError, ZeroDivisionError):
                    pass
                done += 1
        return done

    # --- comparaison à un ETF Monde -----------------------------------------------------------------
    def _flows(self) -> dict:
        return self.db.kv_get("versements", None) or {}

    @atomic
    def flows_set(self, aid: str, body: dict) -> dict:
        d = str(body.get("date") or "")[:10]
        try:
            day = dt.date.fromisoformat(d)
        except ValueError:
            raise ValueError("Date invalide.")
        if day > dt.date.today():
            raise ValueError("La date est dans le futur.")
        try:
            amount = round(float(str(body.get("amount")).replace(",", ".").replace(" ", "")), 2)
        except (TypeError, ValueError):
            raise ValueError("Montant invalide.")
        if not amount or abs(amount) > 1e9:
            raise ValueError("Montant invalide.")
        fl = self._flows()
        lst = fl.setdefault(aid, [])
        if len(lst) >= MAX_FLOWS:
            raise ValueError("Trop de versements notés pour ce compte.")
        lst.append([d, amount])
        lst.sort()
        self.db.kv_set("versements", fl)
        return fl

    @atomic
    def flows_delete(self, aid: str, index: int) -> dict:
        fl = self._flows()
        lst = fl.get(aid) or []
        if 0 <= index < len(lst):
            lst.pop(index)
        fl[aid] = lst
        self.db.kv_set("versements", {k: v for k, v in fl.items() if v})
        return fl

    def compare(self, accounts: list[dict]) -> dict:
        """Même argent, mêmes dates : tes placements face à un ETF MSCI World acheté à chaque versement."""
        fl = self._flows()
        accs = [a for a in accounts if a.get("group") == "placements" and a.get("balance") is not None]
        rows, flows, value = [], [], 0.0
        for a in accs:
            mine = fl.get(a["id"]) or []
            rows.append({"id": a["id"], "name": a["name"], "type_label": a.get("type_label"), "balance": a["balance"],
                         "flows": [{"date": d, "amount": v} for d, v in mine]})
            if mine:
                flows += [(d, v) for d, v in mine]
                value += a["balance"]
        out = {"accounts": rows, "benchmark": "MSCI World (IWDA)", "ready": bool(flows)}
        if flows:
            first = min(d for d, _ in flows)
            years = max(1, dt.date.today().year - int(first[:4]) + 1)
            p = self.y.prices(WORLD_EUR, f"{min(years, 10)}y" if years <= 10 else "max")
            out.update(perf.compare(flows, value, {"dates": p.dates, "close": p.close}))
        return out
