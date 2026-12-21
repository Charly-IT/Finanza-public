from fastapi.testclient import TestClient

from finanza.api import create_app
from finanza import pays


def test_pays_et_profil(tmp_path):
    c = TestClient(create_app(str(tmp_path / "f.db"), lock=False))
    assert c.get("/api/profile").json()["country"] == "FR"
    assert any(x["code"] == "CH" for x in c.get("/api/pays").json())
    p = c.put("/api/profile", json={"country": "CH"}).json()
    assert p["country"] == "CH" and p["currency"] == "CHF"                 # la devise suit le pays
    assert c.put("/api/profile", json={"country": "XX"}).status_code == 422
    assert c.put("/api/profile", json={"lang": "zz"}).status_code == 422
    assert c.put("/api/profile", json={"lang": "de"}).json()["lang"] == "de"
    fr = pays.country("FR")
    assert fr["regulated"][0]["name"] == "Livret A" and fr["taxes"]["livret"]["rate"] == 0


def test_taux_auto_et_retour(tmp_path, monkeypatch):
    from finanza.sources import Sources
    monkeypatch.setattr(Sources, "cagr", lambda self, sym, years=10: 12.0)
    c = TestClient(create_app(str(tmp_path / "f.db"), lock=False))
    s = c.get("/api/projection").json()["settings"]
    assert s["rates"]["livret"] == 1.7 and s["rates"]["bourse"] == 7.0 and s["own_rates"] == []         # plafond de prudence
    s = c.put("/api/projection", json={"rates": {"bourse": 4}}).json()["settings"]
    assert s["rates"]["bourse"] == 4 and s["own_rates"] == ["bourse"]
    s = c.put("/api/projection", json={"rates": {"bourse": ""}}).json()["settings"]
    assert s["rates"]["bourse"] == 7.0 and s["own_rates"] == []


def test_regles_par_pays_et_mise_a_jour(tmp_path):
    import json
    from finanza.db import Database
    db = Database(str(tmp_path / "r.db"))
    assert pays.country("DE")["taxes"]["bourse"]["rate"] == 26.375 and pays.country("IT")["taxes"]["crypto"]["rate"] == 33
    assert pays.country("NL")["drag"]["bourse"] == 2.16 and not pays.country("AT")["detailed"]
    doc = json.loads(json.dumps(pays._BUNDLED))
    doc["version"] = "2099-01-01"
    doc["countries"]["FR"]["regulated"][0]["rate"] = 3.0
    assert pays.refresh(db, lambda url: json.dumps(doc)) == "2099-01-01"
    assert pays.country("FR")["regulated"][0]["rate"] == 3.0                     # nouvelle loi appliquée sans mise à jour
    bad = json.loads(json.dumps(doc)); bad["countries"]["FR"]["taxes"]["bourse"]["rate"] = 500
    db.cache_clear("pays:")
    pays.refresh(db, lambda url: json.dumps(bad))                                  # valeur absurde : refusée
    assert pays.country("FR")["regulated"][0]["rate"] == 1.7
    db.cache_clear("pays:")
    pays.refresh(db, lambda url: (_ for _ in ()).throw(OSError()))               # hors ligne : règles livrées
    assert pays.rules()["version"] == pays._BUNDLED["version"]


def test_projection_apres_impot(tmp_path, monkeypatch):
    from finanza.sources import Sources
    monkeypatch.setattr(Sources, "cagr", lambda self, sym, years=10: 6.0)
    c = TestClient(create_app(str(tmp_path / "f.db"), lock=False))
    c.post("/api/accounts", json={"name": "CTO", "type": "bourse", "balance": 10000})
    p = c.get("/api/projection?years=10").json()
    gain = 10000 * 1.06 ** 10 - 10000
    assert abs(p["tax"] - gain * 0.314) < 2 and abs(p["after_tax"] - (p["end"]["nominal"] - p["tax"])) < 1
    c.put("/api/profile", json={"country": "CH"})
    assert c.get("/api/projection?years=10").json()["tax"] in (None, 0)
