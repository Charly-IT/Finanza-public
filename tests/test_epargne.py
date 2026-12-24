"""Épargne : mouvements des livrets, ce qu'ils rapportent, liste à faire, taux d'un produit réglementé."""
import datetime as dt

import pytest
from fastapi.testclient import TestClient

from finanza.api import create_app
from finanza.epargne import gaps


def d(n):
    return (dt.date.today() + dt.timedelta(days=n)).isoformat()


@pytest.fixture()
def c(tmp_path):
    a = create_app(str(tmp_path / "f.db"), lock=False)
    a.state.sources.get = lambda *x, **k: (_ for _ in ()).throw(AssertionError("aucun réseau"))
    return TestClient(a)


def compte(c, name="Livret A", balance=1000, date=-100, kind="livret"):
    return c.post("/api/accounts", json={"name": name, "type": kind, "balance": balance, "date": d(date)}).json()


# --- écarts entre deux soldes ----------------------------------------------------------------------------------------------------
def test_ecarts_sans_operation():
    assert gaps([("2026-03-01", 1000.0), ("2026-03-20", 1300.0), ("2026-04-02", 1250.0)], []) == [("2026-03-20", 300.0, False), ("2026-04-02", -50.0, False)]
    assert gaps([("2026-03-01", 1000.0)], []) == [] and gaps([], []) == []


def test_une_operation_explique_le_solde():
    pts = [("2026-03-01", 1000.0), ("2026-03-20", 1300.0)]
    assert gaps(pts, [("2026-03-15", 300.0)]) == []
    assert gaps(pts, [("2026-03-15", 200.0)]) == [("2026-03-20", 100.0, False)]          # il manque 100 €


def test_solde_en_retard_sur_l_operation():
    """La banque montre l'opération le 12, le solde ne bouge que le 15 : aucun faux mouvement."""
    pts = [("2026-03-10", 1000.0), ("2026-03-13", 1000.0), ("2026-03-15", 1300.0), ("2026-04-20", 1300.0)]
    assert gaps(pts, [("2026-03-12", 300.0)]) == []
    assert gaps(pts[:2], [("2026-03-12", 300.0)]) == []                                    # le prochain solde le dira
    assert gaps([("2026-03-10", 1000.0), ("2026-03-13", 1000.0), ("2026-04-20", 1000.0)], [("2026-03-12", 300.0)]) == [("2026-03-13", -300.0, False)]


def test_deux_vrais_mouvements_opposes_restent():
    assert len(gaps([("2026-03-01", 1000.0), ("2026-03-04", 1200.0), ("2026-03-08", 1000.0)], [])) == 2


def test_interets_reconnus_a_leur_taille():
    assert gaps([("2025-12-20", 2500.0), ("2025-12-31", 2538.21)], [])[0][2]                # ligne du 31 décembre
    assert gaps([("2026-05-01", 2500.0), ("2026-05-02", 2500.12)], [])[0][2]                # versés chaque jour
    assert not gaps([("2026-05-01", 2500.0), ("2026-05-20", 2650.55)], [])[0][2]
    assert not gaps([("2025-12-20", 2500.0), ("2025-12-31", 2600.0)], [])[0][2]             # somme ronde : un versement


# --- mouvements ------------------------------------------------------------------------------------------------------------------
def test_noter_un_mouvement(c):
    a = compte(c)
    r = c.post("/api/epargne/mouvements", json={"way": "ajout", "amount": "250,50", "name": "Prime", "date": d(-2)}).json()
    assert r["items"][0]["name"] == "Prime" and r["items"][0]["amount"] == 250.5 and r["items"][0]["kind"] == "note"
    r = c.post("/api/epargne/mouvements", json={"way": "retrait", "amount": 100, "date": d(-1)}).json()
    assert r["items"][0]["name"] == "Retrait" and r["items"][0]["amount"] == -100 and r["count"] == 2      # le solde suit : aucun écart en plus
    assert next(x for x in c.get("/api/accounts").json() if x["id"] == a["id"])["balance"] == 1150.5
    assert all(t["cat"] for t in c.get("/api/budget/tx").json()["items"])                                  # rangé hors dépenses
    for bad in ({"amount": 0}, {"amount": "abc"}, {"amount": 5, "date": "31/12"}):
        assert c.post("/api/epargne/mouvements", json={"way": "ajout", "date": d(0), **bad}).status_code == 422


def test_plusieurs_livrets_et_transfert(c):
    a, b = compte(c), compte(c, "LDDS", 500)
    assert c.post("/api/epargne/mouvements", json={"way": "ajout", "amount": 5, "date": d(0)}).status_code == 422       # lequel ?
    c.post("/api/epargne/mouvements", json={"way": "retrait", "amount": 200, "account": a["id"], "date": d(-1)})
    r = c.post("/api/epargne/mouvements", json={"way": "ajout", "amount": 200, "account": b["id"], "date": d(0)}).json()
    assert [x["kind"] for x in r["items"]] == ["transfert", "transfert"] and r["in"] == r["out"] == 0


def test_solde_mis_a_jour_a_la_main(c):
    a = compte(c)
    c.post(f"/api/accounts/{a['id']}/balance", json={"amount": 1400, "date": d(-1)})
    r = c.get("/api/epargne/mouvements").json()
    assert [(x["kind"], x["amount"], x["name"]) for x in r["items"]] == [("versement", 400, None)] and r["accounts"][0]["name"] == "Livret A"


def test_sans_livret(c):
    assert c.get("/api/epargne/mouvements").json()["accounts"] == []
    y = c.get("/api/epargne/rendement").json()
    assert y["total"] == 0 and y["rate"] is None and y["better"] is None


# --- rendement -------------------------------------------------------------------------------------------------------------------
def test_rendement_selon_le_nom_du_livret(c):
    a = compte(c, "Livret A", 2000)
    reg = {r["name"]: r["rate"] for r in c.get("/api/pays/courant").json()["regulated"]}
    y = c.get("/api/epargne/rendement").json()
    assert y["one"] == "Livret A" and y["rate"] == reg["Livret A"] and y["gain"] == round(2000 * reg["Livret A"] / 100, 2) and not y["taxed"]
    assert y["better"] == {"name": "LEP", "rate": reg["LEP"]}
    compte(c, "Mon LEP", 2000)
    y = c.get("/api/epargne/rendement").json()
    assert y["one"] is None and y["rate"] == round((reg["Livret A"] + reg["LEP"]) / 2, 2) and y["better"] is None      # il l'a déjà
    p = c.get("/api/projection").json()["settings"]
    c.put("/api/projection", json={"accounts": {**(p.get("accounts") or {}), a["id"]: {"rate": 4}}})
    assert c.get("/api/epargne/rendement").json()["rate"] == round((4 + reg["LEP"]) / 2, 2)                              # le taux saisi passe avant


# --- à faire ---------------------------------------------------------------------------------------------------------------------
def test_liste_a_faire(c):
    assert c.get("/api/afaire").json() == {"items": [], "done": 0}
    c.post("/api/afaire", json={"text": "Ouvrir   un PEA", "note": "ancienneté"})
    r = c.post("/api/afaire", json={"text": "Automatiser le virement", "done": True}).json()
    assert [x["text"] for x in r["items"]] == ["Ouvrir un PEA", "Automatiser le virement"] and r["done"] == 1
    i = r["items"][0]["id"]
    r = c.put(f"/api/afaire/{i}", json={"done": True}).json()
    assert r["done"] == 2 and all(x["done"] == d(0) for x in r["items"])
    assert c.put(f"/api/afaire/{i}", json={"done": False, "text": "Ouvrir un compte"}).json()["items"][0]["text"] == "Ouvrir un compte"
    assert c.post("/api/afaire", json={"text": "  "}).status_code == 422 and c.put("/api/afaire/x", json={}).status_code == 404
    assert len(c.delete(f"/api/afaire/{i}").json()["items"]) == 1 and c.delete(f"/api/afaire/{i}").status_code == 404
    for n in range(59):
        c.post("/api/afaire", json={"text": f"n{n}"})
    assert c.post("/api/afaire", json={"text": "de trop"}).status_code == 422


# --- plan du mois ----------------------------------------------------------------------------------------------------------------
def test_un_retrait_du_livret_n_est_pas_le_virement(c):
    """Sortir du livret la somme exacte que le plan demande d'y mettre ne coche pas l'étape."""
    a = compte(c, balance=100)
    c.put("/api/plan", json={"net": 1500, "living": 900, "cushion": 3000, "cushion_account": a["id"]})
    step = next(s for s in c.get("/api/plan").json()["steps"] if s["account"] == a["id"])
    c.post("/api/epargne/mouvements", json={"way": "retrait", "amount": step["amount"], "date": d(0)})
    assert not next(s for s in c.get("/api/plan").json()["steps"] if s["account"] == a["id"])["done"]
