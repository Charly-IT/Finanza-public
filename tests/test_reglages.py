"""Les Réglages : l'état de chacun en une seule lecture, les seuils des alertes, et des liens qui mènent tous à un écran."""
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import finanza
from finanza import updater as up
from finanza.api import create_app
from finanza.db import Database

ROOT = Path(finanza.__file__).parent
WEB = ROOT / "web"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    return TestClient(create_app(str(tmp_path / "f.db"), lock=False, background=False))


def test_l_accueil_dit_ou_en_est_chaque_reglage(client, monkeypatch):
    import urllib.request

    def internet(*a, **k):
        raise AssertionError("l'accueil des Réglages ne doit rien demander à Internet")
    monkeypatch.setattr(urllib.request, "urlopen", internet)
    client.app.state.sources.get = internet
    s = client.get("/api/reglages").json()
    assert s["accounts"] == 0 and s["banks"] == [] and not s["bank_check"] and not s["imports"] and not s["sync"] and not s["sync_check"]
    assert s["backup"] is None and s["account"] is None and s["update"] == "" and s["passkeys"] == 0
    assert s["sources"] == sum(1 for x in client.get("/api/sources").json() if x["installed"]) > 0
    assert set(s["guide"]) == {"done", "total", "finished"} and s["guide"]["total"] > 0
    client.post("/api/accounts", json={"name": "Compte courant", "type": "courant", "balance": 10})
    for r in client.get("/api/alerts").json()["rules"]:
        client.put(f"/api/alerts/{r['id']}", json={"on": False})
    assert client.post("/api/backups").status_code == 200
    s = client.get("/api/reglages").json()
    assert s["accounts"] == 1 and s["alerts"] is False and s["backup"] > 0
    client.post("/api/alerts", json={"kind": "budget"})
    assert client.get("/api/reglages").json()["alerts"] is True


def test_nouvelle_version_deja_reperee(tmp_path):
    u = up.Updater(Database(tmp_path / "u.db"), get=lambda url: {"tag_name": "v99.1.0", "body": "", "html_url": "https://github.com/x", "assets": []})
    assert u.known() == ""                                             # rien n'a encore été demandé à GitHub
    u.status()
    assert u.known() == "99.1.0"


def test_un_seuil_se_change_sur_place(client):
    def rule(k):
        return next(r for r in client.get("/api/alerts").json()["rules"] if r["kind"] == k)
    for kind, key, good, bad in (("soldes", "days", 45, (0.5, 366, "x")), ("fiscal", "days", 60, (61, -3)), ("budget", "pct", 80, (9, 301))):
        rid = next((r["id"] for r in client.get("/api/alerts").json()["rules"] if r["kind"] == kind), None)
        if not rid:
            client.post("/api/alerts", json={"kind": kind})
            rid = rule(kind)["id"]
        assert client.put(f"/api/alerts/{rid}", json={key: good}).status_code == 200 and rule(kind)[key] == good
        for v in bad:
            assert client.put(f"/api/alerts/{rid}", json={key: v}).status_code == 422, (kind, v)
        assert rule(kind)[key] == good                                 # refusé : l'ancien seuil reste
        client.put(f"/api/alerts/{rid}", json={"on": False})
        assert rule(kind)[key] == good and rule(kind)["on"] is False   # couper une alerte garde son seuil


def test_chaque_lien_mene_a_un_ecran():
    js = {f.name: f.read_text(encoding="utf-8") for f in WEB.glob("*.js")}
    bloc = re.search(r"^const RG = \{(.+?)^\};", js["reglages.js"], re.M | re.S).group(1)
    ecrans = dict(re.findall(r'^  (\w+): \["[^"]+", \(p\) => .*?(set\w+)\(p\)', bloc, re.M))
    assert len(ecrans) == bloc.count('["') >= 14
    for tab, dessin in ecrans.items():
        assert any(f"function {dessin}(" in s for s in js.values()), f"{tab} : {dessin} n'existe pas"
    tout = js | {str(f.relative_to(ROOT)): f.read_text(encoding="utf-8") for f in ROOT.rglob("*.py")} | {"index.html": (WEB / "index.html").read_text(encoding="utf-8")}
    vers = {(f, t) for f, s in tout.items() for t in re.findall(r"#/reglages/(\w+)", s)}
    assert not [x for x in vers if x[1] not in ecrans], "lien vers un écran qui n'existe pas"
    ouverts = {t for _, t in vers} | set(re.findall(r'rgLink\("(\w+)"', "".join(js.values())))
    assert set(ecrans) <= ouverts, "écran que rien n'ouvre"
