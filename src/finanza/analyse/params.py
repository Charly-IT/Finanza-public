"""Paramètres modifiables du copilote.

Tous les seuils ci-dessous sont des POINTS DE DÉPART à calibrer, pas des vérités
académiques : la méthode (qualité, prix, confirmation, risque) vient de la recherche,
les chiffres exacts des seuils sont des choix de conception.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from typing import Any


@dataclass
class Params:
    # --- Risque et taille de position -------------------------------------------------
    # Capital de référence saisi à la main : ce n'est PAS un solde de compte,
    # seulement la base du calcul de taille. 0 = non renseigné.
    capital_reference: float = 0.0
    risk_per_position_pct: float = 1.0      # part du capital risquée par position
    max_total_risk_pct: float = 5.0         # plafond de risque cumulé (idées ouvertes)
    max_position_pct: float = 25.0          # poids maximum d'une position (même règle pour tous)
    atr_multiple: float = 4.0               # sortie à N x ATR sous le cours d'entrée (calibré au Laboratoire : 2 ATR
                                            # sortait de 100 % des positions en ~1 mois sur 10 ans de données)
    max_fee_to_risk_ratio: float = 0.25     # frais aller-retour / risque accepté

    # --- DCF inversé -------------------------------------------------------------------
    wacc: float = 0.09
    terminal_growth: float = 0.03
    terminal_roic_spread: float = 0.0       # rendement du capital après l'horizon = taux d'actualisation + écart
    horizon_years: int = 10
    tax_rate_default: float = 0.23
    sales_to_capital_min: float = 0.5
    sales_to_capital_max: float = 5.0

    # --- Confirmation ------------------------------------------------------------------
    benchmark: str = "URTH"                 # ETF monde de référence
    panic_vol_threshold: float = 0.25       # volatilité annualisée du marché (21 jours)
    client_move_threshold: float = 0.10     # mouvement d'un client jugé significatif (1 mois)
    client_gap_threshold: float = 0.05      # écart client / fournisseur jugé significatif

    # --- Gestion des positions détenues -------------------------------------------------
    trail_atr_multiple: float = 12.0        # stop suiveur : plus haut clôture depuis l'achat - N x ATR (large : un stop
                                            # serré coupait les gagnants sur le bruit normal du marché)
    reinforce_min_r: float = 1.0            # renforcer seulement si la position gagne déjà au moins N x le risque initial
    reinforce_max_gap_pct: float = 8.0      # ... et si le cours est à moins de N % du plus haut récent (pas de poursuite d'un pic)
    take_profit_r: float = 0.0              # au-delà de N x le risque initial gagné : alléger une partie (0 = désactivé ;
                                            # au Laboratoire, alléger à 3 R réduisait le rendement de la liste suivie)
    trim_fraction_pct: float = 33.0         # part de la ligne à vendre lors d'un allègement
    max_theme_pct: float = 50.0             # poids maximum d'un thème dans les positions
    corr_threshold: float = 0.80            # corrélation à partir de laquelle deux lignes comptent presque pour une
    min_holding_days_for_cto_gain: int = 0  # réservé : pas de durée minimale fiscale sur CTO en France
    tax_rate_cto: float = 0.314             # PFU 2026 : 12,8 % IR + 18,6 % prélèvements sociaux
    tax_rate_pea: float = 0.186             # PEA > 5 ans : 0 % IR + 18,6 % prélèvements sociaux

    earnings_warning_days: int = 7          # alerte quand des résultats sont publiés dans moins de N jours

    # --- Veille ------------------------------------------------------------------------
    news_lookback_days: int = 7             # fenêtre d'analyse des actualités
    news_refresh_minutes: int = 30         # fréquence de la veille automatique
    radar_keep: int = 40                    # candidates retenues après le tri par le cours (étape 2 du radar)
    radar_refresh_minutes: int = 240        # fréquence du balayage complet du radar
    radar_min_cap_musd: float = 2000.0      # actions US scannées : capitalisation minimale en millions de dollars
    radar_min_volume_musd: float = 10.0     # ... et montant minimal échangé par jour, en millions de dollars (liquidité)
    core_pct: float = 80.0                  # PEA « cœur + satellite » : part visée sur l'ETF Monde (le reste : pépites)
    core_ticker: str = "WPEA.PA"            # ETF du cœur (iShares MSCI World, éligible PEA)

    # --- Frais -------------------------------------------------------------------------
    fee_profile: str = "estimation_pct"
    fractional_shares: bool = False         # fractions d'actions (selon le courtier)
    spread_pct: float = 0.1                 # coût d'écart acheteur/vendeur, par sens, en %

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "Params":
        data = data or {}
        valid = {f.name: f for f in fields(cls)}
        kwargs: dict[str, Any] = {}
        for key, value in data.items():
            if key not in valid:
                continue
            default = getattr(cls(), key)
            try:
                if isinstance(default, bool):
                    kwargs[key] = bool(value)
                elif isinstance(default, int):
                    kwargs[key] = int(value)
                elif isinstance(default, float):
                    kwargs[key] = float(value)
                else:
                    kwargs[key] = str(value)
            except (TypeError, ValueError):
                continue
        return cls(**kwargs)

    def validate(self) -> list[str]:
        """Renvoie la liste des problèmes (vide si tout est cohérent)."""
        problems: list[str] = []
        if self.capital_reference < 0:
            problems.append("Le capital de référence ne peut pas être négatif.")
        if not 0 <= self.terminal_roic_spread <= 0.15:
            problems.append("L'écart de rendement terminal doit être compris entre 0 et 15 points.")
        if not 0 < self.risk_per_position_pct <= 10:
            problems.append("Le risque par position doit être compris entre 0 et 10 %.")
        if self.max_total_risk_pct < self.risk_per_position_pct:
            problems.append("Le plafond de risque total doit être au moins égal au risque par position.")
        if not 0 < self.max_position_pct <= 100:
            problems.append("Le poids maximum d'une position doit être compris entre 0 et 100 %.")
        if self.atr_multiple <= 0:
            problems.append("Le multiple d'ATR doit être positif.")
        if not 0.01 <= self.wacc <= 0.30:
            problems.append("Le taux d'actualisation doit être compris entre 1 % et 30 %.")
        if not 0 <= self.terminal_growth < self.wacc:
            problems.append("La croissance terminale doit être positive et inférieure au taux d'actualisation.")
        if not 3 <= self.horizon_years <= 30:
            problems.append("L'horizon doit être compris entre 3 et 30 ans.")
        if self.trail_atr_multiple <= 0:
            problems.append("Le multiple d'ATR du stop suiveur doit être positif.")
        if self.take_profit_r < 0:
            problems.append("Le seuil d'allègement doit être positif (0 pour le désactiver).")
        if not 0 < self.trim_fraction_pct < 100:
            problems.append("La part vendue lors d'un allègement doit être comprise entre 0 et 100 %.")
        if not 0 < self.max_theme_pct <= 100:
            problems.append("Le poids maximum d'un thème doit être compris entre 0 et 100 %.")
        if not 0 <= self.core_pct <= 100:
            problems.append("La part du cœur (ETF Monde) doit être comprise entre 0 et 100 %.")
        import re as _re
        if not _re.fullmatch(r"[A-Z0-9.\-]{1,20}", self.core_ticker or ""):
            problems.append("Ticker de l'ETF du cœur invalide (ex. WPEA.PA).")
        if not 0 <= self.tax_rate_cto <= 0.6 or not 0 <= self.tax_rate_pea <= 0.6:
            problems.append("Les taux d'imposition doivent être compris entre 0 et 60 %.")
        if not 0 <= self.earnings_warning_days <= 30:
            problems.append("L'alerte avant résultats doit être comprise entre 0 et 30 jours.")
        if not 1 <= self.news_lookback_days <= 60:
            problems.append("La fenêtre de veille doit être comprise entre 1 et 60 jours.")
        if not 5 <= self.news_refresh_minutes <= 1440:
            problems.append("La fréquence de veille doit être comprise entre 5 minutes et 24 heures.")
        if not 10 <= self.radar_keep <= 100:
            problems.append("Le nombre de candidates du radar doit être compris entre 10 et 100.")
        if not 60 <= self.radar_refresh_minutes <= 1440:
            problems.append("La fréquence du radar doit être comprise entre 1 et 24 heures.")
        if self.fee_profile not in FEE_PROFILES:
            problems.append("Profil de frais inconnu.")
        return problems


# Profils de frais : à confirmer avec tes tarifs réels (courtier, offre, devise).
# `per_share` et `min_fee` sont dans la devise de cotation ; `pct` est une fraction.
FEE_PROFILES: dict[str, dict[str, Any]] = {
    "ibkr_auto": {
        "label": "IBKR Fixed, choix automatique selon la place de cotation (indicatif)",
        "pct": 0.0, "per_share": 0.0, "min_fee": 0.0, "max_pct": None, "auto": True,
    },
    "estimation_pct": {
        "label": "Estimation 0,1 % (places hors zone euro et hors États-Unis)",
        "pct": 0.001, "per_share": 0.0, "min_fee": 0.0, "max_pct": None,
    },
    "ibkr_fixed_us": {
        "label": "IBKR Fixed, actions US",
        "pct": 0.0, "per_share": 0.005, "min_fee": 1.0, "max_pct": 0.01,
    },
    "ibkr_fixed_europe": {
        "label": "IBKR Fixed, actions européennes",
        "pct": 0.0005, "per_share": 0.0, "min_fee": 3.0, "max_pct": None,
    },
    "pea_05": {
        "label": "PEA, frais de 0,5 % par ordre",
        "pct": 0.005, "per_share": 0.0, "min_fee": 0.0, "max_pct": None,
    },
    "sans_frais": {
        "label": "Sans frais (pour comparer)",
        "pct": 0.0, "per_share": 0.0, "min_fee": 0.0, "max_pct": None,
    },
}

# Taxes sur les transactions selon la place de cotation : (sens, taux).
# À revérifier chaque année : les règles et les listes de sociétés concernées changent.
TRANSACTION_TAXES: dict[str, tuple[str, float]] = {
    ".PA": ("buy", 0.004),   # taxe sur les transactions financières française
    ".MI": ("buy", 0.002),   # Italie
    ".MC": ("buy", 0.002),   # Espagne
    ".KS": ("sell", 0.002),  # Corée du Sud
}


@dataclass
class QualityRule:
    key: str
    label: str
    weight: float
    higher_is_better: bool
    ok: float
    warn: float
    unit: str            # "pct", "x" (multiple)
    hint: str


QUALITY_RULES: list[QualityRule] = [
    QualityRule("gross_profitability", "Marge brute / actifs", 20, True, 0.30, 0.15, "pct",
                "Rentabilité de base (Novy-Marx) : marge brute rapportée au total des actifs."),
    QualityRule("roce", "ROCE", 20, True, 0.20, 0.10, "pct",
                "Rendement du capital employé : résultat d'exploitation / (actifs - dettes à court terme)."),
    QualityRule("fcf_conversion", "Cash-flow libre / résultat net", 20, True, 0.80, 0.50, "pct",
                "Part du bénéfice qui devient du cash : les chiffres comptables peuvent être trompeurs."),
    QualityRule("interest_coverage", "Couverture des intérêts", 10, True, 15.0, 5.0, "x",
                "Résultat d'exploitation / charges d'intérêts."),
    QualityRule("debt_to_ebitda", "Dette / EBITDA", 15, False, 2.0, 4.0, "x",
                "Années de résultat d'exploitation nécessaires pour rembourser la dette."),
    QualityRule("asset_growth", "Croissance des actifs", 15, False, 0.15, 0.30, "pct",
                "Les sociétés qui investissent prudemment ont historiquement mieux fait (facteur investissement)."),
]
