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
    assert p["milestones"][0] == {"amount": 10000, "year": p["series"][1]["year"]}
    assert c.put("/api/projection", json={"rates": {"bourse": 90}}).status_code == 422
    assert c.put("/api/projection", json={"years": 0}).status_code == 422
    c.put("/api/projection", json={"accounts": {cc["id"]: {"rate": 1}}})
    acc = next(a for a in c.get("/api/projection").json()["accounts"] if a["id"] == cc["id"])
    assert acc["rate"] == 1 and acc["own_rate"]
