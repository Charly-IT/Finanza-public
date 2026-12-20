"""Sauvegardes : copie du jour, copies manuelles, export / import, restauration (sécurité jamais touchée)."""
from fastapi.testclient import TestClient

from finanza.api import create_app


def _c(tmp_path):
    return TestClient(create_app(str(tmp_path / "d" / "finanza.db"), lock=False))


def test_copie_du_jour_et_menage(tmp_path):
    app = create_app(str(tmp_path / "d" / "finanza.db"), lock=False)
    bk = app.state.backups
    assert bk.auto() and bk.auto() is None                 # une seule par jour
    import datetime as d
    for i in range(35):
        (bk.folder / f"finanza-{d.date(2020, 1, 1) + d.timedelta(days=i)}.db").write_bytes(b"x")
    (bk.folder / "autre.db").write_bytes(b"x")
    import os
    os.remove(next(bk.folder.glob(f"finanza-{__import__('datetime').date.today()}.db")))
    bk.auto()
    autos = [p for p in bk.folder.glob("finanza-????-??-??.db")]
    assert len(autos) == 30 and not (bk.folder / "finanza-2020-01-01.db").exists() and (bk.folder / "autre.db").exists()


def test_export_import(tmp_path):
    c = _c(tmp_path)
    c.put("/api/profile", json={"name": "Alex", "currency": "EUR"})
    c.post("/api/accounts", json={"name": "Livret A", "type": "livret", "balance": 1000})
    app = c.app
    app.state.backups.db.kv_set("sec_pin", "secret")
    r = c.get("/api/export")
    assert "attachment" in r.headers["content-disposition"]
    doc = r.json()
    assert doc["app"] == "Finanza" and "sec_pin" not in doc["data"] and doc["data"]["profile"]["name"] == "Alex"
    c.post("/api/accounts", json={"name": "En trop", "type": "courant"})
    r = c.post("/api/import", json=doc)
    assert r.status_code == 200
    assert [a["name"] for a in c.get("/api/accounts").json()] == ["Livret A"]
    assert app.state.backups.db.kv_get("sec_pin") == "secret"          # le code du PC est gardé
    kinds = [b["kind"] for b in c.get("/api/backups").json()["items"]]
    assert "Avant restauration" in kinds
    assert c.post("/api/import", json={"app": "Autre", "data": {}}).status_code == 422
    assert c.post("/api/import", json={"app": "Finanza", "format": 9, "data": {"a": 1}}).status_code == 422


def test_restaurer_une_copie(tmp_path):
    c = _c(tmp_path)
    c.post("/api/accounts", json={"name": "Courant", "type": "courant", "balance": 50})
    name = c.post("/api/backups").json()["items"][0]["name"]
    assert name.endswith("-manuel.db")
    c.post("/api/accounts", json={"name": "Après", "type": "courant"})
    assert c.post(f"/api/backups/{name}/restore").json()["restored"] >= 1
    assert [a["name"] for a in c.get("/api/accounts").json()] == ["Courant"]
    assert c.post("/api/backups/..%2Fx/restore").status_code in (404, 405, 422)
    assert c.post("/api/backups/finanza-2020-01-01.db/restore").status_code == 404
    assert len(c.delete(f"/api/backups/{name}").json()["items"]) >= 1
