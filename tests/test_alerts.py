"""Alertes : règles, déclenchement une seule fois, réarmement, journal."""
import datetime as dt

from fastapi.testclient import TestClient

from finanza.api import create_app

SENT = []


def _c(tmp_path):
    from tests.test_sources import fake
    app = create_app(str(tmp_path / "f.db"), lock=False)
    app.state.sources.get = fake
    app.state.alerts.notify = lambda t, b: SENT.append((t, b)) or True
    return TestClient(app)


def test_alertes(tmp_path):
    SENT.clear()
    c = _c(tmp_path)
    c.post("/api/sources/yahoo")
    c.put("/api/profile", json={"country": "MA", "currency": "EUR"})   # pas de calendrier fiscal : le résultat ne dépend pas du jour où le test tourne
    old = (dt.date.today() - dt.timedelta(days=60)).isoformat()
    c.post("/api/accounts", json={"name": "Livret", "type": "livret", "balance": 100, "date": old})
    c.post("/api/goals", json={"name": "Déjà là", "target": 50, "saved": 80})
    for body in ({"kind": "soldes", "days": 31}, {"kind": "cours", "source": "bourse", "symbol": "cw8.pa", "dir": "above", "price": 90},
                 {"kind": "objectif"}, {"kind": "budget", "pct": 100}):
        assert c.post("/api/alerts", json=body).status_code == 200
    assert c.post("/api/alerts", json={"kind": "cours", "symbol": "X", "dir": "?", "price": 1}).status_code == 422
    r = c.post("/api/alerts/check").json()
    assert r["fired"] == 2 and r["unread"] == 2                       # solde ancien + cours (100 > 90) ; l'objectif déjà atteint ne compte pas
    assert {t for t, _ in SENT} == {"Soldes à mettre à jour", "CW8.PA : 100,00 EUR"}
    assert c.post("/api/alerts/check").json()["fired"] == 0          # pas deux fois
    g = c.post("/api/goals", json={"name": "Voyage", "target": 10, "saved": 20}).json()
    assert c.post("/api/alerts/check").json()["fired"] == 1
    assert c.put("/api/alerts", json={"seen": True}).json()["unread"] == 0
    rid = c.get("/api/alerts").json()["rules"][0]["id"]
    assert len(c.delete(f"/api/alerts/{rid}").json()["rules"]) == 8
