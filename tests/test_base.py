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


def test_fresh_install_has_one_empty_page(client):
    assert client.get("/api/health").json()["ok"]
    assert client.get("/api/pages").json() == [{"id": "accueil", "name": "Accueil", "icon": "home"}]
    assert client.get("/api/layouts").json() == {}
    assert client.get("/").status_code == 200


def test_pages_add_rename_order_delete(client):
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
