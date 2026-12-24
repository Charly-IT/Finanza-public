"""Projection : rendements par type et par compte, versements, emprunt, inflation, scénarios, paliers."""
from fastapi.testclient import TestClient

from finanza.api import create_app


def test_projection(tmp_path, monkeypatch):
    from finanza.sources import Sources
    monkeypatch.setattr(Sources, "cagr", lambda self, sym, years=10: 6.0)      # rendement des actions sur 10 ans, sans réseau
    c = TestClient(create_app(str(tmp_path / "f.db"), lock=False))
    pea = c.post("/api/accounts", json={"name": "PEA", "type": "bourse", "balance": 10000}).json()
    cc = c.post("/api/accounts", json={"name": "Courant", "type": "courant", "balance": 2000}).json()
    pret = c.post("/api/accounts", json={"name": "Prêt", "type": "emprunt", "balance": 3000}).json()
    p = c.get("/api/projection?years=10").json()
    assert p["series"][0]["nominal"] == 9000 and len(p["series"]) == 11
    assert p["settings"]["auto"]["livret"]["rate"] == 1.7 and "actions mondiales" in p["settings"]["auto"]["bourse"]["source"]
    end = p["series"][-1]
    assert abs(end["nominal"] - (10000 * 1.06 ** 10 + 2000 - 3000)) < 1        # sans mensualité notée, la dette reste stable
    assert end["low"] < end["nominal"] < end["high"] and end["real"] < end["nominal"]
    p = c.put("/api/projection", json={"years": 10, "rates": {"bourse": 5}, "inflation": {"mode": "aucune"},
                                       "accounts": {pea["id"]: {"monthly": 200}, pret["id"]: {"monthly": 300, "rate": 0}}}).json()
    end = p["series"][-1]
    assert end["real"] == end["nominal"] and p["monthly_total"] == 200
    assert abs(end["invested"] - (9000 + 200 * 120 + 3000)) < 1          # la dette est remboursée en 10 mois
    assert p["milestones"][0]["amount"] == 10000 and p["milestones"][0]["month"] == p["curve"][2]["month"]
    assert c.put("/api/projection", json={"rates": {"bourse": 90}}).status_code == 422
    assert c.put("/api/projection", json={"years": 0}).status_code == 422
    c.put("/api/projection", json={"accounts": {cc["id"]: {"rate": 1}}})
    acc = next(a for a in c.get("/api/projection").json()["accounts"] if a["id"] == cc["id"])
    assert acc["rate"] == 1 and acc["own_rate"]


def _plan(c, **k):
    """Un plan du mois réglé à la main : 1 500 € de paye, 1 000 € pour vivre, coussin de 2 000 €."""
    assert c.put("/api/plan", json={"net": 1500, "living": 1000, "cushion": 2000, "day": 28, "first": True, **k}).status_code == 200


def test_projection_suit_le_plan(tmp_path, monkeypatch):
    import datetime as dt
    from finanza.prevues import idx, key
    from finanza.sources import Sources
    monkeypatch.setattr(Sources, "cagr", lambda self, sym, years=10: 6.0)
    app = create_app(str(tmp_path / "f.db"), lock=False, defaults=False)
    c, now = TestClient(app), dt.date.today().strftime("%Y-%m")
    liv = c.post("/api/accounts", json={"name": "Mon livret", "type": "livret", "balance": 500}).json()
    pea = c.post("/api/accounts", json={"name": "PEA", "type": "bourse", "balance": 1000}).json()
    zero = {"rates": {"livret": 0, "bourse": 0}, "inflation": {"mode": "aucune"}, "years": 5}
    p = c.put("/api/projection", json=zero).json()
    assert not p["plan"]["known"] and p["end"]["nominal"] == 1500                                  # sans paye connue, rien n'est versé
    _plan(c)
    p = c.get("/api/projection").json()
    n = p["plan"]["on"] and round((p["end"]["nominal"] - 1500) / 500)
    assert n in (60, 61) and p["end"]["invested"] == p["end"]["nominal"] and p["months"] == 60 and len(p["curve"]) == 61 and len(p["series"]) == 6
    by = {a["id"]: a for a in p["accounts"]}
    assert set(by) == {liv["id"], pea["id"]} and by[liv["id"]]["monthly"] > 0
    full = next(d for d in p["dates"] if d["kind"] == "coussin")
    assert full["amount"] == 2000 and idx(full["month"]) - idx(now) in (2, 3)                       # 1 500 € manquants, 500 € par paye
    # salaires à venir, prime, hausse de l'épargne
    up = key(idx(now) + 12)
    _plan(c, raises=[{"from": up, "net": 2000}], bonus={"month": 6, "amount": 300})
    q = c.get("/api/projection").json()
    assert q["end"]["nominal"] - p["end"]["nominal"] == 500 * 49 + 300 * 5                          # 49 payes à 2 000 €, cinq primes
    assert {"month": up, "kind": "salaire", "amount": 2000} in q["dates"]
    r = c.put("/api/projection", json={"growth": 10}).json()
    assert r["end"]["nominal"] > q["end"]["nominal"] * 1.1 and c.put("/api/projection", json={"growth": 40}).status_code == 422
    c.put("/api/projection", json={"growth": 0})
    # « Et si… » n'enregistre rien
    t = c.post("/api/projection/et-si", json={"living": 1200, "rate": 8, "raises": []}).json()
    assert t["end"]["nominal"] != q["end"]["nominal"] and not any(d["kind"] == "salaire" for d in t["dates"])
    assert c.get("/api/projection").json()["end"] == q["end"] and c.post("/api/projection/et-si", json={"net": -5}).status_code == 422
    # versements réglés à la main : le plan ne s'applique plus, sauf demande contraire
    m = c.put("/api/projection", json={"accounts": {pea["id"]: {"monthly": 10}}}).json()
    assert not m["plan"]["on"] and m["plan"]["known"] and m["end"]["nominal"] == 1500 + 600
    assert c.put("/api/projection", json={"follow": True}).json()["end"]["nominal"] == q["end"]["nominal"]


def test_projection_repartition_plafond_et_objectif(tmp_path, monkeypatch):
    import datetime as dt
    from finanza.prevues import idx, key
    from finanza.sources import Sources
    monkeypatch.setattr(Sources, "cagr", lambda self, sym, years=10: 6.0)
    c, now = TestClient(create_app(str(tmp_path / "f.db"), lock=False, defaults=False)), dt.date.today().strftime("%Y-%m")
    c.put("/api/projection", json={"rates": {"livret": 0, "bourse": 0}, "inflation": {"mode": "aucune"}, "years": 5})
    _plan(c, cushion=0)
    assert c.get("/api/projection").json()["accounts"] == []                                        # aucun compte : rien à projeter
    cc = c.post("/api/accounts", json={"name": "Courant", "type": "courant", "balance": 100}).json()
    p = c.get("/api/projection").json()
    assert [a["name"] for a in p["accounts"]] == ["Courant", "Épargne à venir"] and p["end"]["nominal"] >= 100 + 60 * 500
    a = c.post("/api/accounts", json={"name": "PEA", "type": "bourse", "balance": 0}).json()
    b = c.post("/api/accounts", json={"name": "Titres", "type": "bourse", "balance": 0}).json()
    p = c.put("/api/projection", json={"accounts": {a["id"]: {"share": 75}, b["id"]: {"share": 25}}}).json()
    by = {x["id"]: x["monthly"] for x in p["accounts"]}
    assert abs(by[a["id"]] - 3 * by[b["id"]]) < .05 and by[cc["id"]] == 0 and len(p["accounts"]) == 3
    steps = {s["account"]: s["amount"] for s in c.get("/api/plan").json()["steps"]}
    assert steps == {a["id"]: 375, b["id"]: 125}                                                     # le plan du mois suit la même répartition
    # un objectif daté : sa valeur ce jour-là, le mois où il est atteint, et l'horizon réglé dessus
    y, m = map(int, key(idx(now) + 24).split("-"))
    g = c.post("/api/goals", json={"name": "Départ", "target": 6000, "date": dt.date(y, m, 28).isoformat(), "accounts": [a["id"], b["id"]]})
    assert g.status_code == 200
    p = c.put("/api/projection", json={"until": key(idx(now) + 24)}).json()
    assert (p["until"], p["months"], p["years"]) == (key(idx(now) + 24), 24, None) and p["settings"]["until"] == p["until"]
    o = p["goals"][0]
    assert o["at"] >= 12000 and idx(o["reached"]) - idx(now) in (11, 12) and p["dates"][-1]["kind"] == "objectif"
    assert p["ready"] == p["end"]["nominal"] and c.get("/api/projection?until=2020-01").status_code == 422
    assert c.put("/api/projection", json={"years": 10}).json()["until"] == key(idx(now) + 120)


def test_projection_impot_selon_l_age_et_longue_duree(tmp_path, monkeypatch):
    import datetime as dt
    import time
    from finanza.sources import Sources
    monkeypatch.setattr(Sources, "cagr", lambda self, sym, years=10: 6.0)
    c = TestClient(create_app(str(tmp_path / "f.db"), lock=False, defaults=False))
    old = (dt.date.today() - dt.timedelta(days=4 * 365)).isoformat()
    pea = c.post("/api/accounts", json={"name": "PEA", "type": "bourse", "balance": 10000}).json()
    assert c.put(f"/api/accounts/{pea['id']}", json={"opened": old}).status_code == 200
    base = {"rates": {"bourse": 10}, "inflation": {"mode": "aucune"}, "accounts": {}}
    p = c.put("/api/projection", json={**base, "years": 5}).json()
    late = c.get("/api/projection?years=1").json()                                                  # vendu avant ou après ses 5 ans
    assert abs(p["tax"] - p["gains"] * .186) < .02
    c.put(f"/api/accounts/{pea['id']}", json={"opened": dt.date.today().isoformat()})
    young = c.get("/api/projection?years=1").json()
    assert young["gains"] == late["gains"] and abs(young["tax"] - young["gains"] * .314) < .02
    # quarante ans de paye : une ligne par an, et une réponse immédiate
    _plan(c)
    t = time.perf_counter()
    q = c.get("/api/projection?years=40").json()
    assert time.perf_counter() - t < 3 and len(q["series"]) == 41 and q["end"]["nominal"] > p["end"]["nominal"] and len(q["milestones"]) <= 6
