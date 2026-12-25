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


def test_un_autre_lanceur_pose_la_version(tmp_path, monkeypatch):
    """Finanza lancé autrement que par l'installateur : le lanceur reçoit la version publiée, quand personne ne s'en sert."""
    monkeypatch.delenv("FINANZA_INSTALLED", raising=False)
    posees, u = [], up.Updater(Database(tmp_path / "u.db"), get=lambda url: REL)
    monkeypatch.setattr(up, "POSE", posees.append)
    st = u.status()
    assert st["can_install"] and st["quiet"] and not u.tick() and not posees               # quelqu'un vient de s'en servir
    u.last_use = 0
    assert u.tick() and posees == ["9.1.0"]
    u.job = {}
    assert not u.tick() and posees == ["9.1.0"] and not u.status()["quiet"]                  # elle n'a pas démarré : pas de nouvel essai avant trois jours

    def refus(v):
        raise ValueError("Bibliothèque manquante.")
    monkeypatch.setattr(up, "POSE", refus)
    u._install()
    assert u.job == {"step": "error", "error": "Bibliothèque manquante."}


# ---------- installation en arrière-plan ----------
class Fini:
    """Un installateur qui a terminé."""
    def wait(self, timeout=None):
        return 0


@pytest.fixture
def pose(tmp_path, monkeypatch):
    """Finanza installé, version 9.1.0 publiée. u.appels : ce qui est demandé à l'installateur ; u.disque : le code présent sur le disque."""
    import hashlib
    import io
    from types import SimpleNamespace
    monkeypatch.setattr(up, "installed", lambda: True)
    monkeypatch.setattr(up, "on_disk", lambda: etat.disque)
    monkeypatch.setattr(up.fenetres, "ouvertes", lambda data: etat.fenetres)
    monkeypatch.setattr(up.fenetres, "session_finit", lambda: False)
    etat = SimpleNamespace(disque=up.__version__, fenetres=[], contenu=b"installateur", runtime=True, telecharge=0, relais=[])
    sha = hashlib.sha256(etat.contenu).hexdigest()
    rel = {**REL, "assets": [{**REL["assets"][0], "digest": "sha256:" + sha}]}

    def ouvre(req, timeout=None):
        etat.telecharge += 1
        return io.BytesIO(etat.contenu)
    monkeypatch.setattr(up.urllib.request, "urlopen", ouvre)
    u = up.Updater(Database(tmp_path / "u.db"), get=lambda url: rel)
    u.etat, u.appels, u.last_use = etat, [], 0

    def setup(self, file, *args):
        self.appels.append(args)
        if "/MAJ=chaud" in args and etat.runtime:                    # mêmes bibliothèques : le code est remplacé
            etat.disque = "9.1.0"
        return Fini()
    monkeypatch.setattr(up.Updater, "_setup", setup)
    monkeypatch.setattr(up, "RELAIS", lambda how: etat.relais.append(how))
    return u


def test_posee_a_chaud_quand_personne_ne_s_en_sert(pose):
    pose.last_use = up.time.time()
    assert not pose.tick() and not pose.appels                       # quelqu'un s'en sert : elle est seulement téléchargée
    assert pose.etat.telecharge == 1 and pose.status()["quiet"]
    pose.last_use = 0
    assert pose.tick() and pose.etat.relais == ["relais"]
    assert pose.appels == [("/NOCLOSEAPPLICATIONS", "/MAJ=chaud")] and pose.etat.telecharge == 1
    assert pose.job == {}


def test_bibliotheques_changees_on_attend_la_fermeture(pose):
    pose.etat.runtime, pose.etat.fenetres = False, [42]
    assert not pose.tick() and not pose.etat.relais                  # une fenêtre est ouverte : on n'y touche pas
    assert not pose.tick() and len(pose.appels) == 1                 # et on ne réessaie pas toutes les cinq minutes
    pose.etat.fenetres = []
    assert pose.tick() and pose.etat.relais == ["arret"]
    assert pose.appels[-1] == ("/CLOSEAPPLICATIONS", "/RELANCE=fond")


def test_a_la_fermeture_rien_ne_se_rouvre(pose):
    pose.prepare()
    pose.etat.runtime = False
    pose.at_close()
    assert pose.appels[-1] == ("/CLOSEAPPLICATIONS", "/RELANCE=non")


def test_rien_a_la_fermeture_si_l_utilisateur_les_installe_lui_meme(pose):
    pose.prepare()
    pose.auto(False)
    pose.at_close()
    assert not pose.appels and not pose.tick() and not pose.status()["quiet"]


def test_bouton_la_fenetre_revient(pose):
    pose.etat.runtime, pose.etat.fenetres = False, [42]
    assert pose.install()["to"] == "9.1.0"
    for _ in range(200):
        if pose.etat.relais:
            break
        up.time.sleep(0.01)
    assert pose.appels[-1] == ("/CLOSEAPPLICATIONS", "/RELANCE=fenetre") and pose.etat.relais == ["arret"]


def test_version_qui_ne_demarre_pas_n_est_pas_reprise(pose):
    pose.prepare()
    (pose.data / "maj" / "refusee.txt").write_text("9.1.0", encoding="utf-8")
    assert not pose.tick() and not pose.appels
    pose.at_close()
    st = pose.status()
    assert not pose.appels and not st["quiet"] and st["can_install"]  # le bouton reste, la pastille le signale


def test_projet_renomme(pose):
    """Le projet change de nom sur GitHub : ses mises à jour passent toujours, celles d'un autre compte jamais."""
    pose.status()
    info = pose.db.cache_get("update:latest", 60)
    for nom, bon in ((up.REPO, True), (up.REPO.removesuffix("-public"), True), ("Quelqu-un/Finanza", False), (up.REPO + "-autre", False)):
        url = f"https://github.com/{nom}/releases/download/v9.1.0/{info['setup']['name']}"
        pose.db.cache_set("update:latest", {**info, "setup": {**info["setup"], "url": url}})
        if bon:
            assert pose.prepare()["version"] == "9.1.0"
        else:
            with pytest.raises(ValueError, match="refusée"):
                pose.prepare()


def test_installateur_modifie_refuse(pose):
    pose.etat.contenu = b"autre chose"
    with pytest.raises(ValueError, match="Empreinte"):
        pose.prepare()
    assert not list((pose.data / "maj").iterdir())
    pose.etat.contenu = b"installateur"
    f = pose.prepare()["file"]
    f.write_bytes(b"remplace")                                       # changé après coup : téléchargé de nouveau
    assert pose.prepare()["file"].read_bytes() == b"installateur" and pose.etat.telecharge == 3


def test_anciens_installateurs_effaces(pose):
    pose.prepare()
    vieux = pose.data / "maj" / f"Finanza-Setup-{up.__version__}.exe"
    vieux.write_bytes(b"x")
    pose._clean()
    assert [f.name for f in (pose.data / "maj").iterdir()] == ["Finanza-Setup-9.1.0.exe"]


# ---------- dossier d'une ancienne installation, à ranger ----------
@pytest.fixture
def a_plat(pose, monkeypatch):
    """La 9.1.0 vient d'être posée à chaud sur une installation d'avant la 1.15.1 : elle tourne, mais Python est encore à côté de Finanza.exe."""
    monkeypatch.setattr(up, "__version__", "9.1.0")
    monkeypatch.setattr(up, "newer", lambda v: up.parse_version(v) > (9, 1, 0))
    monkeypatch.setattr(up, "a_plat", lambda: True)
    pose.etat.disque = "9.1.0"
    pose.db.kv_set("update_started", {"to": "9.1.0", "at": up.time.time()})
    return pose


def test_le_dossier_est_range_quand_personne_ne_regarde(a_plat):
    a_plat.last_use = up.time.time()
    assert not a_plat.tick() and a_plat.etat.telecharge == 1         # l'installateur est là, on attend le bon moment
    a_plat.last_use, a_plat.etat.fenetres = 0, [42]
    assert not a_plat.tick() and not a_plat.appels                   # une fenêtre est ouverte : on n'y touche pas
    a_plat.etat.fenetres = []
    assert a_plat.tick() and a_plat.etat.relais == ["arret"]
    assert a_plat.appels == [("/CLOSEAPPLICATIONS", "/RELANCE=fond")] and a_plat.etat.telecharge == 1
    assert not a_plat.tick() and len(a_plat.appels) == 1             # s'il reste à plat, on ne recommence pas sans arrêt


@pytest.mark.parametrize("auto", [True, False])                      # sans mises à jour automatiques, celle demandée à la main se termine aussi
def test_le_dossier_est_range_a_la_fermeture(a_plat, auto):
    a_plat.auto(auto)
    a_plat.prepare()
    a_plat.at_close()
    assert a_plat.appels == [("/CLOSEAPPLICATIONS", "/RELANCE=non")]


def test_dossier_deja_range_rien_a_faire(a_plat, monkeypatch):
    monkeypatch.setattr(up, "a_plat", lambda: False)
    assert a_plat.prepare() is None and not a_plat.tick()
    a_plat.at_close()
    assert not a_plat.appels and not a_plat.etat.telecharge


def test_version_sur_le_disque():
    assert up.on_disk() == up.__version__


# ---------- passage de l'ancienne à la nouvelle ----------
@pytest.fixture
def lanceur(tmp_path, monkeypatch):
    from finanza import lanceur as la
    for d, v in (("app", "9.1.0"), ("app-avant", "9.0.0")):
        (tmp_path / d / "finanza").mkdir(parents=True)
        (tmp_path / d / "finanza" / "version").write_text(v)
    (tmp_path / "maj").mkdir()
    monkeypatch.setattr(la, "__file__", str(tmp_path / "app" / "finanza" / "lanceur.py"))
    monkeypatch.setattr(la.updater, "on_disk", lambda: "9.1.0")
    return la


def test_l_ancienne_version_reprend_sa_place(lanceur, tmp_path):
    lanceur._remet(tmp_path)
    assert (tmp_path / "app/finanza/version").read_text() == "9.0.0" and (tmp_path / "app-ko/finanza/version").read_text() == "9.1.0"
    assert (tmp_path / "maj/refusee.txt").read_text() == "9.1.0" and not (tmp_path / "app-avant").exists()


@pytest.mark.parametrize("charge", [True, False])
def test_la_releve_ne_part_que_chargee(lanceur, tmp_path, monkeypatch, charge):
    class Suivant:
        def poll(self):
            if charge:
                (tmp_path / "maj" / "prete").touch()
                return None
            return 1

        def kill(self): pass

        def wait(self, t): pass
    s = Suivant()
    monkeypatch.setattr(lanceur, "_lance", lambda *a: s)
    assert lanceur._releve(tmp_path, []) is (s if charge else None)
    assert not (tmp_path / "maj" / "prete").exists()


def test_chaque_reponse_dit_sa_version(tmp_path):
    from fastapi.testclient import TestClient
    from finanza.api import create_app
    c = TestClient(create_app(str(tmp_path / "f.db"), lock=False, background=False))
    assert c.get("/api/health").headers["X-Fz-V"] == up.__version__ == c.get("/api/accounts").headers["X-Fz-V"]
