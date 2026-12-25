"""Réglages d'une installation neuve : tout est prêt, l'utilisateur n'a plus qu'à relier ou saisir ses comptes.

Appliqué une seule fois, à la toute première ouverture (base vide). Une installation existante n'est jamais modifiée.
Tout se change ensuite dans Réglages : sources, catégories, règles, alertes, pages et cartes."""
from __future__ import annotations

import secrets
import time

from . import __version__
from .budget import SUGGESTED, dress, norm
from .db import Database

# Sources gratuites, sans compte ni clé : activées d'office (à couper dans Réglages › Sources de données)
SOURCES = ("yahoo", "coingecko", "frankfurter", "mempool", "blockscout", "solana", "evm", "litecoinspace", "koios", "logos", "feargreed", "eurostat", "bce", "news",
           "tresor", "nasdaq", "forexfactory")

# Règles posées d'office avant la 2.1. Le classement lit maintenant le libellé lui-même : elles sont retirées une fois chez ceux qui les ont encore.
OLD_RULES = (
    ("Restaurants", ("uber eats", "deliveroo", "just eat", "mcdonald", "burger king", "kfc", "starbucks", "restaurant", "brasserie")),
    ("Abonnements", ("amazon prime", "netflix", "spotify", "deezer", "disney plus", "disney+", "canal+", "youtube", "apple.com",
                     "free mobile", "freebox", "sfr", "bouygues", "sosh", "orange")),
    ("Courses", ("carrefour", "leclerc", "auchan", "intermarche", "lidl", "aldi", "monoprix", "franprix", "casino", "super u",
                 "hyper u", "picard", "biocoop", "grand frais", "boulangerie")),
    ("Transports", ("sncf", "ratp", "navigo", "uber", "blablacar", "bolt", "esso", "shell", "station", "carburant", "peage",
                    "autoroute", "vinci", "parking")),
    ("Logement", ("loyer", "edf", "engie", "veolia", "syndic", "assurance habitation")),
    ("Santé", ("pharmacie", "doctolib", "mutuelle", "cpam", "ameli", "medecin", "dentiste", "opticien")),
    ("Shopping", ("amazon", "fnac", "darty", "decathlon", "ikea", "zara", "cdiscount", "leroy merlin", "boulanger", "action ")),
    ("Loisirs", ("cinema", "ugc", "pathe", "steam", "playstation", "nintendo", "ticketmaster")),
    ("Impôts et taxes", ("dgfip", "impot", "tresor public", "amende")),
    ("Salaire", ("salaire", "paie ")),
)

ALERTS = ({"kind": "soldes", "days": 31}, {"kind": "budget", "pct": 100}, {"kind": "objectif"}, {"kind": "fiscal", "days": 7}, {"kind": "dca"}, {"kind": "avis"},
          {"kind": "paye", "days": 7}, {"kind": "semaine"})
ALERTS_V = {2: ("fiscal", "dca", "avis"), 3: ("paye", "semaine")}                    # rappels ajoutés à chaque étape : posés une fois chez ceux qui ont déjà Finanza


def is_fresh(db: Database) -> bool:
    return db.kv_get("pages", None) is None and db.kv_get("accounts", None) is None


NEW_SOURCES = ("evm", "litecoinspace", "koios", "logos", "news", "tresor", "nasdaq", "forexfactory")     # arrivées après l'installation : branchées une fois, d'office


def upgrade_alerts(db: Database, alerts) -> None:
    """Installation existante : ajoute une fois les rappels arrivés depuis. Un rappel retiré ensuite ne revient pas."""
    v = db.kv_get("alerts_v", 0)
    new = {k for n, kinds in ALERTS_V.items() if n > v for k in kinds}
    if not new:
        return
    have = {r["kind"] for r in alerts.state()["rules"]}
    for a in ALERTS:
        if a["kind"] in new - have:
            alerts.add(dict(a))
    db.kv_set("alerts_v", max(ALERTS_V))


def upgrade_categories(db: Database, budget, backup) -> None:
    """Installation d'avant la 2.1 : les règles posées d'office laissent la place à la lecture du libellé, et ce qui avait été classé tout
    seul est relu une fois, copie de la base faite. Les règles et les choix de l'utilisateur ne bougent pas, ni ses catégories ni ses budgets."""
    if db.kv_get("cats_v", None):
        return
    cats = budget.categories()
    if cats and budget._tx():
        backup()
    with db.lock:
        db.kv_set("categories", dress(cats))
        names, old = {c["id"]: norm(c["name"]) for c in cats}, {(norm(w), norm(cat)) for cat, words in OLD_RULES for w in words}
        db.kv_set("rules", [r for r in budget.rules() if (norm(r["contains"]), names.get(r["cat"])) not in old])
        budget.apply_rules(fresh=True)
        db.kv_set("ia_tried", [])                                      # l'IA retente ce qui reste, avec le nouveau catalogue
        db.kv_set("cats_v", 1)


def upgrade(db: Database) -> None:
    """Installation existante : branche les sources nouvelles qu'elle n'a jamais vues (une source désinstallée reste désinstallée)."""
    st = db.kv_get("sources", None)
    if st is None:
        return
    new = [sid for sid in NEW_SOURCES if sid not in st]
    if new:
        now = int(time.time())
        st.update({sid: {"installed": now} for sid in new})
        db.kv_set("sources", st)


def seed(db: Database, alerts=None) -> None:
    now = int(time.time())
    db.kv_set("seen_version", __version__)                             # première installation : rien n'est « nouveau »
    db.kv_set("sources", {sid: {"installed": now} for sid in SOURCES})
    cats = [{"id": "c" + secrets.token_hex(4), "name": n, "kind": k, "icon": i, "budget": None} for n, k, i in SUGGESTED]
    db.kv_set("categories", dress(cats))
    db.kv_set("cats_v", 1)
    if alerts is not None:
        for a in ALERTS:
            alerts.add(dict(a))
        db.kv_set("alerts_v", max(ALERTS_V))
