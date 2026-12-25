"""Les tests importent Finanza depuis src/."""
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


@pytest.fixture(autouse=True, scope="session")
def _documents_a_part(tmp_path_factory):
    """Jamais le vrai dossier Documents."""
    os.environ["FINANZA_DOCUMENTS"] = str(tmp_path_factory.mktemp("documents"))


@pytest.fixture(autouse=True)
def _internet_hors_du_verrou(monkeypatch):
    """Jamais de lecture sur internet pendant que la base est tenue par une écriture : toute l'app attendrait la réponse."""
    from finanza.sources import Sources
    real, bad = Sources._call, []

    def call(self, sid, url, *a, **k):
        if self.db.lock._is_owned():
            bad.append(url)
        return real(self, sid, url, *a, **k)
    monkeypatch.setattr(Sources, "_call", call)
    yield
    assert not bad, f"source lue pendant que la base est bloquée : {bad[:3]}"
