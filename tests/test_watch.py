"""Dossier surveillé : import automatique des relevés et mise à jour du solde."""
import os
import time

from fastapi.testclient import TestClient

from finanza.api import create_app

BNP = """Compte de chèques ****0000;Solde au 19/12/2026;1 850,00
Date operation;Categorie operation;Sous Categorie operation;Libelle operation;Montant operation
19/12/2026;;;CARTE X0000 LIDL;-29,94
18/12/2026;;;VIR SEPA RECU SALAIRE;2450,00
""".encode("cp1252")


def test_dossier_surveille(tmp_path):
    c = TestClient(create_app(str(tmp_path / "f.db"), lock=False))
    d = tmp_path / "Telechargements"
    d.mkdir()
    (d / "ancien-releve.csv").write_bytes(BNP.replace(b"LIDL", b"VIEUX"))
    (d / "photo.txt").write_text("rien à voir")
    acc = c.post("/api/accounts", json={"name": "Courant", "type": "courant", "balance": 1000, "date": "2026-12-01"}).json()
    assert c.post("/api/watch", json={"folder": str(d / "absent"), "account": acc["id"]}).status_code == 422
    pv = c.post("/api/watch/preview", json={"folder": str(d)}).json()
    assert [f["name"] for f in pv["files"]] == ["ancien-releve.csv"] and pv["files"][0]["balance"]["amount"] == 1850
    st = c.post("/api/watch", json={"folder": str(d), "account": acc["id"]}).json()   # fichiers déjà là : ignorés
    assert len(st["rules"]) == 1 and st["log"] == []
    (d / "E0001234.csv").write_bytes(BNP)
    r = c.post("/api/watch/scan").json()
    assert r["added"] == 2 and r["log"][0]["balance"] == 1850
    assert c.get(f"/api/accounts/{acc['id']}").json()["balance"] == 1850
    assert c.post("/api/watch/scan").json()["added"] == 0                       # pas deux fois
    (d / "copie.csv").write_bytes(BNP + b"\n")                                     # même relevé, autre fichier
    assert c.post("/api/watch/scan").json()["added"] == 0
    assert len(c.get("/api/budget/tx").json()["items"]) == 2
    assert (d / "E0001234.csv").exists()                                          # rien n'est supprimé
