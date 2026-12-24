"""Mise en route : étapes, détection automatique, suivi."""
from fastapi.testclient import TestClient

from finanza.api import create_app


def _client(tmp_path):
    return TestClient(create_app(tmp_path / "f.db", lock=False))


def test_etat_initial(tmp_path):
    c = _client(tmp_path)
    o = c.get("/api/onboarding").json()
    assert [s["id"] for s in o["steps"]] == ["profil", "securite", "finanza", "comptes", "auto"]           # le reste est réglé d'office
    assert o["next"] == "profil" and o["done"] == 0 and not o["started"] and not o["finished"]


def test_detection_automatique(tmp_path):
    c = _client(tmp_path)
    c.put("/api/profile", json={"name": "Alex", "currency": "EUR"})       # fait depuis Réglages
    o = c.get("/api/onboarding").json()
    st = {s["id"]: s for s in o["steps"]}
    assert st["profil"]["state"] == "done" and st["profil"]["auto"]
    assert o["next"] == "securite"
    assert any(j["action"] == "auto" for j in o["journal"])


def test_passer_reprendre_terminer(tmp_path):
    c = _client(tmp_path)
    c.post("/api/onboarding/start")
    o = c.post("/api/onboarding/profil", json={"action": "skip"}).json()
    assert o["next"] == "securite"                                        # une étape passée revient à la fin
    for sid in ("securite", "comptes", "auto"):
        o = c.post(f"/api/onboarding/{sid}", json={"action": "done"}).json()
    assert o["next"] == "finanza"
    o = c.post("/api/onboarding/finanza", json={"action": "skip"}).json()
    assert o["next"] == "profil" and not o["finished"]                    # le compte Finanza est facultatif : passé, il est réglé
    o = c.post("/api/onboarding/profil", json={"action": "done"}).json()
    assert o["finished"] and o["done"] == 5 and o["finished_at"]
    o = c.post("/api/onboarding/comptes", json={"action": "undo"}).json()
    assert not o["finished"] and o["next"] == "comptes"


def test_masquer_et_erreurs(tmp_path):
    c = _client(tmp_path)
    assert c.put("/api/onboarding/hidden", json={"hidden": True}).json()["hidden"]
    assert not c.post("/api/onboarding/start").json()["hidden"]
    assert c.post("/api/onboarding/inconnue", json={"action": "done"}).status_code == 404
    assert c.post("/api/onboarding/profil", json={"action": "n'importe"}).status_code == 422


def test_etape_compte_facultative(tmp_path, monkeypatch):
    """Arrivée après coup, l'étape « Compte Finanza » ne rouvre pas une mise en route terminée ; sans serveur de comptes, elle n'existe pas."""
    c = _client(tmp_path)
    db = c.app.state.donnees.db
    db.kv_set("onboarding", {"started_at": 1, "finished_at": 2, "journal": [], "steps": {s: {"done_at": 1} for s in ("profil", "securite", "comptes", "auto")}})
    o = c.get("/api/onboarding").json()
    assert o["finished"] and o["done"] == o["total"] == 5 and o["next"] is None
    assert next(s for s in o["steps"] if s["id"] == "finanza")["state"] == "todo"
    monkeypatch.setenv("FINANZA_COMPTES", "aucun")
    assert [s["id"] for s in c.get("/api/onboarding").json()["steps"]] == ["profil", "securite", "comptes", "auto"]


def test_theme_garde(tmp_path):
    c = _client(tmp_path)
    assert c.get("/api/health").json()["theme"] == ""                     # aucun choix : l'appareil garde le sien
    assert c.put("/api/profile", json={"theme": "glass"}).json()["theme"] == "glass" == c.get("/api/health").json()["theme"]
    assert c.put("/api/profile", json={"theme": "rose"}).status_code == 422
