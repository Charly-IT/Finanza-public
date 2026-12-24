"""Prime d'activité (France) : barème, seuil des apprentis, montant net social lu sur la fiche. Montants inventés."""
import pytest
from fastapi.testclient import TestClient

from finanza import paie, pays
from finanza.aides import bonus
from finanza.api import create_app
from tests.test_sources import fake

B = pays.rules()["countries"]["FR"]["aids"]["prime"]


@pytest.fixture
def app(tmp_path):
    a = create_app(str(tmp_path / "f.db"), lock=False, defaults=False)
    a.state.sources.get = fake
    return a


def _slips(w, rows):
    for m, body in rows:
        assert w.post("/api/paie", json={"month": m, "paid": 100, **body}).status_code == 200


def test_bareme():
    assert bonus(500, B) == 0 and bonus(B["smic"], B) == B["bonus_smic"] and bonus(5000, B) == B["bonus_max"]
    assert B["bonus_smic"] < bonus(1550, B) < B["bonus_max"] and 0 < bonus(1000, B) < B["bonus_smic"]


def test_prime_selon_la_situation(app):
    w = TestClient(app)
    assert w.get("/api/paie/aide").json() is None                                     # aucune fiche
    _slips(w, [("2026-05", {"social": 4000}), ("2026-07", {"social": 1000}), ("2026-08", {"social": "1 200,00"}), ("2026-09", {"social": 1400})])
    r = w.get("/api/paie/aide").json()                                                # les trois dernières fiches seulement
    want = 638.28 + .5985 * 1200 + 185.75 * (1200 - 709.18) / (1442.40 - 709.18) - 1200
    assert (r["status"], r["amount"], r["income"], r["approx"]) == ("oui", round(want, 2), 1200, False)
    r = w.put("/api/paie/aide", json={"loge": True}).json()
    assert r["amount"] == round(want - 76.59, 2)
    r = w.put("/api/paie/aide", json={"apprenti": True}).json()                       # chaque mois doit dépasser le seuil
    assert r["status"] == "seuil" and r["low"] == ["2026-07"] and r["amount"] and r["situation"] == {"seul": True, "apprenti": True, "loge": True}
    r = w.put("/api/paie/aide", json={"seul": False}).json()
    assert r["status"] == "inconnu" and r["amount"] is None
    w.put("/api/profile", json={"country": "BE"})
    assert w.get("/api/paie/aide").json() is None


def test_revenu_trop_haut_ou_approche(app):
    w = TestClient(app)
    _slips(w, [("2026-08", {"net": 1300, "tax": 0}), ("2026-09", {"paid": 1250, "tax": 50})])
    r = w.get("/api/paie/aide").json()
    assert r["approx"] and [m["income"] for m in r["months"]] == [1300, 1300]
    fid = w.get("/api/paie").json()["slips"][0]["id"]
    assert w.put(f"/api/paie/{fid}", json={"social": 9000}).status_code == 200 and w.get("/api/paie/aide").json() is None
    assert w.put(f"/api/paie/{fid}", json={"social": ""}).status_code == 200 and w.get("/api/paie/aide").json()["approx"]


def test_net_social_lu_sur_la_fiche():
    text = """BULLETIN DE PAIE   Période du 01/09/2026 au 30/09/2026
SALAIRE BRUT                                2 180,00
Montant net social                          1 725,40
NET À PAYER AVANT IMPÔT SUR LE REVENU       1 700,00
Impôt sur le revenu prélevé à la source  1 700,00  3,50 %   59,50
NET PAYÉ EN EUROS                           1 640,50"""
    r = paie.parse([text])
    assert (r["social"], r["net"], r["paid"], r["month"]) == (1725.4, 1700, 1640.5, "2026-09")
    assert "social" not in paie.parse([text.replace("Montant net social ", "Cumul annuel net social ")])
