"""Données d'une société depuis Yahoo Finance, sans bibliothèque : comptes annuels, cours, avis d'analystes.

Gratuit et non officiel : le format peut changer sans préavis. Chaque bloc est facultatif ; ce qui manque est
simplement absent de l'analyse. Les appels passent par la source « yahoo » (activée, mise en cache)."""
from __future__ import annotations

import datetime as dt
import http.cookiejar
import json
import time
import urllib.parse
import urllib.request
from typing import Optional

from ..sources import Https, SourceError, Unreachable
from .models import Fundamentals, MarketData, Prices, YearData

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"
TS = "https://query1.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/"
QS = "https://query2.finance.yahoo.com/v10/finance/quoteSummary/"
CHART = "https://query1.finance.yahoo.com/v8/finance/chart/"
SPARK = "https://query1.finance.yahoo.com/v8/finance/spark?symbols="
MODULES = ("price,assetProfile,financialData,defaultKeyStatistics,earningsTrend,earningsHistory,"
           "recommendationTrend,upgradeDowngradeHistory,calendarEvents,summaryDetail,fundProfile")

# Nos champs → noms des séries annuelles de Yahoo (le premier trouvé gagne)
ROWS = {
    "revenue": ["TotalRevenue", "OperatingRevenue"],
    "gross_profit": ["GrossProfit"],
    "operating_income": ["OperatingIncome"],
    "ebit": ["EBIT"],
    "net_income": ["NetIncome", "NetIncomeCommonStockholders"],
    "interest_expense": ["InterestExpense"],
    "pretax_income": ["PretaxIncome"],
    "tax_provision": ["TaxProvision"],
    "total_assets": ["TotalAssets"],
    "current_liabilities": ["CurrentLiabilities"],
    "total_debt": ["TotalDebt"],
    "cash": ["CashCashEquivalentsAndShortTermInvestments", "CashAndCashEquivalents"],
    "equity": ["StockholdersEquity", "CommonStockEquity"],
    "invested_capital": ["InvestedCapital"],
    "fcf": ["FreeCashFlow"],
    "capex": ["CapitalExpenditure"],
    "da": ["DepreciationAndAmortization", "DepreciationAmortizationDepletion"],
}


def _raw(v):
    if isinstance(v, dict):
        v = v.get("raw")
    try:
        f = float(v)
        return None if f != f else f
    except (TypeError, ValueError):
        return None


def _cur(code: Optional[str]) -> tuple[str, float]:
    """Yahoo cote certaines places en sous-unités (pence) : on ramène à l'unité principale."""
    if not code:
        return "USD", 1.0
    if code == "GBp":
        return "GBP", 0.01
    if code == "ILA":
        return "ILS", 0.01
    return code.upper(), 1.0


class Yahoo:
    """`get(url)` renvoie du JSON ; remplaçable dans les tests. Le jeton (« crumb ») de Yahoo est demandé au besoin."""

    def __init__(self, sources, get=None):
        self.src = sources
        self._get = get
        self._jar = http.cookiejar.CookieJar()
        self._op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self._jar), Https())
        self._crumb: Optional[str] = None
        self._crumb_at = 0.0

    # --- réseau -------------------------------------------------------------------------------------
    def _open(self, url: str) -> bytes:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json,text/plain,*/*"})
        try:
            with self._op.open(req, timeout=15) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 429:
                raise Unreachable("Yahoo reçoit trop de demandes. Réessaie dans quelques minutes.")
            raise SourceError(f"Yahoo a répondu {e.code}.")
        except (urllib.error.URLError, TimeoutError, OSError):
            raise Unreachable("Yahoo est injoignable. Réessaie plus tard.")

    def _fetch(self, url: str):
        if self._get:
            return self._get(url)
        return json.loads(self._open(url).decode("utf-8"))

    def _crumb_get(self) -> str:
        if self._crumb and time.time() - self._crumb_at < 3600:
            return self._crumb
        try:
            self._open("https://fc.yahoo.com")
        except SourceError:
            pass                                   # la page répond 404 mais pose le cookie
        self._crumb = self._open("https://query1.finance.yahoo.com/v1/test/getcrumb").decode().strip()
        self._crumb_at = time.time()
        return self._crumb

    def _call(self, url: str, cache_s: float, crumb: bool = False):
        if not self.src.installed("yahoo"):
            raise SourceError("La source Yahoo Finance est désactivée.")
        hit = self.src.db.cache_get("an:" + url, cache_s)
        if hit is not None:
            return hit

        def signed() -> str:
            return url + ("&" if "?" in url else "?") + "crumb=" + urllib.parse.quote(self._crumb_get()) if crumb and not self._get else url

        def read():
            try:
                return self._fetch(signed())
            except Unreachable:
                raise
            except SourceError:
                if not crumb or self._get:
                    raise
                self._crumb = None                 # jeton périmé : un seul nouvel essai
                return self._fetch(signed())
        data = self.src.ask(url, read)
        self.src.db.cache_set("an:" + url, data)
        return data

    # --- blocs --------------------------------------------------------------------------------------
    def summary(self, ticker: str) -> dict:
        try:
            d = self._call(QS + urllib.parse.quote(ticker) + "?modules=" + MODULES, 6 * 3600, crumb=True)
        except SourceError as e:
            if "404" in str(e):
                raise SourceError(f"Aucune action ni aucun fonds ne porte le symbole {ticker}. Cherche-le par son nom.")
            raise
        res = ((d or {}).get("quoteSummary") or {}).get("result") or []
        if not res:
            raise SourceError(f"Aucune donnée Yahoo pour {ticker}.")
        return res[0]

    def years(self, ticker: str) -> list[YearData]:
        types = ",".join("annual" + n for names in ROWS.values() for n in names)
        now = int(time.time()) // 86400 * 86400                       # la même demande toute la journée : une seule lecture
        d = self._call(f"{TS}{urllib.parse.quote(ticker)}?type={types}&period1={now - 7 * 366 * 86400}&period2={now}", 24 * 3600)
        by: dict[str, dict[str, float]] = {}
        for s in ((d or {}).get("timeseries") or {}).get("result") or []:
            name = ((s.get("meta") or {}).get("type") or [""])[0]
            for pt in s.get(name) or []:
                if not pt or not pt.get("asOfDate"):
                    continue
                v = _raw(pt.get("reportedValue"))
                if v is not None:
                    by.setdefault(pt["asOfDate"][:7], {})[name[6:]] = v
        out = []
        for ym in sorted(by, reverse=True):
            row, y = by[ym], YearData(year=ym)
            for attr, names in ROWS.items():
                setattr(y, attr, next((row[n] for n in names if n in row), None))
            if y.revenue is None and y.total_assets is None:
                continue
            out.append(y)
        return out[:5]

    def prices(self, ticker: str, rng: str = "2y", scale: Optional[float] = 1.0, age: float = 6 * 3600) -> Prices:
        """Cours de chaque séance. `scale` vide : ramenés à l'unité de la devise. `age` : ancienneté acceptée, en secondes."""
        d = self._call(f"{CHART}{urllib.parse.quote(ticker)}?range={rng}&interval=1d", age)
        r = (((d or {}).get("chart") or {}).get("result") or [None])[0] or {}
        meta = r.get("meta") or {}
        scale = _cur(meta.get("currency"))[1] if scale is None else scale
        q = ((r.get("indicators") or {}).get("quote") or [{}])[0]
        adj = ((r.get("indicators") or {}).get("adjclose") or [{}])[0].get("adjclose")
        out = Prices(kind=meta.get("instrumentType") or "")
        for i, t in enumerate(r.get("timestamp") or []):
            c, h, lo = (q.get("close") or [])[i:i + 1], (q.get("high") or [])[i:i + 1], (q.get("low") or [])[i:i + 1]
            c, h, lo = (c or [None])[0], (h or [None])[0], (lo or [None])[0]
            if c is None or h is None or lo is None:
                continue
            k = (adj[i] / c) if adj and i < len(adj) and adj[i] and c else 1.0
            out.dates.append(dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%d"))
            out.close.append(c * k * scale)
            out.high.append(h * k * scale)
            out.low.append(lo * k * scale)
        return out

    def weekly(self, tickers: list[str]) -> dict[str, list[float]]:
        """Clôtures hebdomadaires d'un an, par paquets de 20 titres (la limite de Yahoo). Un titre inconnu est simplement absent."""
        if not self.src.installed("yahoo"):
            raise SourceError("La source Yahoo Finance est désactivée.")
        url = SPARK + urllib.parse.quote(",".join(tickers[:20])) + "&range=1y&interval=1wk"
        d = self.src.ask(url, lambda: self._fetch(url))
        return {t: [c for c in (v or {}).get("close") or [] if c] for t, v in (d or {}).items() if isinstance(v, dict)}

    def fx(self, base: str, quote: str) -> float:
        """Combien de `quote` pour 1 `base`."""
        if base == quote:
            return 1.0
        for sym, inv in ((f"{base}{quote}=X", False), (f"{quote}{base}=X", True)):
            try:
                p = self.prices(sym, "5d")
                if p.close:
                    return 1 / p.close[-1] if inv else p.close[-1]
            except SourceError:
                continue
        raise SourceError(f"Taux de change {base}/{quote} indisponible.")

    # --- tout charger -------------------------------------------------------------------------------
    def load(self, ticker: str, benchmark: str) -> tuple[MarketData, dict]:
        s = self.summary(ticker)
        pr, prof, fd = s.get("price") or {}, s.get("assetProfile") or {}, s.get("financialData") or {}
        fund = pr.get("quoteType") in ("ETF", "MUTUALFUND", "CRYPTOCURRENCY", "INDEX")
        quote_code, scale = _cur(pr.get("currency"))
        fin_code, _ = _cur(fd.get("financialCurrency") or pr.get("currency"))
        prices = self.prices(ticker, "2y", scale)
        price = _raw(pr.get("regularMarketPrice"))
        price = price * scale if price is not None else (prices.close[-1] if prices.close else None)
        cap = _raw(pr.get("marketCap"))
        if cap is not None and quote_code != fin_code:
            cap *= self.fx(quote_code, fin_code)
        f = Fundamentals(ticker=ticker, name=pr.get("longName") or pr.get("shortName") or ticker,
                         currency=fin_code, quote_currency=quote_code, sector=prof.get("sector") or "",
                         industry=prof.get("industry") or "", country=prof.get("country") or "",
                         price=price, market_cap=cap, years=[] if fund else self.years(ticker))
        try:
            bench = self.prices(benchmark, "2y")
        except SourceError:
            bench = Prices()
        earn = []
        for e in ((s.get("calendarEvents") or {}).get("earnings") or {}).get("earningsDate") or []:
            v = _raw(e)
            if v:
                earn.append(dt.datetime.fromtimestamp(v, dt.timezone.utc).strftime("%Y-%m-%d"))
        for e in (s.get("earningsHistory") or {}).get("history") or []:
            v = _raw(e.get("quarter"))
            if v:
                earn.append(dt.datetime.fromtimestamp(v, dt.timezone.utc).strftime("%Y-%m-%d"))
        md = MarketData(fundamentals=f, prices=prices, benchmark=bench, fin_to_usd=self.fx(fin_code, "USD"),
                        quote_to_eur=self.fx(quote_code, "EUR"), earnings_dates=sorted(set(earn)),
                        as_of=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))
        prev = _raw(pr.get("regularMarketPreviousClose"))
        return md, {**pro_data(s, price), "quote_type": pr.get("quoteType") or "EQUITY", "prev": prev * scale if prev else None}


def dividend(s: dict, price: Optional[float]) -> dict:
    """Dividende d'un an, rendement, détachement et versement. Le montant suit le rendement : Yahoo mélange parfois livres et pence."""
    sd, cal = s.get("summaryDetail") or {}, s.get("calendarEvents") or {}
    out: dict = {"pe": _raw(sd.get("trailingPE"))}
    rate, share = _raw(sd.get("dividendRate")), _raw(sd.get("dividendYield"))
    if share and price:
        out["dividend"] = rate if rate and abs(rate / price / share - 1) < 0.1 else round(share * price, 2)
        out["dividend_pct"] = share * 100
        for k, v in (("ex_dividend", cal.get("exDividendDate") or sd.get("exDividendDate")), ("dividend_date", cal.get("dividendDate"))):
            v = _raw(v)
            if v:
                out[k] = dt.datetime.fromtimestamp(v, dt.timezone.utc).strftime("%Y-%m-%d")
    return out


def pro_data(s: dict, price: Optional[float], today: Optional[dt.date] = None) -> dict:
    """Avis des analystes et chiffres de marché, à partir du résumé Yahoo (chaque bloc est facultatif)."""
    today = today or dt.date.today()
    fd, ks = s.get("financialData") or {}, s.get("defaultKeyStatistics") or {}
    out: dict = {"forward_pe": _raw(ks.get("forwardPE")) or _raw((s.get("summaryDetail") or {}).get("forwardPE")),
                 "short_pct": _raw(ks.get("shortPercentOfFloat")), "analysts": _raw(fd.get("numberOfAnalystOpinions"))}
    out["fees"] = _raw(((s.get("fundProfile") or {}).get("feesExpensesInvestment") or {}).get("annualReportExpenseRatio"))
    target = _raw(fd.get("targetMeanPrice"))
    if target and price:
        out["target_upside_pct"] = (target / price - 1) * 100
    out.update(dividend(s, price))
    nxt = [d for d in (_raw(e) for e in ((s.get("calendarEvents") or {}).get("earnings") or {}).get("earningsDate") or []) if d]
    if nxt:
        days = (dt.datetime.fromtimestamp(min(nxt), dt.timezone.utc).date() - today).days
        out["days_to_earnings"] = days if days >= 0 else None
    trend = {t.get("period"): t for t in (s.get("earningsTrend") or {}).get("trend") or []}
    t0, t1 = trend.get("0y") or {}, trend.get("+1y") or {}
    e0, e1 = _raw((t0.get("epsTrend") or {}).get("current")), _raw((t1.get("epsTrend") or {}).get("current"))
    if e0 and e1 is not None and e0 > 0:
        out["growth_next_pct"] = (e1 / e0 - 1) * 100
    up = down = 0
    for per, t in (("0y", t0), ("1y", t1)):
        et = t.get("epsTrend") or {}
        cur, d30, d90 = (_raw(et.get(k)) for k in ("current", "30daysAgo", "90daysAgo"))
        if cur is not None and d30 and d30 > 0:
            out[f"eps_chg_30d_{per}"] = (cur / d30 - 1) * 100
        if cur is not None and d90 and d90 > 0:
            out[f"eps_chg_90d_{per}"] = (cur / d90 - 1) * 100
        rv = t.get("epsRevisions") or {}
        up += int(_raw(rv.get("upLast30days")) or 0)
        down += int(_raw(rv.get("downLast30days")) or 0)
    if up + down:
        out.update(rev_up_30d=up, rev_down_30d=down, rev_net_30d=(up - down) / (up + down))
    sp = [x * 100 for x in (_raw(h.get("surprisePercent")) for h in ((s.get("earningsHistory") or {}).get("history") or [])[-2:]) if x is not None]
    if sp:
        out["surprise_last_pct"], out["surprise_avg_pct"] = sp[-1], sum(sp) / len(sp)
    rt = (s.get("recommendationTrend") or {}).get("trend") or []

    def bull(r):
        tot = sum(_raw(r.get(k)) or 0 for k in ("strongBuy", "buy", "hold", "sell", "strongSell"))
        return ((_raw(r.get("strongBuy")) or 0) + (_raw(r.get("buy")) or 0)) / tot if tot else None
    if rt:
        now = bull(rt[0])
        if now is not None:
            out["bull_share"] = now
            if len(rt) > 1 and bull(rt[1]) is not None:
                out["bull_share_chg"] = now - bull(rt[1])
    cutoff = time.time() - 30 * 86400
    hist = [h for h in (s.get("upgradeDowngradeHistory") or {}).get("history") or [] if (_raw(h.get("epochGradeDate")) or 0) >= cutoff]
    if hist:
        act = [str(h.get("action") or "").lower() for h in hist]
        pta = [str(h.get("priceTargetAction") or "").lower() for h in hist]
        ups, downs, raises, lowers = act.count("up"), act.count("down"), pta.count("raises"), pta.count("lowers")
        out["bank_actions_30d"] = {"upgrades": ups, "downgrades": downs, "target_raises": raises, "target_cuts": lowers,
                                   "firms": [str(h.get("firm") or "") for h in hist[:4]]}
        tot = 2 * (ups + downs) + raises + lowers
        if tot:
            out["bank_net"] = (2 * (ups - downs) + (raises - lowers)) / tot
    return {k: v for k, v in out.items() if v is not None}
