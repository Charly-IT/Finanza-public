"""Construit CHANGELOG.md à partir des notes de version (notes/X.Y.Z.md), de la plus récente à la plus ancienne.

  python outils/journal.py          → réécrit CHANGELOG.md
  python outils/journal.py --check  → échoue si CHANGELOG.md n'est pas à jour"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOTES = ROOT / "notes"
OUT = ROOT / "CHANGELOG.md"


def version() -> str:
    return re.search(r'__version__ = "(.+?)"', (ROOT / "src/finanza/__init__.py").read_text(encoding="utf-8")).group(1)


def _key(v: str):
    return tuple(int(x) for x in v.split("."))


def construire() -> str:
    vs = sorted((p.stem for p in NOTES.glob("*.md") if re.fullmatch(r"\d+\.\d+\.\d+", p.stem)), key=_key, reverse=True)
    parts = ["# Nouveautés\n", "Les installateurs de chaque version sont sur la page "
             "[Releases](https://github.com/Charly-IT/Finanza-public/releases).\n"]
    for v in vs:
        parts.append(f"## {v}\n\n" + (NOTES / f"{v}.md").read_text(encoding="utf-8").strip() + "\n")
    return "\n".join(parts)


if __name__ == "__main__":
    texte = construire()
    if "--check" in sys.argv:
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != texte:
            sys.exit("CHANGELOG.md n'est pas à jour : lance python outils/journal.py")
        print("CHANGELOG.md à jour.")
    else:
        OUT.write_text(texte, encoding="utf-8", newline="\n")
        print("CHANGELOG.md écrit.")
