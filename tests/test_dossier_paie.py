"""Documents › Finanza › Fiches de paye : ce qu'on y dépose s'ajoute tout seul (fiches inventées)."""
import shutil
from pathlib import Path

import pytest

from finanza import paie
from finanza.db import Database
from finanza.paie import Payroll
from test_automatismes import SLIPS, _client, _pdf

A, B = _pdf(SLIPS[0][0]), _pdf(SLIPS[1][0])
BILL = _pdf("Facture numéro 12\nTotal 50,00 euros\nMerci de votre confiance et à bientôt")


@pytest.fixture
def pay(tmp_path, monkeypatch):
    monkeypatch.setenv("FINANZA_DOCUMENTS", str(tmp_path / "Documents"))
    return Payroll(Database(str(tmp_path / "f.db")))


def box(pay) -> Path:
    return Path(pay.box()["path"])


def test_dossier_cree_a_la_demande(pay, tmp_path):
    pay.scan()
    assert not (tmp_path / "Documents").exists() and pay.state()["box"]["ready"] is False      # rien n'est créé sans qu'il suive sa paye
    assert pay.open_box()["box"]["ready"] and box(pay) == tmp_path / "Documents" / "Finanza" / "Fiches de paye"


def test_dossier_cree_tout_seul_pour_qui_a_des_fiches(pay):
    pay.add({"month": "2026-10", "paid": 1500})
    pay.scan()
    assert box(pay).is_dir()
    shutil.rmtree(box(pay))
    pay.scan()
    assert not box(pay).exists() and pay.state()["box"]["ready"] is False                      # supprimé par lui : il ne revient pas
    assert pay.open_box()["box"]["ready"]


def test_nom_du_dossier_dans_sa_langue(pay):
    pay.lang = lambda: "en"
    pay.open_box()
    pay.lang = lambda: "de"
    assert box(pay).name == "Payslips" and pay.box()["ready"]                                  # changer de langue ne change pas de dossier


def test_fiches_deposees(pay):
    pay.open_box()
    (box(pay) / "2026").mkdir()
    (box(pay) / "novembre.pdf").write_bytes(A)
    (box(pay) / "2026" / "autre.PDF").write_bytes(B)
    (box(pay) / "2026" / "copie.pdf").write_bytes(B)                                           # la même fiche deux fois
    assert len(pay.scan()) == 2 and pay.scan() == []
    s = pay.state()
    assert len(s["slips"]) == 2 and all(x["auto"] and x["pdf"] for x in s["slips"]) and s["box"]["wait"] == []
    assert sorted(f.name for f in box(pay).rglob("*.*")) == ["autre.PDF", "copie.pdf", "novembre.pdf"]      # rien n'est déplacé
    pay.delete(s["slips"][0]["id"])
    assert pay.scan() == [] and len(pay.state()["slips"]) == 1                                 # supprimée dans Finanza : pas relue


def test_vieille_fiche_acceptee(pay):
    import os
    pay.open_box()
    f = box(pay) / "ancienne.pdf"
    f.write_bytes(A)
    os.utime(f, (1_500_000_000,) * 2)
    assert len(pay.scan()) == 1


def test_fichiers_non_lus(pay, monkeypatch):
    pay.open_box()
    for n, raw in (("facture.pdf", BILL), ("photo.jpg", b"x" * 50), ("desktop.ini", b"x"), ("~$bulletin.pdf", b"x"), ("abime.pdf", b"%PDF-1.4 rien")):
        (box(pay) / n).write_bytes(raw)
    assert pay.scan() == [] and pay.missed == 0
    got = {x["name"]: x for x in pay.state()["box"]["wait"]}
    assert set(got) == {"facture.pdf", "photo.jpg", "abime.pdf"}
    assert "ne ressemble pas" in got["facture.pdf"]["why"] and got["photo.jpg"]["pdf"] is False and "PDF" in got["photo.jpg"]["why"]
    pay.scan(), pay.scan()
    assert pay.missed == 3                                                                      # dit une fois, au troisième essai
    seen = []
    monkeypatch.setattr(paie, "pdf_text", lambda raw: seen.append(1) or ["x"])
    pay.scan()
    assert pay.missed == 0 and not seen
    monkeypatch.setattr(paie, "__version__", "99.0.0")
    pay.scan()
    assert len(seen) == 2 and pay.missed == 0                                                   # une version plus récente réessaie, sans le redire
    (box(pay) / "facture.pdf").unlink()
    pay.watch({"skip": got["photo.jpg"]["id"]})
    pay.scan()
    assert [x["name"] for x in pay.state()["box"]["wait"]] == ["abime.pdf"]


def test_verifier_puis_enregistrer(pay):
    pay.open_box()
    (box(pay) / "facture.pdf").write_bytes(BILL)
    pay.scan()
    k = pay.box()["wait"][0]["id"]
    with pytest.raises(ValueError, match="ne ressemble pas"):
        pay.read({"file": k})
    s = pay.add({"month": "2026-09", "paid": "1400,50", "file": k})
    assert s["box"]["wait"] == [] and s["slips"][0]["pdf"] and pay.pdf(s["slips"][0]["id"]) == BILL and pay.scan() == []


@pytest.mark.parametrize("bad", ["../f.db", "C:/Windows/win.ini", "0" * 24])
def test_jamais_un_chemin(pay, bad):
    pay.open_box()
    with pytest.raises(ValueError, match="plus dans le dossier"):
        pay.read({"file": bad})


def test_fichier_tenu_par_un_autre_programme(pay, monkeypatch):
    pay.open_box()
    (box(pay) / "novembre.pdf").write_bytes(A)
    real = Path.read_bytes
    monkeypatch.setattr(Path, "read_bytes", lambda self: (_ for _ in ()).throw(PermissionError()) if self.name == "novembre.pdf" else real(self))
    assert pay.scan() == [] and pay.box()["wait"] == []
    monkeypatch.setattr(Path, "read_bytes", real)
    assert len(pay.scan()) == 1


def test_routes(tmp_path, monkeypatch):
    monkeypatch.setenv("FINANZA_DOCUMENTS", str(tmp_path / "Documents"))
    monkeypatch.setattr("finanza.api.on_desktop", lambda: False)
    c = _client(tmp_path)
    s = c.post("/api/paie/dossier").json()
    (Path(s["box"]["path"]) / "novembre.pdf").write_bytes(A)
    assert c.post("/api/paie/dossier/lire").json() == {"added": 1}
    s = c.get("/api/paie").json()
    assert s["last"]["paid"] == 1580.60 and s["box"]["open"] is False
    assert c.post("/api/paie/dossier/ouvrir").status_code == 403                                 # serveur sans écran : aucune fenêtre
