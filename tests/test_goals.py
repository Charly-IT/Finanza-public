"""Objectifs : progression, effort mensuel, avance ou retard, rythme, date probable."""
import datetime as dt

from fastapi.testclient import TestClient

from finanza.api import create_app


def d(n):
    return (dt.date.today() + dt.timedelta(days=n)).isoformat()


def test_objectif_relie_a_un_compte(tmp_path):
    c = TestClient(create_app(str(tmp_path / "f.db"), lock=False))
    a = c.post("/api/accounts", json={"name": "Livret A", "type": "livret", "balance": 1000, "date": d(-120)}).json()
    c.post(f"/api/accounts/{a['id']}/balance", json={"amount": 1600, "date": d(-1)})
    g = c.post("/api/goals", json={"name": "Voyage", "target": "4 000", "date": d(365), "accounts": [a["id"]]}).json()[0]
    assert g["current"] == 1600 and g["left"] == 2400 and g["pct"] == 40.0
    assert 190 < g["monthly_needed"] < 210                    # 2 400 € sur 12 mois
    assert g["pace"] == 200.0 and g["eta"]                     # +600 € en 3 mois
    assert g["ahead"] == 0.0                                   # créé aujourd'hui : ni avance ni retard
    assert c.post("/api/goals", json={"name": "X", "target": -5}).status_code == 422
    assert c.post("/api/goals", json={"name": "X", "target": 5, "date": d(-3)}).status_code == 422


def test_objectif_a_la_main(tmp_path):
    c = TestClient(create_app(str(tmp_path / "f.db"), lock=False))
    g = c.post("/api/goals", json={"name": "Fonds d'urgence", "target": 3000, "saved": 3200}).json()[0]
    assert g["reached"] and g["left"] == 0 and g["monthly_needed"] is None and g["pace"] is None
    g2 = c.put(f"/api/goals/{g['id']}", json={"saved": 1000}).json()[0]
    assert not g2["reached"] and g2["pct"] == 33.3
    assert c.delete(f"/api/goals/{g['id']}").json() == []
    pid = c.get("/api/pages").json()[0]["id"]
    assert c.post(f"/api/cards/{pid}", json={"type": "objectifs"}).status_code == 200
