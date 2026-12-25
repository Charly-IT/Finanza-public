"""Idées d'investissement, plan d'achat et marchés (données inventées, aucun appel au réseau)."""
import datetime as dt
import json
import math
import random
import types

import pytest
from fastapi.testclient import TestClient

from finanza import marches as mk
from finanza.analyse import achat, idees
from finanza.api import create_app
from finanza.sources import SourceError
from finanza.veille import News


def _weeks(step, n=54, start=100.0, wave=0.0):
    return [start * (1 + step) ** i * (1 + wave * math.sin(i)) for i in range(n)]


# ================= Idées =================
def test_signaux_et_premier_tri():
    up, down = idees.signals(_weeks(0.01)), idees.signals(_weeks(-0.01))
    assert up["trend"] and up["mom"] > 0 and up["hi"] == 0 and not down["trend"] and down["hi"] < -0.3
    assert idees.signals(_weeks(0.01, 40)) is None                                                   # cotée depuis trop peu de temps
    assert idees.signals(_weeks(0.01), _weeks(0.01))["rs"] == pytest.approx(0) and up["rs"] > 0       # face à son marché, puis seule
    sigs, region = {}, {}
    for i in range(60):
        sigs[f"US{i:02}"], region[f"US{i:02}"] = idees.signals(_weeks(0.0002 * i, wave=0.01)), "US"
        sigs[f"E{i:02}.PA"], region[f"E{i:02}.PA"] = idees.signals(_weeks(0.0001 * i, wave=0.01)), "EU"
    sigs["CHUTE"], region["CHUTE"] = down, "US"
    got = idees.sift(sigs, region, keep=10)
    assert len(got) == len(set(got)) and "CHUTE" not in got
    assert {"US59", "E59.PA"} <= set(got) and sum(t.endswith(".PA") for t in got) >= 3                # chaque marché garde sa place


def test_liste_des_societes():
    known = idees.companies()
    assert len(known) > 1500 and known["AAPL"][1] == "US" and known["MC.PA"][1] == "EU"
    assert all(t == t.upper() and n and r in ("US", "EU") for t, (n, r) in known.items())


class FauxAna:
    """Analyse inventée : AAA est une pépite, BBB à investir, CCC à éviter, FONDS n'est pas une société."""
    def __init__(self, suivi=()):
        self.src = types.SimpleNamespace(installed=lambda s: True)
        self.suivi, self.cache = [{"ticker": t, "name": t} for t in suivi], {}
        self.cours = {"AAA": 0.01, "BBB": 0.008, "CCC": 0.002, "DDD.PA": 0.006}
        self.y = types.SimpleNamespace(weekly=lambda l: {t: _weeks(self.cours.get(t, 0.001)) for t in l if t in self.cours or t[0] == "^"})

    def _watch(self):
        return self.suivi

    def held(self, accounts):
        return []

    def _cached(self, t):
        return self.cache.get(t)

    def avis(self, t):
        if t == "DDD.PA":
            raise SourceError("pas de données")
        note = {"AAA": ("Investir", 90, True), "BBB": ("Investir", 80, False), "FONDS": ("Investir", 99, False)}.get(t, ("Ne pas investir", 20, False))
        return {"quote_type": "ETF" if t == "FONDS" else "EQUITY", "name": f"{t} Inc", "decision": note[0], "score": note[1], "pepite": note[2], "price": 100.0, "currency": "USD"}


@pytest.fixture
def base(tmp_path, monkeypatch):
    from finanza.db import Database
    monkeypatch.setattr(idees, "companies", lambda: {"AAA": ("Alpha", "US"), "BBB": ("Beta", "US"), "CCC": ("Gamma", "US"), "DDD.PA": ("Delta", "EU")})
    return Database(tmp_path / "i.db")


def test_recherche_et_resultat(base):
    ana, acc = FauxAna(["FONDS", "AAA"]), types.SimpleNamespace(list=list)
    x = idees.Ideas(base, ana, acc, pause=0)
    s = x.run()
    assert s["read"] == 4 and [r["ticker"] for r in s["pepites"]] == ["AAA"] and [r["ticker"] for r in s["investir"]] == ["BBB"]
    assert s["counts"]["Ne pas investir"] == 1 and s["pepites"][0]["name"] == "Alpha"                  # le nom de la liste ; ni fonds ni société sans données
    ana.cache["AAA"] = {"decision": "Attendre", "score": 60, "pepite": False, "price": 90.0}           # l'avis a changé depuis : il remplace l'ancien
    assert not x.state()["pepites"] and x.state()["counts"]["Attendre"] == 1
    ana.y.weekly = lambda l: {}
    with pytest.raises(SourceError):
        x.run()
    assert x.state()["read"] == 4                                                                      # panne de Yahoo : la dernière liste reste


def test_recherche_automatique_seulement_si_utile(base, monkeypatch):
    calls = []
    acc = types.SimpleNamespace(list=lambda: [{"type": "livret"}])
    for ana, ready, expected in ((FauxAna(), True, 0), (FauxAna(["AAA"]), False, 0), (FauxAna(["AAA"]), True, 1)):
        x = idees.Ideas(base, ana, acc, pause=0)
        monkeypatch.setattr(x, "start", lambda: calls.append(1))
        x._born -= idees.START_S + 1 if ready else 0                                                  # jamais dans les premières minutes
        calls.clear(); x.tick()
        assert len(calls) == expected
    base.kv_set("idees", {"on": True, "at": __import__("time").time(), "items": []})
    calls.clear(); x.tick()
    assert not calls                                                                                   # déjà faite aujourd'hui


# ================= Plan d'achat =================
OK = {"decision": "Investir", "score": 80, "price": 50.0, "entry": 60.0, "gap": 2.0, "month": 3.0}
CALME, PEUR = achat.mood({"state": "Favorable"}, 50), achat.mood({"state": "Favorable"}, 10)


def test_repartition_et_humeur():
    assert achat.split(100, 0, 0, 80) == (80, 20) and achat.split(100, 500, 500, 80) == (100, 0) and achat.split(100, 1000, 0, 80) == (0, 100)
    assert not CALME["strict"] and PEUR["level"] == "peur" and achat.mood({"state": "Favorable"}, 90)["level"] == "euphorie"
    assert achat.mood({"state": "Défensif"}, 60)["strict"] and achat.mood(None, None)["level"] == "calme"


def test_note_d_une_candidate():
    assert achat.judge(OK, CALME)[0] == 86 and achat.judge({**OK, "pea": True, "dip": True}, CALME)[0] == 91
    for k, texte in (({"decision": "Attendre"}, "avis"), ({"earn_days": 0}, "aujourd'hui"), ({"earn_days": 3}, "3 jours"), ({"month": 25.0}, "25 % en un mois"),
                     ({"gap": 30.0}, "trop étirée"), ({"entry": 40.0}, "prix visé"), ({"weight": 16.0}, "16 %"), ({"bad_news": "Avertissement"}, "Mauvaise nouvelle"), ({"price": None}, "Cours")):
        s, _why, wait = achat.judge({**OK, **k}, CALME)
        assert s is None and texte in wait
    assert achat.judge({**OK, "month": 15.0}, CALME)[0] and achat.judge({**OK, "month": 15.0}, PEUR)[0] is None        # marché tendu : règles plus dures
    assert achat.pea_ok("MC.PA", "France") and not achat.pea_ok("AAPL", "United States") and not achat.pea_ok("SAP", "Germany") and not achat.pea_ok("SHEL.L", "United Kingdom")


def _core(to_core, to_sat, price=7.0):
    return {"ticker": "WPEA.PA", "name": "ETF Monde", "price": price, "to_core": to_core, "to_sat": to_sat}


def test_plan_du_mois_et_frais():
    f = achat.fees_of(None)
    p = achat.plan(500, 0, _core(400, 100), [{**OK, "ticker": "ZZZ", "name": "Zed"}], CALME, f)
    a, b = p["orders"]
    assert (a["ticker"], a["where"], a["qty"], a["amount"], a["fee"]) == ("WPEA.PA", "pea", 56, 392.0, 1.96)
    assert (b["ticker"], b["where"], b["fee"]) == ("ZZZ", "cto", 0.95) and b["qty"] == pytest.approx(1.981) and p["transfers"] == {"main": 400, "cto": 100}
    p = achat.plan(500, 0, _core(400, 100), [{**OK, "ticker": "ZZZ.PA", "pea": True, "price": 90.0, "entry": 95.0}], CALME, f)
    assert [o["where"] for o in p["orders"]] == ["pea", "pea"] and p["orders"][1]["qty"] == 1 and p["transfers"] == {"main": 500, "cto": 0}
    p = achat.plan(500, 0, _core(400, 100), [{**OK, "ticker": "ZZZ.PA", "pea": True, "price": 300.0, "entry": 310.0}], CALME, f)
    assert len(p["orders"]) == 1 and p["reserve"]["missing"] == pytest.approx(201.5) and p["reserve"]["whole"]
    p = achat.plan(500, 0, _core(400, 100), [{**OK, "ticker": "ZZZ", "decision": "Attendre"}], CALME, f)
    assert len(p["orders"]) == 1 and p["waits"][0]["ticker"] == "ZZZ" and "attend en espèces" in p["note"]
    p = achat.plan(500, 200, _core(400, 100), [], CALME, f)
    assert [o["kind"] for o in p["orders"]] == ["core", "core"] and "Trois mois" in p["orders"][1]["why"][0]          # troisième mois sans action : l'ETF
    p = achat.plan(500, 0, _core(500, 0), [{**OK, "ticker": "ZZZ"}], CALME, f)
    assert len(p["orders"]) == 1 and p["reserve"] is None and "sous ta cible" in p["orders"][0]["why"][0]
    p = achat.plan(500, 0, _core(500, 0, 717.2), [], CALME, f)
    assert not p["orders"] and p["note"].startswith("ETF Monde coûte §717.20§ la part")                                # une part vaut plus que l'argent du mois : la raison est dite
    p = achat.plan(500, 0, _core(400, 100), [{**OK, "ticker": "ZZZ"}], CALME, f, pea=False)
    assert {o["where"] for o in p["orders"]} == {"cto"} and p["transfers"] == {"main": 500, "cto": 0} and p["main"] == "cto"


def test_le_plan_ne_perd_ni_ne_cree_un_centime():
    rnd = random.Random(4)
    for _ in range(400):
        dep, cash, pct = round(rnd.uniform(0, 3000), 2), round(rnd.choice([0, rnd.uniform(0, 900)]), 2), rnd.choice([0, 50, 80, 100])
        cands = [{**OK, "ticker": f"T{i}", "price": round(rnd.uniform(1, 900), 2), "entry": 1000.0, "pea": rnd.random() < .5, "score": rnd.randint(60, 95)} for i in range(rnd.randint(0, 4))]
        to_core, to_sat = achat.split(dep, rnd.uniform(0, 9000), rnd.uniform(0, 3000), pct)
        f = achat.fees_of({"cto_min": rnd.choice([0, 0.95, 5]), "pea_min": rnd.choice([0, 2]), "cto_fractions": rnd.random() < .5})
        p = achat.plan(dep, cash, _core(to_core, to_sat, round(rnd.uniform(5, 600), 2)), cands, CALME, f, pea=rnd.random() < .7)
        spent = sum(o["amount"] + o["fee"] for o in p["orders"])
        assert spent + p["cash_after"] == pytest.approx(dep + cash, abs=0.05) and spent <= dep + cash + 0.01
        assert p["transfers"]["main"] + p["transfers"]["cto"] == pytest.approx(dep, abs=0.02)
        assert all(o["qty"] > 0 and o["fee"] <= o["amount"] * achat.MAX_FEE_PCT / 100 + 0.01 for o in p["orders"] if o["kind"] == "sat")


def test_frais_refuses():
    assert achat.fees_of({"pea_pct": "0,35", "cto_fractions": 0})["pea_pct"] == 0.35
    with pytest.raises(ValueError):
        achat.fees_of({"cto_min": "gratuit"})


# ================= Marchés =================
def _index(up=True, n=760):
    """Trois ans calmes, puis vingt-cinq séances de forte hausse ou de forte baisse."""
    end, step = n - 25, 1.015 if up else 0.985
    base = [100 * 1.0006 ** min(i, end) * (1 + math.sin(min(i, end) / 9) * 0.004) * step ** max(0, i - end) for i in range(n)]
    vix = [15 + math.sin(i / 7) + (-0.2 if up else 1.5) * max(0, i - end) for i in range(n)]
    flat, risky = [100 + math.sin(i / 11) for i in range(n)], [x ** 0.5 * 10 for x in base]
    return {"^GSPC": base, "^VIX": vix, "TLT": flat, "IEF": flat, "HYG": risky, "RSP": risky}


def test_indice_de_peur():
    joy, panic = mk.fear_index(_index()), mk.fear_index(_index(False))
    assert panic["value"] < 25 and panic["label"] == "Peur extrême" and joy["value"] >= 70 and joy["label"].startswith("Avidité")
    assert len(joy["parts"]) == 6 and all(0 <= p["value"] <= 100 for p in joy["parts"]) and panic["month"] > panic["value"] and joy["month"] <= joy["value"]
    with pytest.raises(SourceError):
        mk.fear_index({k: v[:300] for k, v in _index().items()})
    assert [mk._label(v) for v in (0, 24, 25, 45, 55, 56, 76, 100)] == ["Peur extrême", "Peur extrême", "Peur", "Neutre", "Neutre", "Avidité", "Avidité extrême", "Avidité extrême"]


def test_noms_francais_et_heure_de_new_york():
    assert mk.french("Core CPI m/m") == "Inflation sous-jacente sur un mois" and mk.french("Final GDP q/q") == "Croissance (PIB) sur un trimestre (final)"
    assert mk.french("German Ifo Business Climate") == "Climat des affaires Ifo · Allemagne" and mk.french("Fed Chair Smith Speaks") == "Discours de la présidence de la Fed (Smith)"
    assert mk.french("Something Unknown") == "Something Unknown"
    off = lambda y, m, d: mk._new_york(dt.date(y, m, d)).utcoffset(None).total_seconds() / 3600  # noqa: E731
    assert [off(2026, 3, 7), off(2026, 3, 8), off(2026, 10, 31), off(2026, 11, 1), off(2027, 3, 14)] == [-5, -4, -4, -5, -4]


def test_estimation_du_livret_a():
    rates = [{"date": "2025-01-01", "value": 2.07}]
    prices = [{"month": f"2026-{m:02}", "value": 1.0} for m in range(1, 8)]
    assert mk.Markets._livret(rates, prices, dt.date(2026, 8, 1)) == 1.5                                # (2,00 + 1,00) / 2
    assert mk.Markets._livret([{"date": "2025-01-01", "value": 0.0}], [{"month": "x", "value": 0.1}] * 6, dt.date(2026, 8, 1)) == 0.5      # plancher
    assert mk.Markets._livret(rates, prices[:3], dt.date(2026, 8, 1)) is None


CSV = "Date,1 Mo,3 Mo,6 Mo,1 Yr,2 Yr,5 Yr,10 Yr,30 Yr\n" + "".join(f"12/{23 - i:02}/2026,4.0,4.1,4.2,4.3,4.0,4.2,{4.5 - i * 0.01:.2f},5.0\n" for i in range(22))
ECO = [{"gmt": "08:30", "country": "United States", "eventName": "CPI (MoM)", "actual": "0.3%", "consensus": "0.2%", "previous": "0.1%"},
       {"gmt": "08:30", "country": "United States", "eventName": "CPI (MoM)", "actual": "3.1%", "consensus": "3.0%", "previous": "2.9%"},
       {"gmt": "09:00", "country": "Brazil", "eventName": "CPI (MoM)", "actual": "", "consensus": "", "previous": ""},
       {"gmt": "10:00", "country": "Spain", "eventName": "CPI (YoY)", "actual": "", "consensus": "", "previous": ""},
       {"gmt": "Tentative", "country": "Euro Zone", "eventName": "ECB Interest Rate Decision", "actual": "&nbsp;", "consensus": "2.75%", "previous": "2.75%"}]


@pytest.fixture
def app(tmp_path, monkeypatch):
    class Jour(dt.date):
        @classmethod
        def today(cls):
            return cls(2026, 12, 16)                                 # un mercredi
    monkeypatch.setattr(mk, "dt", types.SimpleNamespace(date=Jour, datetime=dt.datetime, timedelta=dt.timedelta, timezone=dt.timezone))
    a = create_app(tmp_path / "b.db", background=False, lock=False, defaults=False)
    seen = []

    def fake(url, body=None, text=False):
        seen.append(url)
        if "treasury" in url:
            return CSV if "2026" in url else ""
        if "economicevents" in url:
            return {"data": {"rows": ECO if url.endswith(("2026-12-15", "2026-12-16")) else [{**ECO[4], "country": "Japan"}] if url.endswith("2026-12-17") else []}}
        if "earnings" in url:
            return {"data": {"rows": [{"time": "time-after-hours", "symbol": "BIG", "name": "Big Corp", "marketCap": "$200,000,000,000"}, {"time": "", "symbol": "SMALL", "name": "Small", "marketCap": "$1,000"}]
                             if url.endswith("2026-12-16") else None}}
        if "dividends" in url:
            return {"data": {"calendar": {"rows": [{"symbol": "OWN", "companyName": "Own", "dividend_Rate": 0.5}, {"symbol": "OTHER", "dividend_Rate": 1}] if url.endswith("2026-12-18") else None}}}
        raise AssertionError(url)
    a.state.sources.get = fake
    c = TestClient(a)
    for s in ("tresor", "nasdaq"):
        assert c.post(f"/api/sources/{s}").status_code == 200
    return a, c, seen


def test_taux_americains(app):
    d = app[1].get("/api/marches/taux").json()
    assert d["date"] == "2026-12-23" and d["ten"] == 4.5 and d["ten_month"] == 4.29 and d["gap_2y"] == 0.5 and d["gap_3m"] == 0.4 and len(d["curve"]) == 8


def test_agenda_de_la_semaine(app):
    a, c, seen = app
    aid = c.post("/api/accounts", json={"name": "Titres", "type": "bourse", "balance": 0}).json()["id"]
    with a.state.workspace.db.lock:
        l = a.state.workspace.db.kv_get("accounts")
        next(x for x in l if x["id"] == aid)["auto"] = {"at": 1, "lines": [{"kind": "bourse", "symbol": "OWN", "name": "Own", "value": 100.0, "cost": 90.0}]}
        a.state.workspace.db.kv_set("accounts", l)
    d = c.get("/api/marches/agenda").json()
    assert d["week"] == "2026-12-14" and d["current"] and d["prev"] == "2026-12-07" and [x["today"] for x in d["days"]] == [False, False, True, False, False]
    ev = d["days"][1]["events"]
    assert [(e["code"], e["name"]) for e in ev] == [("US", "Inflation sur un mois"), ("EU", "Décision de taux")] and ev[0]["major"] and ev[0]["actual"] == "0.3% / 3.1%"
    assert ev[1]["time"] is None and ev[1]["actual"] == "" and dt.datetime(2026, 12, 15, 13, 30, tzinfo=dt.timezone.utc).astimezone().strftime("%H:%M") == ev[0]["time"]
    assert d["days"][2]["missing"] and not d["days"][2]["events"] and not d["days"][1]["missing"]           # la veille recopiée n'est pas une information
    assert [e["ticker"] for e in d["days"][2]["earnings"]] == ["BIG"] and d["days"][2]["earnings"][0]["when"] == "après la clôture"
    assert [x["ticker"] for x in d["days"][4]["dividends"]] == ["OWN"]
    assert c.get("/api/marches/agenda?semaine=2026-12-30").json()["week"] == "2026-12-28"
    for bad in ("demain", "2030-01-01"):
        assert c.get(f"/api/marches/agenda?semaine={bad}").status_code == 422
    assert c.get("/api/marches/autre").status_code == 404
    assert not any("Titres" in u or "OWN" in u for u in seen)                                              # rien de personnel dans les demandes


def test_agenda_sans_sa_source(app):
    _a, c, _seen = app
    c.delete("/api/sources/nasdaq")
    r = c.get("/api/marches/agenda")
    assert r.status_code == 502 and "désactivée" in r.json()["detail"]


# ================= Pages : titres détenus, plan, réglages =================
def test_mes_titres_et_plan_d_achat(tmp_path, monkeypatch):
    a = create_app(tmp_path / "p.db", background=False, lock=False, defaults=False)
    c, db, src = TestClient(a), a.state.workspace.db, a.state.sources
    pea = c.post("/api/accounts", json={"name": "PEA Banque", "type": "bourse", "balance": 0}).json()["id"]
    cto = c.post("/api/accounts", json={"name": "Titres", "type": "bourse", "balance": 0}).json()["id"]
    line = {"kind": "bourse", "currency": "EUR", "price": 10.0, "change_pct": 1.0}
    with db.lock:
        l = db.kv_get("accounts")
        for x in l:
            x["auto"] = {"at": 1, "lines": [{**line, "symbol": "CW8.PA", "name": "Amundi MSCI World UCITS ETF", "value": 800.0, "cost": 700.0}, {**line, "symbol": "MC.PA", "name": "LVMH", "value": 200.0, "cost": None},
                                            {"kind": "devise", "symbol": "EUR", "value": 30.0}] if x["id"] == pea else [{**line, "symbol": "MC.PA", "name": "LVMH", "value": 50.0, "cost": 40.0}]}
        db.kv_set("accounts", l)
    monkeypatch.setattr(src, "quote", lambda t: {"symbol": t, "name": "Amundi MSCI World UCITS ETF", "price": 20.0, "currency": "EUR"})
    monkeypatch.setattr(src, "convert", lambda v, a, b: v)
    t = c.get("/api/titres").json()
    assert [(x["ticker"], x["value"], x["gain"], len(x["accounts"])) for x in t] == [("CW8.PA", 800.0, 100.0, 1), ("MC.PA", 250.0, None, 2)]      # coût inconnu quelque part : pas de gain inventé
    p = c.get("/api/plan-achat?montant=300").json()
    assert p["core"]["ticker"] == "CW8.PA" and p["cash"] == 30 and p["core_pct_now"] == 80 and p["to_core"] == 240 and p["names"] == {"pea": "PEA Banque", "cto": "Titres"}
    assert p["orders"][0]["qty"] == 11 and p["total"] <= 330 and p["has"] == {"pea": True, "cto": True}
    assert c.put("/api/plan-achat", json={"core": "ewld.pa", "core_pct": "60", "fees": {"pea_pct": "0,1", "cto_fractions": False}}).status_code == 200
    p = c.get("/api/plan-achat?montant=300").json()
    assert p["settings"]["core"] == "EWLD.PA" and p["settings"]["core_pct"] == 60 and p["settings"]["fees"]["pea_pct"] == 0.1 and not p["settings"]["fees"]["cto_fractions"]
    assert c.put("/api/plan-achat", json={"core_pct": 140}).status_code == 422 and c.put("/api/plan-achat", json={"core": "../x"}).status_code == 422
    assert c.get("/api/plan-achat?montant=-5").status_code == 422 and c.get("/api/plan-achat?montant=beaucoup").status_code == 422
    assert cto


def test_ton_des_nouvelles(tmp_path, monkeypatch):
    a = create_app(tmp_path / "n.db", background=False, lock=False, defaults=False)
    news = News(a.state.workspace.db, a.state.sources, a.state.workspace, None, None, None)
    now = dt.datetime.now(dt.timezone.utc).strftime("%a, %d %b %Y %H:%M:%S GMT")
    flux = lambda titles: "<rss><channel>" + "".join(f"<item><title>{t} - Journal {i}</title><link>https://exemple.test/{i}</link><pubDate>{now}</pubDate><source>Journal {i}</source></item>" for i, t in enumerate(titles)) + "</channel></rss>"  # noqa: E731
    monkeypatch.setattr(a.state.sources, "installed", lambda s: True)
    for titles, bad in ((["Zedcorp bondit en Bourse", "Un juge enquête sur Zedcorp", "Zedcorp face à une cyberattaque"], False),
                        (["Zedcorp lance un avertissement sur résultats", "Avertissement sur résultats de Zedcorp : le titre chute"], True)):
        monkeypatch.setattr(a.state.sources, "text", lambda *_a, _t=titles, **_k: flux(_t))
        assert bool(news.mood("ZED", "Zedcorp Inc")["bad"]) is bad


def test_memoire_des_sources_nettoyee(tmp_path):
    a = create_app(tmp_path / "m.db", background=False, lock=False, defaults=False)
    db = a.state.workspace.db
    for k in ("an:vieux", "avis:VIEUX", "src:vieux", "logo:stock:X", "an:neuf"):
        db.cache_set(k, json.dumps(1))
    with db._tx() as con:
        con.execute("UPDATE cache SET stored_at = stored_at - ? WHERE key != 'an:neuf'", (40 * 86400,))
    db.cache_purge()
    assert [db.cache_get(k, 1e9) is not None for k in ("an:vieux", "avis:VIEUX", "src:vieux", "logo:stock:X", "an:neuf")] == [False, False, False, True, True]
