"""Mise en route : étapes, détection automatique, suivi."""
from fastapi.testclient import TestClient

from finanza.api import create_app


def _client(tmp_path):
    return TestClient(create_app(tmp_path / "f.db", lock=False))


def test_etat_initial(tmp_path):
    c = _client(tmp_path)
    o = c.get("/api/onboarding").json()
    assert [s["id"] for s in o["steps"]] == ["profil", "securite", "apparence", "pages", "sources", "comptes", "accueil"]
    assert o["next"] == "profil" and o["done"] == 2 and not o["started"]           # pages et accueil : déjà prêts and not o["finished"]
    assert len(o["page_ideas"]) >= 4


def test_detection_automatique(tmp_path):
    c = _client(tmp_path)
    c.put("/api/profile", json={"name": "Alex", "currency": "EUR"})       # fait depuis Réglages
    c.post("/api/pages", json={"name": "Budget", "icon": "wallet"})
    o = c.get("/api/onboarding").json()
    st = {s["id"]: s for s in o["steps"]}
    assert st["profil"]["state"] == "done" and st["profil"]["auto"]
    assert st["pages"]["state"] == "done"
    assert o["next"] == "securite"
    assert any(j["action"] == "auto" for j in o["journal"])


def test_passer_reprendre_terminer(tmp_path):
    c = _client(tmp_path)
    c.post("/api/onboarding/start")
    o = c.post("/api/onboarding/profil", json={"action": "skip"}).json()
    assert o["next"] == "securite"                                        # une étape passée revient à la fin
    for sid in ("securite", "apparence", "pages", "sources", "comptes", "accueil"):
        o = c.post(f"/api/onboarding/{sid}", json={"action": "done"}).json()
    assert o["next"] == "profil" and not o["finished"]
    o = c.post("/api/onboarding/profil", json={"action": "done"}).json()
    assert o["finished"] and o["done"] == 7 and o["finished_at"]
    o = c.post("/api/onboarding/apparence", json={"action": "undo"}).json()
    assert not o["finished"] and o["next"] == "apparence"


def test_masquer_et_erreurs(tmp_path):
    c = _client(tmp_path)
    assert c.put("/api/onboarding/hidden", json={"hidden": True}).json()["hidden"]
    assert not c.post("/api/onboarding/start").json()["hidden"]
    assert c.post("/api/onboarding/inconnue", json={"action": "done"}).status_code == 404
    assert c.post("/api/onboarding/profil", json={"action": "n'importe"}).status_code == 422
