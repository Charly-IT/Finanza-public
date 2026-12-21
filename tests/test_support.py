"""Signaler un problème : le rapport aide à corriger sans contenir de donnée personnelle."""
import json

from fastapi.testclient import TestClient

from finanza import support
from finanza.api import create_app


def test_rapport_sans_donnee_personnelle(tmp_path):
    support._LOG.clear()
    app = create_app(str(tmp_path / "f.db"), lock=False)
    c = TestClient(app, raise_server_exceptions=False)
    c.put("/api/profile", json={"name": "Prudence", "country": "BE"})
    c.post("/api/accounts", json={"name": "Compte Secret", "type": "courant", "balance": 98765})
    assert c.put("/api/projection", json={"rates": "Compte Secret 98765"}).status_code == 422      # erreur dont le message cite une donnée

    def boom(*a, **k):
        raise RuntimeError("Compte Secret 98765 chez " + str(tmp_path))
    app.state.sources.search = boom
    for _ in range(2):
        assert c.get("/api/sources/search?q=secret").status_code == 500
    r = c.get("/api/support").json()
    txt = json.dumps(r, ensure_ascii=False)
    for private in ("Prudence", "Secret", "secret", "98765", tmp_path.name, "Users", "home/"):
        assert private not in txt, private
    e = next(x for x in r["errors"] if x["type"] == "RuntimeError")
    assert e["n"] == 2 and e["where"].startswith("GET") and e["at"].endswith(tuple("0123456789")) and "api.py:" in e["at"]
    assert r["country"] == "BE" and r["issues"].startswith("https://github.com/")


def test_rapport_protege_par_le_code(tmp_path):
    assert TestClient(create_app(str(tmp_path / "f.db"), lock=True)).get("/api/support").status_code == 401
