"""Structure : démarrage, verrou, pages et dispositions."""
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from finanza.api import create_app, host_allowed  # noqa: E402


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(str(tmp_path / "f.db"), lock=False))


def test_fresh_install_has_default_dashboards(client):
    assert client.get("/api/health").json()["ok"]
    pages = client.get("/api/pages").json()
    assert [p["name"] for p in pages] == ["Accueil", "Dépenses", "Épargne", "Placements", "Patrimoine"]
    for p in pages:
        cards = client.get(f"/api/cards/{p['id']}").json()
        assert cards and all(2 <= c["w"] <= 12 and 1 <= c["h"] <= 16 for c in cards)
        used = set()                                            # placement dense de la grille : aucun trou
        for c in cards:
            r = 0
            while True:
                spot = next((x for x in range(13 - c["w"]) if not any((r + i, x + j) in used for i in range(c["h"]) for j in range(c["w"]))), None)
                if spot is not None:
                    used |= {(r + i, spot + j) for i in range(c["h"]) for j in range(c["w"])}
                    break
                r += 1
        bottom = max(r for r, _ in used) + 1
        assert len(used) == 12 * bottom, p["name"]
    assert client.get("/api/layouts").json() == {}
    assert client.get("/api/pages/defaults").json() == {"missing": 0}
    assert client.get("/").status_code == 200


def test_default_dashboards_added_later(client):
    pages = client.get("/api/pages").json()
    for p in pages[1:]:
        client.delete(f"/api/pages/{p['id']}")
    client.post("/api/pages", json={"name": "dépenses", "icon": "grid"})        # même nom, vide : elle reçoit ses cartes
    home = client.get("/api/cards/accueil").json()
    client.delete(f"/api/cards/accueil/{home[0]['id']}")                         # l'accueil modifié n'est pas touché
    assert client.get("/api/pages/defaults").json() == {"missing": 4}
    r = client.post("/api/pages/defaults").json()
    assert r["added"] == 3 and r["filled"] == 1
    assert [p["name"] for p in r["pages"]] == ["Accueil", "dépenses", "Épargne", "Placements", "Patrimoine"]
    assert len(client.get("/api/cards/accueil").json()) == len(home) - 1
    assert client.get(f"/api/cards/{r['pages'][1]['id']}").json()
    assert client.post("/api/pages/defaults").json()["added"] == 0


def test_pages_add_rename_order_delete(client):
    for p in client.get("/api/pages").json()[1:]:
        client.delete(f"/api/pages/{p['id']}")
    a = client.post("/api/pages", json={"name": "  Épargne <b>", "icon": "coins"}).json()
    assert a["name"] == "Épargne b" and a["icon"] == "coins"
    assert client.put(f"/api/pages/{a['id']}", json={"name": "Coffre"}).json()["name"] == "Coffre"
    assert client.put(f"/api/pages/{a['id']}", json={"name": " "}).status_code == 422
    ids = [p["id"] for p in client.put("/api/pages/order", json={"ids": [a["id"], "accueil"]}).json()]
    assert ids == [a["id"], "accueil"]
    assert client.put("/api/pages/order", json={"ids": ["accueil"]}).status_code == 422
    client.put(f"/api/layouts/p-{a['id']}", json={"order": ["x"], "size": {"x": {"w": 6, "h": 3}}})
    assert len(client.delete(f"/api/pages/{a['id']}").json()) == 1
    assert client.get("/api/layouts").json() == {}
    assert client.delete("/api/pages/accueil").status_code == 422          # au moins une page


def test_lock_requires_code(tmp_path):
    c = TestClient(create_app(str(tmp_path / "f.db"), lock=True))
    assert c.get("/api/pages").status_code == 401
    assert c.get("/api/auth/status").json()["state"] == "setup"
    assert c.post("/api/auth/setup", json={"pin": "482913"}).status_code == 200
    assert c.get("/api/pages").status_code == 200


def test_foreign_host_refused(client):
    assert not host_allowed("evil.example.com", set(), False)
    assert host_allowed("pc.tailnet.ts.net", set(), False) and host_allowed("192.168.1.4:8765", set(), True)
    assert client.get("/api/health", headers={"host": "evil.example.com"}).status_code == 421
