"""Mises à jour : lecture de la dernière version publiée sur GitHub (sans réseau)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from finanza import updater as up  # noqa: E402
from finanza.db import Database  # noqa: E402

REL = {"tag_name": "v9.1.0", "body": "Nouveautés", "html_url": "https://github.com/x/y/releases/tag/v9.1.0",
       "assets": [{"name": "Finanza-Setup-9.1.0.exe", "size": 10,
                   "browser_download_url": f"https://github.com/{up.REPO}/releases/download/v9.1.0/Finanza-Setup-9.1.0.exe",
                   "digest": "sha256:" + "a" * 64}]}


def test_versions():
    assert up.newer("v0.10.0", "0.9.9") and not up.newer("0.1.0", "0.1.0") and not up.newer("bad", "0.1.0")


def test_status_detects_new_version_and_caches(tmp_path, monkeypatch):
    calls = []
    u = up.Updater(Database(tmp_path / "u.db"), get=lambda url: calls.append(url) or REL)
    st = u.status()
    assert st["available"] and st["latest"] == "9.1.0" and st["notes"] == "Nouveautés"
    monkeypatch.delenv("FINANZA_INSTALLED", raising=False)
    assert st["can_install"] is False                       # pas une version installée : lien de téléchargement seulement
    u.status()
    assert len(calls) == 1                                  # une seule question à GitHub toutes les 6 h


def test_offline_keeps_last_answer(tmp_path):
    db = Database(tmp_path / "u.db")
    up.Updater(db, get=lambda url: REL).status()

    def down(url):
        raise OSError("hors ligne")
    st = up.Updater(db, get=down).status(force=True)
    assert st["available"] and st["error"]


def test_install_refused_outside_installed_version(tmp_path, monkeypatch):
    monkeypatch.delenv("FINANZA_INSTALLED", raising=False)
    u = up.Updater(Database(tmp_path / "u.db"), get=lambda url: REL)
    with pytest.raises(ValueError, match="version installée"):
        u.install()
