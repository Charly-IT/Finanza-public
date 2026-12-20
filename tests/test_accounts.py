"""Comptes, soldes, patrimoine, cartes des pages."""
import datetime as dt

from fastapi.testclient import TestClient

from finanza.api import create_app


def _c(tmp_path):
    return TestClient(create_app(tmp_path / "f.db", lock=False))


def _d(days):
    return (dt.date.today() - dt.timedelta(days=days)).isoformat()


def test_comptes_et_patrimoine(tmp_path):
    c = _c(tmp_path)
    assert c.get("/api/accounts").json() == []
    a = c.post("/api/accounts", json={"name": "Compte joint", "type": "courant", "balance": "1 200,50"}).json()
    assert a["balance"] == 1200.5 and a["group"] == "liquidites" and not a["stale"]
    l = c.post("/api/accounts", json={"name": "Livret A", "type": "livret"}).json()
    assert l["balance"] is None and l["stale"]
    c.post(f"/api/accounts/{l['id']}/balance", json={"amount": 5000, "date": _d(60)})
    c.post(f"/api/accounts/{l['id']}/balance", json={"amount": 5300, "date": _d(1)})
    e = c.post("/api/accounts", json={"name": "Prêt auto", "type": "emprunt", "balance": 3000}).json()
    w = c.get("/api/wealth").json()
    assert w["total"] == 1200.5 + 5300 - 3000 and w["debts"] == 3000
    assert {g["id"] for g in w["groups"]} == {"liquidites", "epargne", "dettes"}
    assert w["series"][0] == {"date": _d(60), "value": 5000}
    assert w["change_30d"] == w["total"] - 5000
    h = c.get(f"/api/accounts/{l['id']}").json()
    assert [x["amount"] for x in h["history"]] == [5300, 5000] and h["change_30d"] == 300
    c.delete(f"/api/accounts/{l['id']}/balance/{_d(1)}")
    assert c.get(f"/api/accounts/{l['id']}").json()["balance"] == 5000
    c.put(f"/api/accounts/{e['id']}", json={"archived": True})
    assert len(c.get("/api/accounts").json()) == 2 and len(c.get("/api/accounts?archived=true").json()) == 3
    assert len(c.delete(f"/api/accounts/{a['id']}").json()) == 1


def test_erreurs(tmp_path):
    c = _c(tmp_path)
    assert c.post("/api/accounts", json={"name": "", "type": "courant"}).status_code == 422
    assert c.post("/api/accounts", json={"name": "X", "type": "inconnu"}).status_code == 422
    a = c.post("/api/accounts", json={"name": "X", "type": "courant"}).json()
    futur = (dt.date.today() + dt.timedelta(days=2)).isoformat()
    assert c.post(f"/api/accounts/{a['id']}/balance", json={"amount": 1, "date": futur}).status_code == 422
    assert c.post(f"/api/accounts/{a['id']}/balance", json={"amount": "abc"}).status_code == 422
    assert c.post("/api/accounts/nope/balance", json={"amount": 1}).status_code == 404
    assert c.post("/api/accounts", json={"name": "<b>Ok</b>", "type": "courant"}).json()["name"] == "bOk/b"


def test_cartes(tmp_path):
    c = _c(tmp_path)
    pid = c.post("/api/pages", json={"name": "Vide", "icon": "grid"}).json()["id"]
    assert c.post(f"/api/cards/{pid}", json={"type": "patrimoine"}).status_code == 200
    k = c.post(f"/api/cards/{pid}", json={"type": "comptes"}).json()
    assert [x["type"] for x in k] == ["patrimoine", "comptes"]
    assert c.post(f"/api/cards/{pid}", json={"type": "inconnue"}).status_code == 422
    assert c.post("/api/cards/pasdepage", json={"type": "patrimoine"}).status_code == 404
    assert len(c.delete(f"/api/cards/{pid}/{k[0]['id']}").json()) == 1
    p2 = c.post("/api/pages", json={"name": "Autre", "icon": "grid"}).json()
    p2id = p2[-1]["id"] if isinstance(p2, list) else p2["id"]
    c.post(f"/api/cards/{p2id}", json={"type": "evolution"})
    c.delete(f"/api/pages/{p2id}")
    assert c.get(f"/api/cards/{p2id}").json() == []


def test_mise_en_route_nouvelles_etapes(tmp_path):
    c = _c(tmp_path)
    for sid in ("profil", "securite", "apparence", "pages", "sources", "comptes", "accueil"):
        o = c.post(f"/api/onboarding/{sid}", json={"action": "done"}).json()
    assert o["finished"] and o["total"] == 7
    pid = c.get("/api/pages").json()[0]["id"]
    c2 = _c(tmp_path / "b") if False else c
    o = c2.post("/api/onboarding/comptes", json={"action": "undo"}).json()
    assert not o["finished"] and o["finished_at"] is None
    c.post("/api/accounts", json={"name": "Courant", "type": "courant"})
    o = c.get("/api/onboarding").json()
    assert o["finished"] and next(s for s in o["steps"] if s["id"] == "comptes")["auto"]
    assert pid
