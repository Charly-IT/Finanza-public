"""Paye du mois : jour de paye repéré, partage, dépenses planifiées, prochaines payes, abonnements, rappels et bilan. Montants inventés, sans réseau."""
import datetime as dt

import pytest
from fastapi.testclient import TestClient

from finanza import prevues, semaine
from finanza.api import create_app
from finanza.recurrents import merchant, nice, recurring

D = dt.date


@pytest.fixture
def app(tmp_path):
    return create_app(str(tmp_path / "f.db"), lock=False, defaults=False)


def _plan(app):
    """Le plan branché sur la même base que l'app."""
    return app.state.alerts.plan


def _tx(app, *rows):
    db = app.state.alerts.db
    old = db.kv_get("tx", None) or []
    new = [{"id": f"t{len(old) + i}", "h": f"h{len(old) + i}", "date": d, "label": lab, "amount": float(a), "account": "", "cat": cat, "src": "test"} for i, (d, lab, a, cat) in enumerate(rows)]
    db.kv_set("tx", sorted(old + new, key=lambda t: t["date"], reverse=True))


def _set(app, **s):
    db = app.state.alerts.db
    db.kv_set("plan", {**(db.kv_get("plan", None) or {}), **s})


# --- le jour de paye ---------------------------------------------------------------------------------------
def test_jour_de_paye_repere_dans_les_revenus(app):
    p = _plan(app)
    kinds = {}
    pays = [("2026-01-30", 2000), ("2026-03-02", 2010), ("2026-03-30", 2000), ("2026-04-30", 4100), ("2026-05-29", 2005)]        # le 30 tombe un week-end : versée le 2
    txs = [{"date": d, "amount": float(a), "cat": ""} for d, a in pays] + [{"date": "2026-04-03", "amount": 60.0, "cat": ""}]
    assert p.pay_day(txs[1:], kinds, D(2026, 5, 30)) == 30 or p.pay_day(txs, kinds, D(2026, 5, 30)) in (29, 30)
    assert p.pay_day(txs[:2], kinds, D(2026, 3, 5)) is None                                        # deux payes : trop tôt pour le dire
    loose = [{"date": f"2026-0{m}-{d:02d}", "amount": 900.0, "cat": ""} for m, d in ((2, 3), (3, 17), (4, 28), (5, 9))]
    assert p.pay_day(loose, kinds, D(2026, 5, 30)) is None                                         # revenus sans date fixe


def test_page_reste_sur_la_paye_arrivee_puis_passe_a_la_suivante(app):
    _set(app, day=28, net=2000, living=1200)
    p = _plan(app)
    wait = p.compute(D(2026, 5, 20))["pay"]
    assert (wait["date"], wait["arrived"], wait["days"]) == ("2026-05-28", False, 8)
    for d in (D(2026, 5, 28), D(2026, 6, 3)):
        c = p.compute(d)
        assert c["month"] == "2026-05" and c["pay"]["arrived"]
    assert p.compute(D(2026, 6, 4))["month"] == "2026-06"
    _tx(app, ("2026-06-25", "SALAIRE", 2000, ""))                                                  # versée trois jours plus tôt
    c = p.compute(D(2026, 6, 25))
    assert c["month"] == "2026-06" and c["pay"]["arrived"] and c["pay"]["date"] == "2026-06-25"


# --- le partage ----------------------------------------------------------------------------------------------
def test_partage_de_la_paye(app):
    w = TestClient(app)
    liv = w.post("/api/accounts", json={"name": "Livret A", "type": "livret", "balance": 1000, "date": "2026-01-02"}).json()
    w.post("/api/accounts", json={"name": "PEA", "type": "bourse", "balance": 500, "date": "2026-01-02"})
    r = w.put("/api/plan", json={"day": 28, "net": 2000, "living": 1200, "save": 100, "cushion": 1500, "first": True, "bonus": {"month": 11, "amount": 500},
                                 "raises": [{"from": "2026-09", "net": 2200}], "charges": [{"name": "Loyer", "amount": 700}, {"name": "Assurance", "amount": 50, "helped": True}],
                                 "extra": [{"month": "2026-06", "name": "Réparation", "amount": 80}]})
    assert r.status_code == 200
    app.state.alerts.db.kv_set("prevues", [{"id": "p1", "name": "Vacances", "amount": 600.0, "saved": 0.0, "date": "2026-08-10", "yearly": False, "since": "2026-04"}])
    c = _plan(app).compute(D(2026, 5, 20))
    # 600 € sur trois payes (mai, juin, juillet) ; la charge payée par un proche part à l'épargne
    assert c["pay"]["keep"] == 1150 and c["capacity"] == 850
    step, rest = c["steps"]
    assert (step["account"], step["amount"]) == (liv["id"], 700) and "§200§ pour tes dépenses planifiées" in step["why"] and rest["title"] == "Verser sur PEA" and rest["amount"] == 150
    split = {x["id"]: x["amount"] for x in c["split"]}
    assert split == {"charges": 700, "quotidien": 450, "planifiees": 200, "coussin": 500, "placements": 150} and sum(split.values()) == 2000
    ahead = {x["month"]: x for x in c["ahead"]}
    assert c["full"] == "2026-05" and len(ahead) == 12 and ahead["2026-06"]["rest"] == 2000 - 1150 - 200 - 80
    assert ahead["2026-08"]["planned"] == 0 and ahead["2026-10"]["pay"] == 2200 and ahead["2026-11"]["pay"] == 2700
    # réglages refusés
    for bad in ({"day": 40}, {"net": -5}, {"bonus": {"month": 13, "amount": 10}}, {"raises": [{"from": "mai", "net": 1}]}, {"cushion_months": 99}):
        assert w.put("/api/plan", json=bad).status_code == 422


def test_depenses_planifiees_serrent_le_budget_plutot_que_l_epargne(app):
    app.state.alerts.db.kv_set("prevues", [{"id": "p1", "name": "Travaux", "amount": 900.0, "saved": 0.0, "date": "2026-06-10", "yearly": False, "since": "2026-04"}])
    _set(app, day=28, net=2000, living=1500, save=300)
    c = _plan(app).compute(D(2026, 5, 20))
    assert c["pay"]["keep"] == 800 and any("ramènent ton budget de vie" in x for x in c["warnings"])


# --- dépenses planifiées ---------------------------------------------------------------------------------------
def test_mise_de_cote_sans_rien_tenir_a_jour(app):
    o = {"id": "p1", "name": "Cadeaux", "amount": 100.0, "saved": 10.0, "date": "2026-12-25", "yearly": True, "since": "2026-08"}
    r = prevues.roll(o, "2026-11", 28, "2026-12-01")
    assert (r["saved"], r["since"], r["put"]) == (100.0, "2026-11", 30.0)                          # 90 € sur trois payes : septembre, octobre, novembre
    r = prevues.roll(o, "2026-12", 28, "2026-12-29")
    assert r["date"] == "2027-12-25" and 0 < r["saved"] < 20                                       # passée : elle repart pour l'an prochain
    assert prevues.roll({**o, "yearly": False}, "2026-12", 28, "2026-12-29") is None
    assert prevues.upcoming("1998-03-04", "2026-05-20") == "2027-03-04" and prevues.upcoming("2025-12-25", "2026-05-20") == "2026-12-25"
    assert prevues.shift("2028-02-29") == "2029-02-28"


def test_la_part_du_mois_ne_change_pas_quand_la_paye_arrive(app):
    db = app.state.alerts.db
    db.kv_set("prevues", [{"id": "p1", "name": "Assurance", "amount": 300.0, "saved": 0.0, "date": "2026-08-01", "yearly": True, "since": "2026-04"}])
    _set(app, day=28, net=2000, living=1500)
    p = _plan(app)
    part = lambda d: next(x["amount"] for x in p.compute(d)["split"] if x["id"] == "planifiees")  # noqa: E731
    assert part(D(2026, 5, 20)) == part(D(2026, 5, 29)) == 100
    db.kv_set("prevues", p.planned.rows(on=D(2026, 5, 29), day=28))                               # montants posés après la paye, comme lors d'une modification
    assert part(D(2026, 5, 29)) == 100 and part(D(2026, 6, 10)) == 100


def test_routes_des_depenses_planifiees(app):
    w, today = TestClient(app), dt.date.today()
    soon, last = (today + dt.timedelta(days=40)).isoformat(), (today - dt.timedelta(days=30)).isoformat()
    assert w.post("/api/prevues", json={"name": "Trop tard", "amount": 10, "date": last}).status_code == 422
    assert w.post("/api/prevues", json={"name": "", "amount": 10, "date": soon}).status_code == 422
    d = w.post("/api/prevues", json={"name": "Anniversaire", "amount": "50,5", "date": last, "yearly": True, "saved": 5}).json()
    o = d["items"][0]
    assert o["date"] > today.isoformat() and o["amount"] == 50.5 and o["icon"] == "gift" and d["saved"] == 5
    d = w.post("/api/prevues", json={"name": "Vidange voiture", "amount": 120, "date": soon}).json()
    v = next(x for x in d["items"] if x["name"].startswith("Vidange"))
    assert v["icon"] == "car" and d["part"] > 0 and [x["date"] for x in d["items"]] == sorted(x["date"] for x in d["items"])
    assert w.put(f"/api/prevues/{v['id']}", json={"saved": 120}).json()["part"] < d["part"]
    r = w.post(f"/api/prevues/{o['id']}/payee", json={"amount": 60}).json()                       # annuelle : elle repart, sans argent de côté
    assert r["over"] == -55 and r["again"][:4] == str(int(o["date"][:4]) + 1)
    r = w.post(f"/api/prevues/{v['id']}/payee", json={}).json()
    assert r["again"] is None and [x["name"] for x in r["items"]] == ["Anniversaire"]
    assert w.delete(f"/api/prevues/{o['id']}").json()["items"] == [] and w.delete("/api/prevues/pzzz").status_code == 404


# --- plaisir et achats --------------------------------------------------------------------------------------------
def test_budget_plaisir(app):
    w, today = TestClient(app), dt.date.today()
    w.post("/api/budget/categories", json={"names": ["Loisirs", "Logement"]})
    c = next(x for x in w.get("/api/budget/categories").json()["items"] if x["name"] == "Loisirs")
    assert w.get("/api/plan").json()["fun"] is None                                                # pas de budget : rien à dire
    w.put(f"/api/budget/categories/{c['id']}", json={"budget": 100})
    _tx(app, (today.isoformat(), "CARTE CINEMA 12/05", -30, c["id"]))
    f = w.get("/api/plan").json()["fun"]
    assert (f["left"], f["spent"], f["items"][0]["name"]) == (70, 30, "Cinema") and abs(f["per_day"] * f["days"] - 70) < 1


def test_achats_du_mois_et_achat_repere(app):
    w, p, db = TestClient(app), _plan(app), app.state.alerts.db
    a = w.post("/api/accounts", json={"name": "Titres", "type": "bourse", "balance": 5000, "date": "2026-01-02"}).json()
    day = dt.date.today().day
    w.put("/api/plan", json={"day": day, "net": 2000, "living": 1500, "cushion": 0})
    seen = {}

    class Buys:
        def state(self, amount):
            seen["amount"] = amount
            return {"orders": [{"kind": "core", "where": "pea", "ticker": "AAA.PA", "name": "ETF Monde", "qty": 3, "price": 100.0, "amount": 300.0, "fee": 1.0, "why": ["a", "b", "c"]}],
                    "transfers": {"main": 500, "cto": 0}, "names": {"pea": "PEA", "cto": "Compte-titres"}, "note": None}

    p.buys = Buys()
    o = w.get("/api/plan/achats").json()["orders"][0]
    assert seen["amount"] == 500 and (o["id"], o["where"], o["done"], len(o["why"])) == ("achat-AAA.PA", "PEA", False, 2)
    # la quantité détenue augmente après la paye : l'achat est repéré tout seul
    accs = db.kv_get("accounts")
    acc = next(x for x in accs if x["id"] == a["id"])
    acc["auto"] = {"at": 0, "lines": [{"kind": "bourse", "symbol": "AAA.PA", "qty": 5}]}
    db.kv_set("accounts", accs)
    db.kv_set("plan_base", {p.compute()["month"]: {"AAA.PA": 2.0}})
    o = w.get("/api/plan/achats").json()["orders"][0]
    assert o["done"] and o["auto"]
    assert not [x for x in w.put("/api/plan/achat-AAA.PA", json={"done": False}).json()["steps"] if x["id"] == "achat-AAA.PA"]
    assert not w.get("/api/plan/achats").json()["orders"][0]["done"]                              # décoché à la main : la main l'emporte


# --- noms lisibles et abonnements ------------------------------------------------------------------------------------
@pytest.mark.parametrize("raw,name", [
    ("FACTURE CARTE DU 121226 PRLVNETFLIX.COM CARTE 4974XXXXXXXX0000", "Prlvnetflix"), ("PRLV SEPA SPOTIFY AB REF 9912AB", "Spotify Ab"), ("CB MC DONALD S 12/05", "McDonald's"),
    ("VIR SEPA /MOTIF LOYER MAI /BEN AGENCE DU PORT", "Agence Du Port · Loyer mai"), ("Card payment to Coffee House", "Coffee House"), ("UEP*BOULANGERIE DU LAC", "Boulangerie Du Lac")])
def test_noms_lisibles(raw, name):
    assert nice(raw) == name


def test_abonnements_reperes_et_ecartes(app):
    w = TestClient(app)
    w.post("/api/budget/categories", json={"names": ["Logement"]})
    home = w.get("/api/budget/categories").json()["items"][0]["id"]
    t0 = dt.date.today() - dt.timedelta(days=100)
    at = lambda n: (t0 + dt.timedelta(days=30 * n)).isoformat()  # noqa: E731
    _tx(app, *[(at(n), "PRLV SEPA VIDEOCLUB 0012", -9.99 if n < 3 else -12.99, "") for n in range(4)],
        *[(at(n), "VIR SEPA PERMANENT AGENCE DU PORT", -650, home) for n in range(4)],
        *[(at(n), "VIR SEPA VERS MON LIVRET", -200, "") for n in range(4)],
        *[((t0 + dt.timedelta(days=6 * n)).isoformat(), "CARTE SUPERMARCHE", -40 - n, "") for n in range(15)])
    d = w.get("/api/budget/abonnements").json()
    assert {x["name"] for x in d["items"]} == {"Videoclub", "Vir Sepa Permanent Agence Du Port"} or len(d["items"]) == 2
    v = next(x for x in d["items"] if x["key"] == "videoclub")
    assert v["up"] == 3 and v["before"] == 9.99 and d["month"] == 662.99 and v["next"] > dt.date.today().isoformat()
    assert [x["name"] for x in w.get("/api/plan").json()["fixed"]][0].startswith("Vir") and merchant("VIR SEPA PERMANENT AGENCE DU PORT") == "agence port"
    d = w.put("/api/budget/abonnements", json={"hide": "videoclub"}).json()
    assert len(d["items"]) == 1 and d["hidden"] == 1 and w.put("/api/budget/abonnements", json={"hide": "rien"}).status_code == 404
    assert len(w.put("/api/budget/abonnements", json={}).json()["items"]) == 2
    assert recurring([], set()) == []


# --- rappels ----------------------------------------------------------------------------------------------------------
def test_rappels_de_paye_et_bilan(app, monkeypatch):
    sent, al, w, today = [], app.state.alerts, TestClient(app), dt.date.today()
    al.notify = lambda t, b: sent.append((t, b)) or True
    w.post("/api/accounts", json={"name": "Livret A", "type": "livret", "balance": 1000, "date": (today - dt.timedelta(days=60)).isoformat()})
    w.put("/api/plan", json={"day": today.day, "net": 2000, "living": 1500, "cushion": 5000, "first": True})
    w.post("/api/prevues", json={"name": "Pneus", "amount": 200, "date": (today + dt.timedelta(days=5)).isoformat(), "saved": 200})
    w.post("/api/alerts", json={"kind": "paye", "days": 7})
    w.post("/api/alerts", json={"kind": "semaine"})
    al.check()
    assert ("Paye du mois", "À virer : Livret A 500 €.") in sent and any(t == "Dépense planifiée" and b.startswith("Pneus, ") and b.endswith("200 €, déjà de côté.") for t, b in sent)
    n = len(sent)
    al.check()
    assert len(sent) == n                                                                           # une seule fois
    monkeypatch.setattr(semaine, "week_of", lambda now: "2099-S01")
    al.check()
    t, b = sent[-1]
    assert t == "Bilan de la semaine" and "Patrimoine : 1 000 €" in b and "Pneus, " in b and "Coussin de sécurité : 800 € sur 5 000 €." in b and "encore 500 € à mettre de côté" in b
    al.check()
    assert len(sent) == n + 1


def test_quand_part_le_bilan():
    assert semaine.week_of(dt.datetime(2026, 5, 17, 17, 59)) is None
    assert semaine.week_of(dt.datetime(2026, 5, 17, 18, 0)) == semaine.week_of(dt.datetime(2026, 5, 18, 9, 0)) == "2026-S20"          # PC éteint le dimanche : le lundi
    assert semaine.week_of(dt.datetime(2026, 5, 19, 9, 0)) is None
