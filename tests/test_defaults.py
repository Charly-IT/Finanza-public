"""Installation neuve : tout est réglé d'office, une installation existante n'est jamais touchée."""
import base64

from fastapi.testclient import TestClient

from finanza.api import create_app
from finanza.defaults import SOURCES

CSV = "Date;Libellé;Montant\n18/12/2026;CB CARREFOUR CITY;-23,40\n17/12/2026;UBER EATS PARIS;-18,00\n16/12/2026;UBER TRIP;-9,50\n".encode()


def test_installation_neuve_prete(tmp_path):
    c = TestClient(create_app(tmp_path / "f.db", lock=False))
    src = {s["id"]: s["installed"] for s in c.get("/api/sources").json()}
    assert all(src[s] for s in SOURCES)
    cats = {x["name"]: x["id"] for x in c.get("/api/budget/categories").json()["items"]}
    assert {"Courses", "Restaurants", "Transports", "Salaire"} <= set(cats)
    c.post("/api/budget/import", json={"data": base64.b64encode(CSV).decode()})
    tx = {t["label"]: t["cat"] for t in c.get("/api/budget/tx").json()["items"]}
    now = {x["id"]: x for x in c.get("/api/budget/categories").json()["items"]}                # le détail arrive sous les catégories de départ
    assert [(now[tx[k]]["name"], now[tx[k]]["parent"]) for k in ("CB CARREFOUR CITY", "UBER EATS PARIS", "UBER TRIP")] == [
        ("Supermarché", cats["Courses"]), ("Livraison de repas", cats["Restaurants"]), ("Taxi et VTC", cats["Transports"])]
    assert len(now) == len(cats) + 3 and c.get("/api/budget/rules").json() == []
    kinds = sorted(r["kind"] for r in c.get("/api/alerts").json()["rules"])
    assert kinds == ["avis", "budget", "dca", "fiscal", "objectif", "paye", "semaine", "soldes"]
    assert len(c.get("/api/pages").json()) == 5


def test_installation_existante_intacte(tmp_path):
    c = TestClient(create_app(tmp_path / "f.db", lock=False, defaults=False))
    c.get("/api/pages")
    c2 = TestClient(create_app(tmp_path / "f.db", lock=False))                # mise à jour : rien n'est ajouté
    assert not any(s["installed"] for s in c2.get("/api/sources").json())
    assert c2.get("/api/budget/categories").json()["items"] == []
