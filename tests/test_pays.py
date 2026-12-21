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
    assert c.put("/api/profile", json={"lang": "de"}).status_code == 422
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
