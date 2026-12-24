"""Tableaux de bord : cartes connues des deux côtés, photo de fond, échéances qui concernent l'utilisateur."""
import base64
import re
from pathlib import Path

from fastapi.testclient import TestClient

from finanza import accounts, workspace
from finanza.api import create_app
from finanza.db import LOCAL

WEB = Path(accounts.__file__).parent / "web"
WEBP = b"RIFF\x24\x00\x00\x00WEBP" + b"\x01" * 40


def test_chaque_carte_de_l_interface_peut_s_ajouter():
    """Une carte proposée par « Ajouter une carte » mais inconnue du serveur ne pourrait pas être posée."""
    js = "\n".join(p.read_text(encoding="utf-8") for p in WEB.glob("*.js"))
    lists = re.findall(r"CD_ORDER(?:\.push\(|\.unshift\(|\s*=\s*\[)([^)\]]*)", js)
    offered = {t for l in lists for t in re.findall(r'"([a-z0-9-]+)"', l)}
    offered |= set(re.findall(r'^  "?([a-z0-9-]+)"?: \{', re.search(r"const SR_CARDS = \{(.*?)^\};", js, re.S | re.M)[1], re.M))
    assert len(offered) > 30 and offered <= set(accounts.CARD_TYPES), offered - set(accounts.CARD_TYPES)
    defaults = {t for _, _, _, cards in workspace.DASHBOARDS for t, _, _ in cards}
    assert defaults <= set(accounts.CARD_TYPES) and defaults <= offered, defaults - offered


def test_photo_de_fond(tmp_path):
    c = TestClient(create_app(str(tmp_path / "f.db"), lock=False))
    put = lambda raw, **k: c.put("/api/fond", json={"data": base64.b64encode(raw).decode(), **k})                # noqa: E731
    assert c.get("/api/health").json()["fond"] is None and c.get("/api/fond").status_code == 404
    f = put(WEBP, dim=30).json()
    assert f["d"] == 30 and c.get("/api/health").json()["fond"] == f
    r = c.get(f"/api/fond?v={f['v']}")
    assert r.content == WEBP and r.headers["content-type"] == "image/webp" and "immutable" in r.headers["cache-control"]
    assert c.get("/api/health").headers["cache-control"] == "no-store"
    g = put(b"\xff\xd8\xff" + b"0" * 30, dim=500).json()                                                          # une seule photo gardée ; assombrie à 85 % au plus
    assert g["d"] == 85 and c.get("/api/fond").headers["content-type"] == "image/jpeg" and len(list(tmp_path.glob("fond-*"))) == 1
    for bad in (b"", b"<svg onload=x>", b"GIF89a", b"MZ\x90"):
        assert put(bad).status_code == 422
    assert put(WEBP + b"0" * 1_500_001).status_code == 422 and c.put("/api/fond", json={"data": "%%"}).status_code == 422
    assert c.get("/api/health").json()["fond"] == g                                                                # un refus garde la photo en place
    assert "fond".startswith(LOCAL)                                                                                # reste sur ce PC : jamais synchronisée
    (tmp_path / f"fond-{g['v']}.jpg").unlink()
    assert c.get("/api/health").json()["fond"] is None                                                             # fichier disparu : fond d'origine
    put(WEBP)
    assert c.delete("/api/fond").status_code == 200 and not list(tmp_path.glob("fond-*")) and c.get("/api/health").json()["fond"] is None


def test_echeances_qui_concernent_l_utilisateur(tmp_path):
    c = TestClient(create_app(str(tmp_path / "f.db"), lock=False))
    per = lambda: next(x for x in c.get("/api/impots").json()["items"] if x["key"].endswith(":per"))                 # noqa: E731
    assert not per()["mine"]                                                                                         # aucun plan de retraite : la date reste au calendrier, sans rappel
    c.post("/api/accounts", json={"name": "PER", "type": "retraite", "balance": 100})
    assert per()["mine"]
