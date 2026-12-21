"""Analyse d'actions : lecture des données Yahoo, avis, liste de suivi, comparaison à un ETF Monde (sans réseau)."""
import datetime as dt
import math

import pytest

from finanza.analyse import perf
from finanza.analyse.models import Fundamentals, MarketData, Prices, YearData
from finanza.analyse.service import Analyse, clean
from finanza.analyse.yahoo import Yahoo, pro_data
from finanza.db import Database
from finanza.sources import Sources


def _prices(n=600, start=100.0, step=0.0008):
    d0 = dt.date.today() - dt.timedelta(days=n)
    p = Prices()
    for i in range(n):
        c = start * math.exp(step * i) * (1 + 0.01 * math.sin(i / 7))
        p.dates.append((d0 + dt.timedelta(days=i)).isoformat())
        p.close.append(c); p.high.append(c * 1.01); p.low.append(c * 0.99)
    return p


class FakeYahoo:
    def __init__(self):
        self.loads = 0

    def load(self, t, bench):
        self.loads += 1
        years = [YearData(year=f"{2025 - i}-12", revenue=100e9 / (1.1 ** i), gross_profit=60e9 / (1.1 ** i), operating_income=30e9 / (1.1 ** i),
                          ebit=30e9 / (1.1 ** i), net_income=22e9 / (1.1 ** i), interest_expense=1e9, pretax_income=29e9, tax_provision=6e9,
                          total_assets=150e9, current_liabilities=30e9, total_debt=20e9, cash=40e9, equity=90e9, invested_capital=110e9,
                          fcf=24e9 / (1.1 ** i), capex=5e9, da=4e9) for i in range(4)]
        f = Fundamentals(ticker=t, name="Société Test", currency="EUR", quote_currency="EUR", sector="Technology",
                         price=_prices().close[-1], market_cap=300e9, years=years)
        return MarketData(fundamentals=f, prices=_prices(), benchmark=_prices(step=0.0004), fin_to_usd=1.1, quote_to_eur=1.0,
                          earnings_dates=[(dt.date.today() + dt.timedelta(days=40)).isoformat()]), \
            {"forward_pe": 18.0, "target_upside_pct": 15.0, "growth_next_pct": 10.0, "rev_up_30d": 8, "rev_down_30d": 1,
             "rev_net_30d": 0.78, "eps_chg_90d_1y": 3.0, "bull_share": 0.7, "analysts": 25}

    def prices(self, t, rng="2y", scale=1.0):
        return _prices(1200 if rng in ("5y", "max") else 600)


@pytest.fixture
def ana(tmp_path):
    db = Database(tmp_path / "t.db")
    src = Sources(db, get=lambda url, body=None: (_ for _ in ()).throw(AssertionError("réseau")))
    db.kv_set("sources", {"yahoo": {"installed": True}})
    return Analyse(db, src, FakeYahoo())


def test_symbole_controle():
    assert clean(" mc.pa ") == "MC.PA"
    with pytest.raises(ValueError):
        clean("AAPL; DROP")


def test_avis_complet_et_cache(ana):
    a = ana.avis("TEST")
    assert a["decision"] in ("Investir", "Attendre", "Ne pas investir", "Pas assez de données")
    assert len(a["pillars"]) == 3 and a["name"] == "Société Test"
    assert a["figures"]["operating_margin_pct"] == 30.0
    assert a["consensus"]["bull_share"] == 0.7 and a["followed"] is False
    ana.avis("TEST")
    assert ana.y.loads == 1                                     # deuxième lecture : depuis le cache
    ana.avis("TEST", refresh=True)
    assert ana.y.loads == 2


def test_liste_de_suivi(ana):
    ana.avis("TEST")
    ana.src.quotes = lambda syms: [{"symbol": s, "price": 10.0, "currency": "EUR", "change_pct": 1.2, "spark": [1, 2, 3]} for s in syms]
    L = ana.watch_add("test", "Société Test")
    assert L[0]["ticker"] == "TEST" and L[0]["price"] == 10.0 and L[0]["avis"]["decision"]
    assert ana.avis("TEST")["followed"] is True
    assert ana.watch_remove("TEST") == []


def test_versements_et_etf_monde(ana):
    d = (dt.date.today() - dt.timedelta(days=400)).isoformat()
    ana.flows_set("a1", {"date": d, "amount": "1 000"})
    with pytest.raises(ValueError):
        ana.flows_set("a1", {"date": "2999-01-01", "amount": 5})
    accs = [{"id": "a1", "name": "PEA", "group": "placements", "balance": 1300.0, "type_label": "PEA"},
            {"id": "a2", "name": "Courant", "group": "liquidites", "balance": 500.0}]
    c = ana.compare(accs)
    assert c["ready"] and c["invested"] == 1000 and c["value"] == 1300
    assert c["bench_value"] and c["diff"] == round(1300 - c["bench_value"], 2)
    assert [a["id"] for a in c["accounts"]] == ["a1"]
    ana.flows_delete("a1", 0)
    assert not ana.compare(accs)["ready"]


def test_xirr():
    today = dt.date(2026, 1, 1)
    r = perf.xirr([(dt.date(2025, 1, 1), 1000)], today, 1100)
    assert abs(r - 10.0) < 0.2


def test_lecture_resume_yahoo():
    now = dt.datetime.now(dt.timezone.utc).timestamp()
    s = {"financialData": {"targetMeanPrice": {"raw": 120}, "numberOfAnalystOpinions": {"raw": 20}},
         "defaultKeyStatistics": {"forwardPE": {"raw": 15.5}},
         "earningsTrend": {"trend": [
             {"period": "0y", "epsTrend": {"current": {"raw": 5.0}, "30daysAgo": {"raw": 4.9}, "90daysAgo": {"raw": 4.8}},
              "epsRevisions": {"upLast30days": {"raw": 3}, "downLast30days": {"raw": 1}}},
             {"period": "+1y", "epsTrend": {"current": {"raw": 5.5}, "30daysAgo": {"raw": 5.5}, "90daysAgo": {"raw": 5.0}},
              "epsRevisions": {"upLast30days": {"raw": 2}, "downLast30days": {"raw": 0}}}]},
         "recommendationTrend": {"trend": [{"strongBuy": 5, "buy": 5, "hold": 5, "sell": 0, "strongSell": 0},
                                           {"strongBuy": 4, "buy": 4, "hold": 7, "sell": 0, "strongSell": 0}]},
         "upgradeDowngradeHistory": {"history": [{"epochGradeDate": now - 86400, "firm": "Banque", "action": "up", "priceTargetAction": "Raises"}]}}
    p = pro_data(s, 100.0)
    assert p["target_upside_pct"] == pytest.approx(20.0)
    assert p["growth_next_pct"] == pytest.approx(10.0)
    assert p["rev_up_30d"] == 5 and p["rev_down_30d"] == 1
    assert p["bull_share"] == pytest.approx(2 / 3) and p["bank_net"] == 1.0


def test_lecture_comptes_annuels(tmp_path):
    db = Database(tmp_path / "t.db")
    src = Sources(db)
    db.kv_set("sources", {"yahoo": {"installed": True}})
    pts = lambda v: [{"asOfDate": "2025-12-31", "reportedValue": {"raw": v}}, {"asOfDate": "2024-12-31", "reportedValue": {"raw": v / 2}}]
    data = {"timeseries": {"result": [{"meta": {"type": ["annualTotalRevenue"]}, "annualTotalRevenue": pts(100.0)},
                                      {"meta": {"type": ["annualTotalAssets"]}, "annualTotalAssets": pts(300.0)}]}}
    y = Yahoo(src, get=lambda url: data)
    ys = y.years("TEST")
    assert [x.year for x in ys] == ["2025-12", "2024-12"] and ys[0].revenue == 100.0 and ys[1].total_assets == 150.0


def test_avis_fonds_et_crypto():
    from finanza.analyse.fonds import judge_fund
    p, b = _prices(1300, step=0.0004), _prices(1300, step=0.0004)
    etf = judge_fund("ETF", "iShares Core MSCI World", p, b, fees=0.002)
    assert etf["decision"] in ("Investir", "Attendre") and len(etf["pillars"]) == 3
    lev = judge_fund("ETF", "GraniteShares 2x Long NVDA Daily ETF", p, b, fees=0.0105)
    assert lev["decision"] == "Ne pas investir"
    cher = judge_fund("ETF", "Fonds actif", p, b, fees=0.02)
    assert cher["decision"] == "Ne pas investir"
    btc = judge_fund("CRYPTOCURRENCY", "Bitcoin", p, b)
    assert btc["decision"] != "Investir"
    assert judge_fund("ETF", "Nouveau", _prices(50), b)["decision"] == "Pas assez de données"


def test_symbole_inconnu_message_clair(tmp_path):
    from finanza.sources import SourceError
    db = Database(tmp_path / "t.db")
    src = Sources(db)
    db.kv_set("sources", {"yahoo": {"installed": True}})

    def get(url):
        raise SourceError("Yahoo a répondu 404.")
    with pytest.raises(SourceError, match="Aucune action"):
        Yahoo(src, get=get).summary("ZZZZ")
