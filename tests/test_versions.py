"""La version est la même partout : code, notes de version, CHANGELOG, README."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "outils"))
import journal  # noqa: E402


def test_notes_de_la_version_courante():
    v = journal.version()
    assert (ROOT / "notes" / f"{v}.md").exists(), f"notes/{v}.md manque"


def test_changelog_a_jour():
    assert (ROOT / "CHANGELOG.md").read_text(encoding="utf-8") == journal.construire(), "lance python outils/journal.py"
    premier = re.search(r"^## (.+)$", journal.construire(), re.M).group(1)
    assert premier == journal.version(), "la version courante doit être la première du CHANGELOG"


def test_readme_sans_version_ecrite_en_dur():
    # Le README renvoie vers la dernière version (lien et badge) : il ne doit citer aucun numéro qui vieillirait
    assert not re.search(r"(?<![\d.])v?\d+\.\d+\.\d+(?![\d.])", (ROOT / "README.md").read_text(encoding="utf-8"))
