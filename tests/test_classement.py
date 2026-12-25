"""Classement des opérations : lecture des libellés, catégories détaillées ajoutées au besoin, choix de l'utilisateur respectés. Libellés inventés."""
import re
from pathlib import Path

import pytest

from finanza import classement as cl, commerces, defaults
from finanza.budget import SUGGESTED, Budget
from finanza.db import Database
from finanza.releves import norm

SRC = Path(cl.__file__).parent
MOI = "MARTIN DUPONT CAMILLE"


@pytest.fixture
def bud(tmp_path):
    db = Database(str(tmp_path / "f.db"))
    defaults.seed(db)
    return Budget(db)


def tx(b, label, amount, date="2026-12-10", account="courant", **plus):
    return {"date": date, "label": label, "amount": amount, "cur": "EUR", **plus}


def pose(b, *rows, account="courant"):
    b.add_rows([tx(b, *r) for r in rows], account)
    return b._tx()


def nom(b, cid):
    return next((c["name"] for c in b.categories() if c["id"] == cid), None)


def ou(b, mot):
    """Le nom de la catégorie d'une opération, et celui de son groupe."""
    t = next(t for t in b._tx() if mot.lower() in t["label"].lower())
    c = next((c for c in b.categories() if c["id"] == t["cat"]), {})
    return c.get("name"), nom(b, c.get("parent"))


@pytest.mark.parametrize("label, amount, key", [
    # paiements par carte
    ("CARTE X1234 17/12 CARREFOUR MARKET", -23.4, "supermarche"), ("CB LA BRASSERIE DU PORT 12/12", -31, "restaurant"), ("PAIEMENT CB UBER EATS PARIS", -18.5, "livraison"),
    ("ACHAT CB PHARMACIE DES LILAS", -9.2, "pharmacie"), ("CARTE 14/12 STATION TOTAL ACCESS", -60, "carburant"), ("CB VINCI AUTOROUTES", -7.8, "peage"), ("CARTE SNCF CONNECT", -56, "train"),
    ("CB CINEMA PATHE", -11, "cinema"), ("CARTE 02/12 LE CAFE DU COIN", -4.5, "bar"), ("CB BOULANGERIE PAUL", -3.2, "boulangerie"), ("CARTE LEROY MERLIN", -88, "travaux"), ("CB IKEA", -120, "meubles"),
    ("CARTE ZARA FRANCE", -39, "vetements"), ("CB DECATHLON", -45, "magasinsport"), ("CARTE BASIC FIT", -24.99, "sport"), ("CB AIRBNB PAYMENTS", -210, "voyage"), ("GARAGE MARTIN", -180, "garage"),
    # prélèvements
    ("PRLV SEPA EDF CLIENTS PARTICULIERS", -72, "energie"), ("PRLV SEPA TOTALENERGIES", -64, "energie"), ("PRLV SEPA FREE MOBILE", -15.99, "telecom"), ("PRLVNETFLIX.COM", -13.49, "media"),
    ("PRLV SEPA MAIF ASSURANCES", -42, "assurance"), ("PRLV DGFIP IMPOT SUR LE REVENU", -110, "impot"),
    # banque, espèces, chèques
    ("COTISATION CARTE VISA PREMIER", -11, "frais"), ("RETRAIT DAB 14/12 GARE", -50, "retrait"), ("CHEQUE 0001234", -80, "cheque"), ("REMISE CHEQUE 556", 120, "depot"), ("INTERETS CREDITEURS", 3.2, "interets"),
    # virements
    ("VIR SEPA MME LEA BERNARD", -20, "proche"), ("VIR INST JULIEN MOREAU", -15, "proche"), ("VIR INST JULIEN MOREAU RESTO", -15, "restaurant"), ("VIREMENT WERO THEO", 12, "recu"), ("VIR SEPA RECU MME LEA BERNARD", 40, "recu"),
    ("VIR INST ALEX MARTIN LIVRET A", -200, "epargne"), ("VIR RECU JULIEN MOREAU LDDS", 100, "epargne"), ("VIR SEPA MME LEA PEL", -20, "proche"), ("VIR SEPA LEA BERNARD /MOTIF LOYER LIVRET", -300, "loyer"),
    ("VIR VERS LIVRET A", -100, "epargne"), ("VIREMENT INTERNE", -300, "transfert"), ("VIR SEPA INTERACTIVE BROKERS", -200, "placement"), ("VIR SALAIRE DECEMBRE", 2100, "salaire"),
    ("VIR SEPA CAF DE PARIS", 148, "aide"), ("VIR CPAM REMBOURSEMENT", 16.5, "sante_r"), ("VIR SEPA RECU FRANCE TRAVAIL", 900, "aide"),
    # un achat remboursé revient chez son commerçant
    ("REMBOURSEMENT CB ZARA FRANCE", 39, "vetements"),
    # autres pays
    ("LASTSCHRIFT NETFLIX", -13, "media"), ("KARTENZAHLUNG REWE MARKT", -22, "supermarche"), ("COMPRA MERCADONA", -31, "supermarche"), ("DIRECT DEBIT VODAFONE", -20, "telecom"), ("NOMINA NOVIEMBRE", 1500, "salaire"),
    ("CASH WITHDRAWAL ATM", -40, "retrait"), ("ADDEBITO ENEL ENERGIA", -52, "energie"),
])
def test_lecture_du_libelle(label, amount, key):
    assert cl.guess(label, amount) == key


@pytest.mark.parametrize("label, amount", [("CARTE XQZT 1234", -12), ("PRLV SEPA RCUR 99887", -30), ("VIR SEPA RECU ORVALIX SERVICES", 75)])
def test_un_doute_reste_un_doute(label, amount):
    assert cl.guess(label, amount) is None


def test_personne_ou_entreprise():
    assert all(cl.people(x) for x in ("mme durand", "camille petit", "petit camille", "m boucher"))
    assert not any(cl.people(x) for x in ("garage martin", "boulangerie camille", "camille", "martin sarl", "mairie de lyon", "restaurant chez paul", ""))


def test_titulaire_vers_lui_meme():
    own = cl.owners(["VIREMENT DE COMPTE A COMPTE " + MOI, "CARTE CARREFOUR"]) or {cl.own_name(MOI)}
    assert cl.guess("VIR SEPA " + MOI, -300, own) == "transfert" and cl.guess("VIR INST CAMILLE MARTIN DUPONT", 300, own) == "transfert"
    assert cl.guess("VIR SEPA MARTIN DUPONT PIERRE", -30, own) != "transfert"                                                    # quelqu'un de la famille
    assert not cl.own_name("CAMILLE") and not cl.own_name("DUPONT SARL")


def test_catalogue_coherent():
    noms = [norm(i.name) for i in cl.ITEMS.values()]
    assert len(set(noms)) == len(noms) >= 80
    assert {k for t in (commerces.SHOPS, commerces.WORDS, commerces.PAYERS) for k in t} <= set(cl.ITEMS)
    proposes = {norm(n): k for n, k, _ in SUGGESTED}
    icones = set(re.findall(r"\b([a-z]+): ?['`]<", (SRC / "web" / "app.js").read_text("utf-8").split("const SH_ICONS = {")[1]))
    for i in cl.ITEMS.values():
        assert i.kind in ("depense", "revenu", "interne") and set(i.homes) <= set(cl.GROUPS), i.key
        assert any(proposes.get(n) == i.kind for n in cl.GROUPS[i.homes[0]]), f"{i.key} : pas de groupe dans la liste proposée"
        assert i.icon in icones, f"{i.key} : icône {i.icon} absente"


def test_une_categorie_arrive_quand_il_en_faut_une(bud):
    avant = len(bud.categories())
    assert avant == len(SUGGESTED) and not bud.rules()
    pose(bud, ("CARTE CARREFOUR", -20), ("CB CINEMA PATHE", -11), ("CARTE XQZT 1234", -5))
    assert ou(bud, "carrefour") == ("Supermarché", "Courses") and ou(bud, "pathe") == ("Cinéma et spectacles", "Loisirs") and ou(bud, "xqzt") == (None, None)
    assert len(bud.categories()) == avant + 2                          # rien d'autre n'a été ajouté
    pose(bud, ("CARTE AUCHAN", -30))
    assert len(bud.categories()) == avant + 2


def test_les_noms_de_l_utilisateur_l_emportent(tmp_path):
    b = Budget(Database(str(tmp_path / "f.db")))
    for n, k in (("Plaisir", "depense"), ("Essence", "depense"), ("Transport", "depense"), ("Autres", "depense"), ("Revenus", "revenu")):
        b.cat_add({"name": n, "kind": k})
    pose(b, ("CB CINEMA PATHE", -11), ("CARTE TOTAL ACCESS", -50), ("CB VINCI AUTOROUTES", -4), ("VIR SALAIRE", 1500), ("CB CARREFOUR", -10))
    assert ou(b, "pathe") == ("Cinéma et spectacles", "Plaisir") and ou(b, "total") == ("Essence", None) and ou(b, "vinci") == ("Péage", "Transport")
    assert ou(b, "salaire") == ("Salaire", "Revenus") and ou(b, "carrefour") == ("Supermarché", "Courses")                        # aucun groupe ne convenait : celui de la liste proposée
    plaisir = next(c for c in b.categories() if c["name"] == "Plaisir")
    b.cat_update(plaisir["id"], {"name": "Sorties et envies"})
    pose(b, ("CB BOWLING DU CENTRE", -14))
    assert ou(b, "bowling")[1] == "Sorties et envies"                  # renommé, il garde son rôle


def test_supprimee_elle_ne_revient_pas_toute_seule(bud):
    pose(bud, ("CB CINEMA PATHE", -11))
    cine = next(c for c in bud.categories() if c["name"] == "Cinéma et spectacles")
    bud.cat_delete(cine["id"])
    assert ou(bud, "pathe") == ("Loisirs", None)
    pose(bud, ("CB UGC CINE CITE", -12, "2026-12-11"))
    bud.apply_rules(fresh=True)
    assert ou(bud, "ugc") == ("Loisirs", None) and not any(c["name"] == cine["name"] for c in bud.categories())
    bud.cat_add({"key": "cinema"})                                     # demandée, elle revient, et sert de nouveau
    bud.apply_rules()
    assert ou(bud, "ugc") == ("Cinéma et spectacles", "Loisirs")
    loisirs = next(c for c in bud.categories() if c["name"] == "Loisirs")
    bud.cat_delete(loisirs["id"])                                      # un groupe s'en va avec ce qu'il contient
    assert not any(c.get("parent") == loisirs["id"] for c in bud.categories()) and ou(bud, "ugc") == (None, None)
    bud.apply_rules(fresh=True)
    assert not any(c["name"] in ("Loisirs", "Cinéma et spectacles") for c in bud.categories())


def test_deux_niveaux_seulement(bud):
    ids = {c["name"]: c["id"] for c in bud.categories()}
    bud.cat_add({"name": "Mes cafés", "parent": ids["Restaurants"], "kind": "revenu"})
    cafe = next(c for c in bud.categories() if c["name"] == "Mes cafés")
    assert cafe["kind"] == "depense"                                   # du même type que son groupe
    for corps, dans in (({"parent": cafe["id"]}, ids["Courses"]), ({"parent": ids["Courses"]}, ids["Restaurants"]), ({"parent": "inconnue"}, cafe["id"]), ({"parent": cafe["id"]}, cafe["id"])):
        with pytest.raises(ValueError):
            bud.cat_update(dans, corps)
    bud.cat_update(ids["Restaurants"], {"kind": "interne"})
    assert next(c for c in bud.categories() if c["id"] == cafe["id"])["kind"] == "interne"


def test_budget_d_un_groupe(bud):
    ids = {c["name"]: c["id"] for c in bud.categories()}
    bud.cat_update(ids["Loisirs"], {"budget": 100})
    pose(bud, ("CB CINEMA PATHE", -11), ("CARTE BASIC FIT", -25), ("REMBOURSEMENT CB CINEMA PATHE", 5), ("CARTE CARREFOUR", -40), ("VIR SALAIRE", 2000))
    r = bud.summary("2026-12")
    g = next(x for x in r["by_cat"] if x["name"] == "Loisirs")
    assert g["spent"] == 31 and g["budget"] == 100 and {s["name"]: s["spent"] for s in g["subs"]} == {"Sport": 25, "Cinéma et spectacles": 6}
    assert r["budget"] == 100 and r["budget_spent"] == 31 and r["income"] == 2000 and r["spent"] == 71
    assert bud.list("2026-12", ids["Loisirs"])["count"] == 3           # le groupe montre aussi ce qu'il contient


def test_la_regle_dit_le_groupe_le_libelle_le_detail(bud):
    ids = {c["name"]: c["id"] for c in bud.categories()}
    pose(bud, ("CARTE CARREFOUR CITY", -20), ("CB CINEMA PATHE", -11))
    bud.rule_add({"contains": "carrefour", "cat": ids["Loisirs"]})
    bud.rule_add({"contains": "pathe", "cat": ids["Loisirs"]})
    assert ou(bud, "carrefour") == ("Loisirs", None) and ou(bud, "pathe") == ("Cinéma et spectacles", "Loisirs")
    bud.rule_add({"contains": "carrefour", "cat": "k:cadeaux"})        # une catégorie du catalogue peut être choisie avant d'exister
    assert ou(bud, "carrefour") == ("Cadeaux et fleurs", "Shopping") and len(bud.rules()) == 2
    with pytest.raises(ValueError):
        bud.rule_add({"contains": "zzz", "cat": "k:inconnue"})


def test_classer_pareil(bud):
    ids = {c["name"]: c["id"] for c in bud.categories()}
    pose(bud, *[("CARTE XQZT 1234", -5 - i, f"2026-12-{10 + i}") for i in range(4)], ("REMBOURSEMENT CB XQZT", 5), ("CARTE CARREFOUR", -20))
    a = next(t for t in bud._tx() if t["amount"] == -5)
    assert bud.update(a["id"], {"cat": ids["Loisirs"]})["like"] == 3
    assert sum(t["cat"] == ids["Loisirs"] for t in bud._tx()) == 1     # rien n'est fait sans l'accord de l'utilisateur
    bud.update(a["id"], {"cat": ids["Loisirs"], "all": True})
    assert sum(t["cat"] == ids["Loisirs"] and t["manual"] for t in bud._tx()) == 4 and ou(bud, "carrefour")[0] == "Supermarché"
    assert bud.update(a["id"], {"cat": ids["Loisirs"]})["like"] == 0
    pose(bud, ("CARTE XQZT 1234", -9.5, "2026-12-20"))                 # la suivante suit
    assert next(t for t in bud._tx() if t["amount"] == -9.5)["cat"] == ids["Loisirs"]


def test_un_choix_a_la_main_ne_bouge_jamais(bud):
    ids = {c["name"]: c["id"] for c in bud.categories()}
    pose(bud, ("CARTE CARREFOUR", -20))
    bud.update(bud._tx()[0]["id"], {"cat": ids["Divers"]})
    bud.rule_add({"contains": "carrefour", "cat": ids["Loisirs"]})
    bud.apply_rules(fresh=True)
    assert ou(bud, "carrefour") == ("Divers", None)


def test_categorie_inventee(bud):
    """Rien dans un libellé ne désigne « Projet maison » : ce qui s'y trouve y reste, même classé par l'IA."""
    bud.cat_add({"name": "Projet maison"})
    cid = next(c["id"] for c in bud.categories() if c["name"] == "Projet maison")
    pose(bud, ("CARTE LEROY MERLIN", -80))
    txs = bud._tx()
    txs[0]["cat"], txs[0]["ia"] = cid, True
    bud.db.kv_set("tx", txs)
    bud.apply_rules(fresh=True)
    assert ou(bud, "leroy") == ("Projet maison", None)


def test_argent_qui_change_de_poche(bud):
    pose(bud, ("VIR SEPA " + MOI, -300, "2026-12-10"), ("VIR SEPA PIERRE BERNARD", -50, "2026-12-10"), account="courant")
    pose(bud, ("VIR SEPA RECU " + MOI, 300, "2026-12-11"), ("VIR RECU LEA BERNARD", 50, "2026-12-11"), account="livret")
    assert {ou(bud, "recu martin")[0], ou(bud, "sepa martin")[0]} == {"Virements internes"}
    r = bud.summary("2026-12")
    assert r["income"] == 50 and r["spent"] == 50                      # deux personnes différentes : une dépense et une rentrée


def test_employeur_reconnu(bud):
    pose(bud, *[("VIR SEPA RECU ORVALIX", 1500 + m, f"2026-{m:02d}-28") for m in (8, 9, 10, 11)], ("VIR SEPA RECU ORVALIX", 62.4, "2026-11-12"))
    bud.apply_rules(fresh=True)
    assert {(nom(bud, t["cat"]), t["amount"] > 1000) for t in bud._tx()} == {("Salaire", True), ("Remboursements de frais", False)}


def test_net_de_la_fiche_de_paye(bud):
    bud.nets = lambda: [("2026-11", 1432.17)]
    pose(bud, ("VIR SEPA RECU ZORGAN HOLDING", 1432.17, "2026-12-02"), ("VIR SEPA RECU ZORGAN HOLDING", 80, "2026-12-05"), ("VIR SEPA RECU KLIMPTEC", 1432.17, "2026-10-02"))
    bud.apply_rules(fresh=True)
    par = {(t["label"].split()[-2:][0], t["amount"]): nom(bud, t["cat"]) for t in bud._tx()}
    assert par[("ZORGAN", 1432.17)] == "Salaire" and par[("ZORGAN", 80)] == "Remboursements de frais" and par[("RECU", 1432.17)] != "Salaire"


def test_depense_planifiee(bud):
    bud.planned = lambda: ["Ski en famille (20 au 27 février)", "Anniversaire de Léa"]
    pose(bud, ("VIR SEPA /DE MME LEA BERNARD /MOTIF SKI", -300), ("VIR SEPA MME LEA BERNARD", -20, "2026-12-11"), ("CB SKI SET LOCATION", -60))
    assert {t["amount"]: nom(bud, t["cat"]) for t in bud._tx()}[-300] == "Dépenses planifiées"
    assert "Dépenses planifiées" not in {nom(bud, t["cat"]) for t in bud._tx() if t["amount"] != -300}


def test_mise_a_niveau_une_seule_fois(tmp_path):
    """Une installation d'avant : les règles d'office s'en vont, celles de l'utilisateur, ses choix et ses budgets restent, copie faite d'abord."""
    db = Database(str(tmp_path / "f.db"))
    b, copies = Budget(db), []
    for i, (n, k, bud_) in enumerate((("Loisirs", "depense", 150), ("Courses", "depense", None), ("Divers", "depense", None))):
        b.cat_add({"name": n, "kind": k, "budget": bud_})
    ids = {c["name"]: c["id"] for c in b.categories()}
    db.kv_set("rules", [{"id": "r1", "contains": "zigzag", "cat": ids["Loisirs"]}, {"id": "r2", "contains": "carrefour", "cat": ids["Courses"]}, {"id": "r3", "contains": "carrefour drive", "cat": ids["Loisirs"]}])
    txs = [{"id": f"t{i}", "h": f"h{i}", "date": "2026-12-10", "label": l, "amount": a, "account": "c", "cat": ids[c], "manual": m} for i, (l, a, c, m) in enumerate((
        ("CARTE CARREFOUR", -20, "Courses", False), ("CB CINEMA PATHE", -11, "Loisirs", False), ("CARTE ZIGZAG 12", -3, "Loisirs", False), ("CB PHARMACIE DES LILAS", -8, "Divers", True), ("CARTE XQZT", -6, "Divers", False)))]
    db.kv_set("tx", txs)
    db.kv_set("ia_tried", ["xqzt"])
    defaults.upgrade_categories(db, b, lambda: copies.append(len(b.rules())))
    assert copies == [3]                                               # la copie a été faite avant tout changement
    assert [r["id"] for r in b.rules()] == ["r1", "r3"]
    assert ou(b, "carrefour") == ("Supermarché", "Courses") and ou(b, "pathe") == ("Cinéma et spectacles", "Loisirs") and ou(b, "zigzag")[0] == "Loisirs"
    assert ou(b, "pharmacie") == ("Divers", None) and ou(b, "xqzt") == ("Divers", None)                                           # choisi à la main ; incertain : inchangé
    loisirs = next(c for c in b.categories() if c["name"] == "Loisirs")
    assert loisirs["budget"] == 150 and loisirs["id"] == ids["Loisirs"] and loisirs["icon"] == "ticket" and db.kv_get("ia_tried") == []
    b.cat_delete(next(c for c in b.categories() if c["name"] == "Supermarché")["id"])
    defaults.upgrade_categories(db, b, lambda: copies.append(1))
    assert copies == [3] and ou(b, "carrefour") == ("Courses", None)
