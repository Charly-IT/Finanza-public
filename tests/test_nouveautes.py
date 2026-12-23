"""La fenêtre des nouveautés : montrée une fois après une mise à jour, jamais sur une première installation."""
import re
from pathlib import Path

from fastapi.testclient import TestClient

import finanza
from finanza.api import create_app
from finanza.db import Database
from finanza.updater import parse_version

WEB = Path(finanza.__file__).parent / "web"


def test_premiere_installation_rien_de_nouveau(tmp_path):
    c = TestClient(create_app(str(tmp_path / "f.db"), lock=False, background=False))
    assert c.get("/api/nouveautes").json() == {"seen": finanza.__version__}


def test_apres_une_mise_a_jour_une_seule_fois(tmp_path):
    TestClient(create_app(str(tmp_path / "f.db"), lock=False, background=False)).get("/api/pages")
    Database(tmp_path / "f.db").kv_set("seen_version", None)          # données d'une version qui ne connaissait pas cette fenêtre
    c = TestClient(create_app(str(tmp_path / "f.db"), lock=False, background=False))
    assert c.get("/api/nouveautes").json() == {"seen": ""}
    c.post("/api/nouveautes/vu")
    assert c.get("/api/nouveautes").json() == {"seen": finanza.__version__}


def test_entrees_completes():
    """Chaque entrée a une version, deux dessins connus, et des parties de trois points dont l'icône existe."""
    js, app = (WEB / "nouveautes.js").read_text(encoding="utf-8"), (WEB / "app.js").read_text(encoding="utf-8")
    vs = re.findall(r'\{ v: "(\d+\.\d+\.\d+)"', js)
    assert vs and [parse_version(v) for v in vs] == sorted((parse_version(v) for v in vs), reverse=True)
    arts = set(re.findall(r"^  (\w+): `", js[js.index("const NV_ART"):], re.M))
    for art in re.findall(r"art: \[\[(.+?)\]\]", js):
        assert len(ks := re.findall(r'(?:^|\[)"(\w+)"', art)) == 2 and set(ks) <= arts
    icones = set(re.findall(r"^  (\w+): '", app, re.M))
    points = [re.findall(r'\["(\w+)", "', x) for x in re.findall(r"\n      l: (\[\[.+?\]\])", js, re.S)]
    assert points and all(len(p) == 3 and set(p) <= icones for p in points)
