"""Le bouton « masquer » cache les montants : aucune somme personnelle ne doit être marquée publique (data-pub)."""
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "src" / "finanza" / "web"


def test_montants_personnels_masquables():
    for f in ("accueil.js", "budget.js", "goals.js", "projection.js", "cards.js"):
        assert "data-pub" not in (WEB / f).read_text(encoding="utf-8"), f
