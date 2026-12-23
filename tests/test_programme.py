"""Finanza.exe et le dossier d'installation : le programme porte le nom de l'app et trouve Python dans « moteur », et on ne voit rien d'autre."""
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "installateur"))
import programme  # noqa: E402

BASE = Path(sys.base_prefix)
windows = pytest.mark.skipif(not (BASE / "pythonw.exe").exists(), reason="fabriqué sous Windows")


@pytest.fixture(scope="module")
def installe(tmp_path_factory):
    d = tmp_path_factory.mktemp("Finanza é")                           # un accent et une espace, comme dans un vrai nom de dossier
    m = d / "moteur"
    m.mkdir()
    for f in [BASE / "pythonw.exe", *BASE.glob("python*.dll"), *BASE.glob("vcruntime*.dll")]:
        shutil.copy(f, m)
    tag = f"python{sys.version_info[0]}{sys.version_info[1]}"
    ou = [BASE / "Lib", BASE / "DLLs", BASE / f"{tag}.zip", BASE]      # Python installé, ou version compacte comme celle de l'app
    (m / f"{tag}._pth").write_text("".join(f"{p}\n" for p in ou) + ".\nimport site\n", encoding="utf-8")
    shutil.copy(ROOT / "installateur" / "sitecustomize.py", m)
    programme.fabrique(m, ROOT / "installateur" / "finanza.ico", d / "Finanza.exe")
    (m / "pythonw.exe").unlink()
    return d


@windows
def test_finanza_demarre_avec_son_moteur_range(installe, tmp_path):
    r = tmp_path / "r.txt"
    code = f"import sys, ssl; open(r'{r}', 'w', encoding='utf-8').write(sys.executable + '|' + sys.prefix)"
    subprocess.run([installe / "Finanza.exe", "-c", code], timeout=60, check=True)
    exe, prefixe = r.read_text(encoding="utf-8").split("|")
    assert Path(exe) == installe / "Finanza.exe" and Path(prefixe) == installe / "moteur"


@windows
def test_un_double_clic_ouvre_l_app(installe, tmp_path):
    """Sans argument, Python ne ferait rien : c'est l'app qui s'ouvre."""
    paquet = installe / "moteur" / "finanza"
    paquet.mkdir()
    (paquet / "__init__.py").write_text("")
    (paquet / "lanceur.py").write_text(f"import sys; open(r'{tmp_path / 'ouvert'}', 'w').write(str(sys.argv[1:]))")
    subprocess.run([installe / "Finanza.exe"], timeout=60, check=True)
    import time
    for _ in range(200):
        if (tmp_path / "ouvert").exists():
            break
        time.sleep(0.05)
    assert (tmp_path / "ouvert").exists()


@windows
def test_le_programme_porte_le_nom_et_l_icone_de_finanza(installe):
    exe = programme.Exe((installe / "Finanza.exe").read_bytes())
    res = exe.ressources()
    texte = res[programme.VERSION][1].decode("utf-16-le", "replace")
    assert "FileDescription\0\0Finanza\0" in texte and "Python Software Foundation" in texte          # les droits de Python restent cités
    images, groupe = programme.icone((ROOT / "installateur" / "finanza.ico").read_bytes())
    assert res[programme.ICONE] == images and res[programme.GROUPE] == {1: groupe} and len(images) == 9
    assert exe.repertoire(4) == (0, 0)                                  # l'ancienne signature ne traîne pas
    origine = programme.Exe((BASE / "pythonw.exe").read_bytes())
    assert exe.remplace(res) == programme.Exe(origine.b).remplace(res)   # toujours le même fichier


def test_rien_d_autre_que_finanza_et_son_desinstallateur():
    """Dans le dossier d'installation : Finanza.exe, le raccourci de désinstallation, et le dossier masqué du moteur."""
    iss = (ROOT / "installateur" / "finanza.iss").read_text(encoding="utf-8-sig")
    fichiers = re.findall(r'^Source: "(.+?)"; DestDir: "(.+?)"', iss, re.M)
    assert [s for s, d in fichiers if not re.match(r"\{app\}\\moteur$|\{code:DossierDuCode\}$", d)] == [r"..\build\Finanza.exe"]
    assert re.findall(r'^Name: "\{app\}\\(.+?)"', iss, re.M) == ["moteur", "{cm:UninstallProgram,Finanza}"]
    assert re.search(r'^Name: "\{app\}\\moteur"; Attribs: hidden', iss, re.M)
