"""Garde-fou anti-fuite : refuse tout envoi qui contient un secret ou une donnée personnelle.

Règles communes (ici, publiques) : types de fichiers interdits, clés privées, jetons, IBAN, adresses e-mail, adresses crypto.
Règles personnelles (jamais publiées) : une expression par ligne dans .git/garde.txt, lue seulement si elle existe.

  python outils/garde.py            → vérifie les fichiers suivis par Git
  python outils/garde.py --staged   → vérifie ce qui va être enregistré (crochet pre-commit)
Sortie 1 et liste des problèmes si quelque chose est trouvé."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BAD_NAMES = re.compile(r"(^|/)(\.env(\..*)?|.*\.(db|sqlite3?|pem|key|p12|pfx|ipa|log|bak)|.*token.*\.json|bilan\.json|data/.*)$", re.I)
RULES = [
    ("clé privée", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("jeton GitHub", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}")),
    ("clé d'API", re.compile(r"\b(sk|pk|rk)_(live|test)_[A-Za-z0-9]{16,}|\bAKIA[0-9A-Z]{16}\b")),
    ("IBAN", re.compile(r"\bFR\d{2}(?: ?\d{4}){5} ?\d{3}\b")),
    ("adresse e-mail", re.compile(r"[A-Za-z0-9._%+-]+@(?!users\.noreply\.github\.com|example\.(?:com|org))[A-Za-z0-9.-]+\.[a-z]{2,}")),
    ("adresse bitcoin", re.compile(r"\bbc1[ac-hj-np-z02-9]{25,60}\b")),
    ("adresse Ethereum", re.compile(r"\b0x[a-fA-F0-9]{40}\b")),
]
ALLOW_FILES = {"outils/garde.py"}


def _files(staged: bool) -> list[str]:
    cmd = ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"] if staged else ["git", "ls-files"]
    out = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=True).stdout
    return [f for f in out.splitlines() if f]


def _read(name: str, staged: bool) -> str:
    if staged:
        r = subprocess.run(["git", "show", f":{name}"], cwd=ROOT, capture_output=True)
        return r.stdout.decode("utf-8", "ignore")
    p = ROOT / name
    return p.read_text("utf-8", "ignore") if p.is_file() else ""


def _personal() -> list[re.Pattern]:
    f = ROOT / ".git" / "garde.txt"
    if not f.is_file():
        return []
    return [re.compile(l.strip(), re.I) for l in f.read_text("utf-8").splitlines() if l.strip() and not l.startswith("#")]


def check(staged: bool = False) -> list[str]:
    perso = _personal()
    bad = []
    for name in _files(staged):
        if BAD_NAMES.search(name):
            bad.append(f"{name} : type de fichier interdit")
            continue
        text = _read(name, staged)
        for p in perso:                       # on ne cite jamais ce qui a été trouvé
            if p.search(text) or p.search(name):
                bad.append(f"{name} : donnée personnelle (règle locale)")
                break
        if name in ALLOW_FILES:
            continue
        for label, rx in RULES:
            if rx.search(text):
                bad.append(f"{name} : {label}")
    return bad


if __name__ == "__main__":
    pb = check("--staged" in sys.argv)
    if pb:
        print("Envoi refusé :\n  " + "\n  ".join(pb))
        sys.exit(1)
    print("Garde-fou : rien à signaler.")
