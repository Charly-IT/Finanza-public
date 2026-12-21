"""Pays de l'utilisateur : devise, épargne réglementée, fiscalité des gains et sources des taux automatiques.

Les règles d'un pays sont livrées avec Finanza et mises à jour avec lui (chaque version reprend les annonces
officielles). Ce qui se mesure se lit en direct, sans rien saisir : inflation du pays (Eurostat), taux de la BCE,
rendement passé des actions mondiales (Yahoo Finance). Seule la France a, pour l'instant, sa fiscalité détaillée :
ailleurs, les gains restent affichés avant impôt."""
from __future__ import annotations

import datetime as dt
from typing import Optional

EURO = {"FR", "BE", "LU", "DE", "ES", "IT", "PT", "NL", "AT", "IE", "FI", "GR"}
EUROSTAT = EURO | {"CH", "DK", "SE", "PL", "CZ", "NO"}        # pays dont Eurostat publie l'inflation (IPCH)

COUNTRIES = {
    "FR": ("France", "EUR"), "BE": ("Belgique", "EUR"), "LU": ("Luxembourg", "EUR"), "CH": ("Suisse", "CHF"),
    "DE": ("Allemagne", "EUR"), "ES": ("Espagne", "EUR"), "IT": ("Italie", "EUR"), "PT": ("Portugal", "EUR"),
    "NL": ("Pays-Bas", "EUR"), "AT": ("Autriche", "EUR"), "IE": ("Irlande", "EUR"), "FI": ("Finlande", "EUR"),
    "GR": ("Grèce", "EUR"), "DK": ("Danemark", "DKK"), "SE": ("Suède", "SEK"), "NO": ("Norvège", "NOK"),
    "PL": ("Pologne", "PLN"), "CZ": ("Tchéquie", "CZK"), "GB": ("Royaume-Uni", "GBP"), "US": ("États-Unis", "USD"),
    "CA": ("Canada", "CAD"), "MA": ("Maroc", "MAD"), "SN": ("Sénégal", "XOF"), "CI": ("Côte d'Ivoire", "XOF"),
}

# Épargne réglementée : (nom, taux %, depuis, prochaine révision, texte officiel)
REGULATED = {
    "FR": [
        ("Livret A", 1.7, "2026-08-01", "2027-02-01", "arrêté du 28 juillet 2026"),
        ("LDDS", 1.7, "2026-08-01", "2027-02-01", "arrêté du 28 juillet 2026"),
        ("LEP", 2.5, "2026-08-01", "2027-02-01", "arrêté du 28 juillet 2026"),
    ],
}

# Fiscalité des gains, par type de compte : (taux % appliqué aux gains, explication)
TAXES = {
    "FR": {
        "courant": (0.0, "Pas d'intérêts."),
        "livret": (0.0, "Livret A, LDDS, LEP : intérêts exonérés d'impôt et de prélèvements sociaux."),
        "epargne": (30.0, "PEL, CAT : flat tax de 30 % (12,8 % d'impôt + 17,2 % de prélèvements sociaux)."),
        "bourse": (31.4, "Compte-titres : flat tax de 31,4 % depuis 2026. PEA de plus de 5 ans : 18,6 % de prélèvements sociaux seulement."),
        "assurance_vie": (30.0, "Assurance vie : 30 % avant 8 ans ; après 8 ans, abattement de 4 600 € par an (9 200 € pour un couple)."),
        "retraite": (31.4, "PER, sortie en capital : flat tax de 31,4 % sur les gains."),
        "crypto": (31.4, "Cryptos : flat tax de 31,4 % sur les plus-values de cession, à partir de 305 € de cessions par an."),
        "immobilier": (36.2, "Plus-value immobilière : 19 % + 17,2 %, avec abattements selon la durée ; résidence principale exonérée."),
        "autre": (0.0, ""),
        "emprunt": (0.0, ""),
    },
}
TAX_SOURCE = {"FR": "Loi de financement de la Sécurité sociale pour 2026 (article 12)."}
EQUITY_CAP = 7.0              # rendement long terme des actions mondiales retenu au plus (prudence)
MSCI_WORLD = "IWDA.AS"         # ETF MSCI World coté en euros depuis 2009 : sert à estimer le rendement des actions


def country(code: Optional[str]) -> dict:
    code = (code or "FR").upper()
    if code not in COUNTRIES:
        code = "FR"
    name, cur = COUNTRIES[code]
    today = dt.date.today().isoformat()
    reg = [{"name": n, "rate": r, "since": s, "next": nx, "source": src} for n, r, s, nx, src in REGULATED.get(code, [])]
    tx = TAXES.get(code)
    return {"code": code, "name": name, "currency": cur, "euro": code in EURO, "eurostat": code in EUROSTAT,
            "regulated": reg, "review_due": any(r["next"] and r["next"] <= today for r in reg),
            "taxes": {k: {"rate": v[0], "note": v[1]} for k, v in tx.items()} if tx else None,
            "tax_source": TAX_SOURCE.get(code)}


def countries() -> list[dict]:
    return [{"code": k, "name": v[0], "currency": v[1]} for k, v in sorted(COUNTRIES.items(), key=lambda x: x[1][0])]


def auto_rates(code: str, src=None, defaults: Optional[dict] = None) -> dict:
    """Taux annuels automatiques par type de compte : {type: {"rate", "source"}}."""
    c, out = country(code), {k: {"rate": v, "source": "valeur par défaut"} for k, v in (defaults or {}).items()}
    out["courant"] = {"rate": 0.0, "source": "pas d'intérêts"}
    out["autre"] = {"rate": 0.0, "source": "pas de rendement"}
    if c["regulated"]:
        r = c["regulated"][0]
        out["livret"] = {"rate": r["rate"], "source": f"{r['name']}, taux officiel depuis le {_fr(r['since'])}"}
    elif c["euro"] and src is not None and src.installed("bce"):
        try:
            out["livret"] = {"rate": float(src.ecb_rate()["rate"]), "source": "taux de dépôt de la BCE"}
        except Exception:                                   # noqa: BLE001  source en panne : valeur par défaut
            pass
    if src is not None and src.installed("yahoo"):
        try:
            r = src.cagr(MSCI_WORLD, 10)
            k = round(min(r, EQUITY_CAP), 2)               # une décennie faste ne se prolonge pas sur 20 ans : plafond prudent
            seen = f"actions mondiales : {r:.1f} % par an sur 10 ans".replace(".", ",")
            out["bourse"] = {"rate": k, "source": seen + (f", ramené à {EQUITY_CAP:g} % par prudence" if r > EQUITY_CAP else "")}
            out["retraite"] = {"rate": round(max(0.0, k - 1), 2), "source": f"{seen}, moins 1 point de frais"}
        except Exception:                                   # noqa: BLE001
            pass
    return out


def _fr(d: str) -> str:
    m = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
    y, mo, da = d.split("-")
    return f"{int(da)}{'er' if da == '01' else ''} {m[int(mo) - 1]} {y}"
