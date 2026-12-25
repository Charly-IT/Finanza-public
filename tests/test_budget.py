"""Budget : lecture des relevés de plusieurs banques, doublons, catégories, règles, synthèse du mois."""
import base64
import datetime as dt

from fastapi.testclient import TestClient

from finanza.api import create_app
from finanza.budget import parse_amount, parse_date, read_statement

BNP = """Compte de chèques ****1234;Solde au 18/12/2026;1 234,56
Date operation;Categorie operation;Sous Categorie operation;Libelle operation;Montant operation
18/12/2026;;;CARTE X1234 17/12 CARREFOUR CITY;-23,40
17/12/2026;;;VIR SEPA RECU /DE EMPLOYEUR SA;2 450,00
17/12/2026;;;CARTE X1234 16/12 SNCF;-56,00
""".encode("cp1252")
CA = """Date;Libellé;Débit euros;Crédit euros;
02/12/2026;"PRLV SEPA FREE MOBILE";15,99;;
01/12/2026;"VIREMENT SALAIRE";;2 100,00;
""".encode("utf-8")
REVOLUT = """Type,Product,Started Date,Completed Date,Description,Amount,Fee,Currency,State,Balance
CARD_PAYMENT,Current,2026-12-10 12:01:00,2026-12-11 08:00:00,Uber Eats,-18.50,0.00,EUR,COMPLETED,100.00
""".encode("utf-8")
NOHEAD = "10/12/2026;ACHAT BOULANGERIE;-4,20\n11/12/2026;ACHAT PHARMACIE;-12,00\n".encode("utf-8")


def b64(x):
    return base64.b64encode(x).decode()


def test_lecture_banques():
    assert parse_amount("1 234,56") == 1234.56 and parse_amount("-1.234,5") == -1234.5 and parse_amount("12-") == -12
    assert parse_amount("1,234.50") == 1234.5 and parse_amount("abc") is None
    assert parse_date("17/12/26") == "2026-12-17" and parse_date("2026-12-10 12:01:00") == "2026-12-10"
    r = read_statement(BNP)
    assert [x["amount"] for x in r["rows"]] == [-23.4, 2450.0, -56.0] and r["columns"]["label"] == "Libelle operation"
    r = read_statement(CA)
    assert [x["amount"] for x in r["rows"]] == [-15.99, 2100.0]
    r = read_statement(REVOLUT)
    assert r["rows"] == [{"date": "2026-12-10", "label": "Uber Eats", "amount": -18.5, "cur": "EUR"}]
    r = read_statement(NOHEAD)
    assert r["rows"][1] == {"date": "2026-12-11", "label": "ACHAT PHARMACIE", "amount": -12.0}


def test_import_categories_regles(tmp_path):
    c = TestClient(create_app(str(tmp_path / "f.db"), lock=False, defaults=False))
    assert c.post("/api/budget/categories", json={"names": ["Courses", "Transports", "Salaire", "Épargne"]}).status_code == 200
    cats = {x["name"]: x["id"] for x in c.get("/api/budget/categories").json()["items"]}
    assert c.post("/api/budget/rules", json={"contains": "carrefour", "cat": cats["Courses"]}).status_code == 200
    p = c.post("/api/budget/preview", json={"data": b64(BNP)}).json()
    assert p["new"] == 3 and p["categorized"] == 2 and [x["cat"] for x in p["sample"]] == ["k:supermarche", None, "k:train"]      # l'aperçu n'écrit rien
    assert len(c.get("/api/budget/categories").json()["items"]) == 4
    r = c.post("/api/budget/import", json={"data": b64(BNP)}).json()
    assert r["added"] == 3
    assert c.post("/api/budget/import", json={"data": b64(BNP)}).json() == {"added": 0, "dups": 3, "categorized": 0}
    r = c.post("/api/budget/rules", json={"contains": "SNCF", "cat": cats["Courses"]}).json()              # une règle passe avant le reste
    assert r["applied"] == 1 and c.delete(f"/api/budget/rules/{r['rules'][0]['id']}").status_code == 200
    assert c.post("/api/budget/rules/apply", json={"all": True}).json() == {"applied": 1}                # sans elle, le libellé décide
    tx = c.get("/api/budget/tx?q=employeur").json()["items"][0]
    c.put(f"/api/budget/tx/{tx['id']}", json={"cat": cats["Salaire"]})
    c.put(f"/api/budget/categories/{cats['Courses']}", json={"budget": "300"})
    s = c.get("/api/budget/summary?month=2026-12").json()
    assert s["income"] == 2450 and s["spent"] == 79.4 and s["left"] == 2370.6 and s["uncategorized"] == 0
    courses = next(x for x in s["by_cat"] if x["name"] == "Courses")
    assert courses["spent"] == 23.4 and courses["budget"] == 300 and s["budget_spent"] == 23.4
    c.post("/api/budget/tx", json={"date": "2026-12-19", "label": "Virement livret", "amount": "-500", "cat": cats["Épargne"]})
    assert c.get("/api/budget/summary?month=2026-12").json()["spent"] == 79.4          # mouvement interne : ni dépense ni revenu
    c.delete(f"/api/budget/categories/{cats['Transports']}")
    assert c.get("/api/budget/tx?cat=none").json()["count"] == 1                                         # et ce qu'elle contenait avec elle
    assert sorted(x["name"] for x in c.get("/api/budget/categories").json()["items"]) == ["Courses", "Salaire", "Supermarché", "Épargne"]
    assert c.post("/api/budget/preview", json={"data": b64(b"rien")}).status_code == 422
    assert c.post("/api/cards/" + c.get("/api/pages").json()[0]["id"], json={"type": "budget-mois"}).status_code == 200


def test_autres_banques():
    sg = """="0001234567";"Compte courant"
Date de l'opération;Libellé;Détail de l'écriture;Montant de l'opération;Devise
15/12/2026;CARTE X1234;CARTE X1234 14/12 FNAC;-49,99;EUR
""".encode("cp1252")
    bourso = """dateOp;dateVal;label;category;categoryParent;supplierFound;amount;comment;accountNum;accountLabel;accountbalance
2026-12-14;2026-12-14;"CARTE 13/12/26 PICARD";"Alimentation";"Vie quotidienne";"picard";-23,10;;0001;"BoursoBank";1200,00
""".encode("utf-8")
    lbp = """Numéro Compte   ;0123456X020
Type ;CCP
Date;Libellé;Montant(EUROS)
12/12/2026;"ACHAT CB BOULANGERIE 11.12.26";-3,50
""".encode("cp1252")
    n26 = """"Date","Payee","Account number","Transaction type","Payment reference","Amount (EUR)","Amount (Foreign Currency)","Type Foreign Currency","Exchange Rate"
"2026-12-10","Spotify","","MasterCard Payment","","-10.99","","",""
""".encode("utf-8")
    lcl = "11/12/2026;-42,00;Carte;;CB MONOP 10/12;;\n10/12/2026;-8,50;Carte;;CB CINEMA 09/12;;\n".encode("cp1252")
    assert read_statement(sg)["rows"] == [{"date": "2026-12-15", "label": "CARTE X1234", "amount": -49.99, "cur": "EUR"}]
    assert read_statement(bourso)["rows"] == [{"date": "2026-12-14", "label": "CARTE 13/12/26 PICARD", "amount": -23.1}]
    assert read_statement(lbp)["rows"] == [{"date": "2026-12-12", "label": "ACHAT CB BOULANGERIE 11.12.26", "amount": -3.5, "cur": "EUR"}]
    assert read_statement(n26)["rows"] == [{"date": "2026-12-10", "label": "Spotify", "amount": -10.99, "cur": "EUR"}]
    assert read_statement(lcl)["rows"][0] == {"date": "2026-12-11", "label": "CB MONOP 10/12", "amount": -42.0}


# --- la même opération ne compte qu'une fois ---------------------------------------------------------
def releve(*rows):
    return ("Date;Libellé;Montant\n" + "\n".join(f"{d};{l};{a}" for d, l, a in rows)).encode("utf-8")


def bourse(tmp_path):
    from finanza.budget import Budget
    from finanza.db import Database
    return Budget(Database(str(tmp_path / "b.db")))


def ops(b):
    return sorted((t["date"], t["amount"], t["account"]) for t in b._tx())


MOIS = [("02/12/2026", "CARTE 01/12 CARREFOUR", "-54,20"), ("05/12/2026", "PRLV LOYER", "-720,00"), ("09/12/2026", "CB CAFE DE LA GARE", "-2,50"),
        ("09/12/2026", "CB CAFE DE LA GARE", "-2,50"), ("28/12/2026", "VIR SALAIRE", "2180,00")]


def test_meme_releve_avec_et_sans_compte(tmp_path):
    b = bourse(tmp_path)
    doc = b64(releve(*MOIS))
    assert b.import_({"data": doc})["added"] == 5                                   # sans compte
    assert b.preview({"data": doc, "account": "a1"})["new"] == 0
    assert b.import_({"data": doc, "account": "a1"})["added"] == 0                   # puis avec : rien de plus, et le compte est retenu
    assert {t["account"] for t in b._tx()} == {"a1"}
    assert b.import_({"data": doc})["added"] == 0 and b.import_({"data": doc, "account": "a1"})["added"] == 0
    # un relevé plus long, sans compte : seules les nouvelles lignes entrent
    assert b.import_({"data": b64(releve(*MOIS, ("30/12/2026", "CB PHARMACIE", "-8,00")))})["added"] == 1


def test_mêmes_frais_sur_deux_comptes(tmp_path):
    b = bourse(tmp_path)
    b.import_({"data": b64(releve(*MOIS, ("31/12/2026", "COTISATION CARTE", "-3,00")))})
    autre = [("03/12/2026", "CB ESSENCE", "-61,00"), ("12/12/2026", "CB LIBRAIRIE", "-19,90"), ("20/12/2026", "VIR LOCATAIRE", "450,00"),
             ("31/12/2026", "COTISATION CARTE", "-3,00")]
    assert b.import_({"data": b64(releve(*autre)), "account": "a2"})["added"] == 4   # une seule ligne en commun : ce n'est pas le même relevé
    assert sum(1 for t in b._tx() if t["amount"] == -3) == 2


def test_releve_puis_banque(tmp_path):
    b = bourse(tmp_path)
    for compte in ("a1", ""):                                                        # relevé rattaché au compte, ou importé sans compte
        b.db.kv_set("tx", [])
        assert b.import_({"data": b64(releve(*MOIS)), "account": compte})["added"] == 5
        api = [{"date": "2026-12-01", "label": "CARREFOUR", "amount": -54.2, "ref": "r1"}, {"date": "2026-12-05", "label": "AGENCE DU PARC LOYER", "amount": -720.0, "ref": "r2"},
               {"date": "2026-12-09", "label": "CAFE DE LA GARE", "amount": -2.5, "ref": "r3"}, {"date": "2026-12-10", "label": "CAFE DE LA GARE", "amount": -2.5, "ref": "r4"},
               {"date": "2026-12-28", "label": "ACME SAS", "amount": 2180.0, "ref": "r5"}]
        assert b.add_rows(api, "a1") == 0 and len(b._tx()) == 5
        assert {t["account"] for t in b._tx()} == {"a1"}
        assert b.add_rows(api, "a1") == 0                                             # lecture suivante
        plus = api + [{"date": "2026-12-11", "label": "CAFE DE LA GARE", "amount": -2.5, "ref": "r6"}]
        assert b.add_rows(plus, "a1") == 1 and b.add_rows(plus, "a1") == 0            # un troisième café, lui, est nouveau
        change = [{**r, "label": r["label"] + " CARTE 4242"} for r in plus]
        assert b.add_rows(change, "a1") == 0                                          # la banque a complété le libellé : même référence


def test_banque_puis_releve_plus_ancien(tmp_path):
    b = bourse(tmp_path)
    assert b.add_rows([{"date": "2026-12-05", "label": "LOYER", "amount": -720.0}, {"date": "2026-12-28", "label": "ACME", "amount": 2180.0}], "a1") == 2
    r = b.import_({"data": b64(releve(("05/11/2026", "PRLV LOYER", "-720,00"), ("28/11/2026", "VIR SALAIRE", "2180,00"), ("05/12/2026", "PRLV LOYER", "-720,00"),
                                      ("28/12/2026", "VIR SALAIRE", "2180,00"))), "account": "a1"})
    assert r["added"] == 2 and r["dups"] == 2
    # deux relevés de la même banque qui se suivent : un achat au même prix le lendemain reste un achat de plus
    b.import_({"data": b64(releve(("30/12/2026", "CB CAFE", "-2,50"))), "account": "a1"})
    assert b.import_({"data": b64(releve(("31/12/2026", "CB CAFE", "-2,50"))), "account": "a1"})["added"] == 1


def test_operation_saisie_a_la_main_jamais_rapprochee(tmp_path):
    b = bourse(tmp_path)
    b.add({"date": "2026-12-05", "label": "Marché", "amount": "-20"})
    assert b.add_rows([{"date": "2026-12-05", "label": "RETRAIT DAB", "amount": -20.0}], "a1") == 1
    assert b.import_({"data": b64(releve(("05/12/2026", "Marché", "-20,00"))), "account": "a2"})["added"] == 1


def test_releve_en_devise(tmp_path):
    b = bourse(tmp_path)
    doc = b64(b"Date,Description,Amount,Currency,Balance\n2026-12-10,Tesco,-10.00,GBP,90.00\n2026-12-11,Loyer,-5.00,EUR,85.00\n")
    b.convert = lambda v, frm, to: v * {"GBP": 1.15}[frm]
    p = b.preview({"data": doc})
    assert [(r["amount"], r["label"]) for r in p["sample"]] == [(-11.5, "Tesco · 10,00 GBP"), (-5.0, "Loyer")] and p["balance"] is None
    assert b.import_({"data": doc, "account": "a1"})["added"] == 2
    b.convert = lambda v, frm, to: v * 1.17                                           # le taux a changé, l'opération reste la même
    assert b.import_({"data": doc, "account": "a1"})["added"] == 0


def test_import_met_le_solde_a_jour(tmp_path):
    c = TestClient(create_app(str(tmp_path / "f.db"), lock=False, defaults=False))
    a = c.post("/api/accounts", json={"name": "Compte courant", "type": "courant", "balance": "100", "date": "2026-12-01"}).json()["id"]
    assert c.post("/api/budget/preview", json={"data": b64(BNP)}).json()["balance"] is None             # aucun compte choisi
    assert c.post("/api/budget/preview", json={"data": b64(BNP), "account": a}).json()["balance"] == {"amount": 1234.56, "date": "2026-12-18"}
    assert c.post("/api/budget/import", json={"data": b64(BNP), "account": a}).json()["balance"] == 1234.56
    assert c.get("/api/accounts").json()[0]["balance"] == 1234.56
    c.post(f"/api/accounts/{a}/balance", json={"amount": "900", "date": "2026-12-20"})                  # solde plus récent, noté à la main : il reste
    assert "balance" not in c.post("/api/budget/import", json={"data": b64(BNP), "account": a}).json()
    assert c.get("/api/accounts").json()[0]["balance"] == 900


def test_revenus_attendus_en_debut_de_mois(tmp_path):
    c = TestClient(create_app(str(tmp_path / "f.db"), lock=False, defaults=False))
    ajd = dt.date.today()
    mois = lambda n: (ajd.replace(day=1) - dt.timedelta(days=28 * n)).replace(day=1)
    for n, paye in ((1, 2500), (2, 2400), (3, 2450)):
        c.post("/api/budget/tx", json={"date": mois(n).replace(day=28).isoformat(), "label": "SALAIRE", "amount": paye})
    c.post("/api/budget/tx", json={"date": ajd.isoformat(), "label": "LOYER", "amount": -700})
    c.post("/api/budget/tx", json={"date": ajd.isoformat(), "label": "REMBOURSEMENT", "amount": 12})
    s = c.get("/api/budget/summary").json()
    assert s["income"] == 12 and s["left"] == -688 and s["expected"] == 2450                 # la paye n'est pas encore tombée
    assert c.get(f"/api/budget/summary?month={mois(1):%Y-%m}").json()["expected"] is None     # un mois passé se lit tel quel
    c.post("/api/budget/tx", json={"date": ajd.isoformat(), "label": "SALAIRE", "amount": 2480})
    s = c.get("/api/budget/summary").json()
    assert s["expected"] is None and s["left"] == 1792


def test_sans_historique_rien_d_attendu(tmp_path):
    c = TestClient(create_app(str(tmp_path / "f.db"), lock=False, defaults=False))
    c.post("/api/budget/tx", json={"date": dt.date.today().isoformat(), "label": "LOYER", "amount": -700})
    assert c.get("/api/budget/summary").json()["expected"] is None
