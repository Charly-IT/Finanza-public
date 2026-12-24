"""Compte facultatif : rien ne part sans compte, jamais de donnée financière, jamais le mot de passe."""
import json

import pytest
from fastapi.testclient import TestClient

from finanza import compte as cp
from finanza.api import create_app

OK = {"jeton": "a" * 64, "compte": {"pseudo": "Lea", "email": None, "cree_le": "2026-12-22"}}


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("FINANZA_COMPTES", "https://comptes.example.org")
    a = create_app(str(tmp_path / "f.db"), lock=False)
    a.sent = []

    def http(method, path, body, token=""):
        if path.startswith("/v1/donnees"):                                  # données chiffrées : voir test_donnees.py
            raise cp.Absent("Introuvable.")
        a.sent.append((method, path, body, token))
        return OK
    a.state.compte.http = http
    return a


def test_eteint_tant_que_le_serveur_n_existe_pas(tmp_path, monkeypatch):
    for u in ("", "http://ailleurs.example.org", "file:///x"):
        monkeypatch.setenv("FINANZA_COMPTES", u)
        c = TestClient(create_app(str(tmp_path / "f.db"), lock=False))
        assert c.get("/api/health").json()["comptes"] is False and c.get("/api/compte").json()["enabled"] is False
        assert c.post("/api/compte/connexion", json={"pseudo": "Lea", "password": "x" * 12}).status_code == 422


def test_sans_compte_rien_ne_part(app):
    assert app.state.compte.tick() is False and app.sent == []


def test_ce_qui_part(app):
    c = TestClient(app)
    c.put("/api/profile", json={"name": "Prudence", "country": "BE"})
    c.post("/api/accounts", json={"name": "Compte Secret", "type": "courant", "balance": 98765})
    b = {"pseudo": "Lea", "password": "un mot de passe", "email": "lea@example.org"}
    assert c.post("/api/compte/inscription", json=b).status_code == 422 and not app.sent                 # sans accord
    assert c.post("/api/compte/inscription", json={**b, "accord": True, "password": "court"}).status_code == 422 and not app.sent
    r = c.post("/api/compte/inscription", json={**b, "accord": True})
    assert r.status_code == 200 and "a" * 64 not in r.text                                               # le jeton reste côté serveur local
    app.state.compte.v.put(cp.NOM, {**app.state.compte._doc(), "jour": "2000-01-01"})
    assert app.state.compte.tick() is True and app.state.compte.tick() is False                         # une fois par jour
    assert set(app.sent[0][2]) == {"pseudo", "cle", "email", "accord", "langue", "pays", "version", "systeme"}
    assert set(app.sent[1][2]) == {"langue", "pays", "version", "systeme"} and app.sent[1][3] == "a" * 64
    txt = json.dumps(app.sent)
    for private in ("Prudence", "Secret", "98765", "un mot de passe"):
        assert private not in txt, private


def test_jeton_jamais_exporte_et_deconnexion(app):
    c = TestClient(app)
    c.post("/api/compte/connexion", json={"pseudo": "Lea", "password": "un mot de passe"})
    from finanza.backups import _private
    from finanza.vault import KEY
    assert _private(KEY)                                    # le coffre n'est ni exporté, ni écrasé par une restauration

    def dehors(*a, **k):
        raise PermissionError("Connecte-toi.")
    app.state.compte.http = dehors
    assert c.post("/api/compte/email", json={"email": ""}).status_code == 422
    assert c.get("/api/compte").json()["account"] is None

    def panne(*a, **k):
        raise cp.Hors("panne")
    app.state.compte.http = lambda *a, **k: OK
    c.post("/api/compte/connexion", json={"pseudo": "Lea", "password": "un mot de passe"})
    app.state.compte.http = panne
    assert c.request("DELETE", "/api/compte").status_code == 422 and c.get("/api/compte").json()["account"]     # pas supprimé : on ne le prétend pas
    assert c.delete("/api/compte/session").json()["account"] is None


def test_meme_cle_que_la_page_admin(tmp_path):
    """La page admin (navigateur) et l'app dérivent la même clé, et la page referme la boîte des données comme l'app l'attend."""
    import shutil
    import subprocess
    from pathlib import Path

    from finanza import donnees as dn
    page = (Path(cp.__file__).parents[2] / "comptes" / "src" / "admin.html").read_text("utf-8")
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js absent")
    fonctions = page[page.index("const oct="):page.index("const jour=")]
    cle, vieux, neuf = b"k" * 32, "ancien mot de passe é", "nouveau mot de passe"
    boite = dn.enfermer(dn.cle_mdp("Patron", vieux), "mdp", "Patron", cle)
    f = tmp_path / "page.mjs"
    f.write_text(f"const api=async()=>({{mdp:{json.dumps(boite)}}});{fonctions}\n"
                 f"console.log(JSON.stringify([await cle(' Patron',{json.dumps(vieux)}),await refermer('Patron',{json.dumps(vieux)},{json.dumps(neuf)}),await refermer('Patron','faux',{json.dumps(neuf)})]))", encoding="utf-8")
    r = subprocess.run([node, str(f)], capture_output=True, timeout=60)
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")[-800:]
    k, b, rate = json.loads(r.stdout)
    assert k == cp.derive("patron", vieux) and dn.rouvrir(dn.cle_mdp("patron", neuf), "mdp", "patron", b) == cle and rate is None
