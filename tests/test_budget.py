"""Budget : lecture des relevés de plusieurs banques, doublons, catégories, règles, synthèse du mois."""
import base64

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
    assert r["rows"] == [{"date": "2026-12-10", "label": "Uber Eats", "amount": -18.5}]
    r = read_statement(NOHEAD)
    assert r["rows"][1] == {"date": "2026-12-11", "label": "ACHAT PHARMACIE", "amount": -12.0}


def test_import_categories_regles(tmp_path):
    c = TestClient(create_app(str(tmp_path / "f.db"), lock=False, defaults=False))
    assert c.post("/api/budget/categories", json={"names": ["Courses", "Transports", "Salaire", "Épargne"]}).status_code == 200
    cats = {x["name"]: x["id"] for x in c.get("/api/budget/categories").json()["items"]}
    assert c.post("/api/budget/rules", json={"contains": "carrefour", "cat": cats["Courses"]}).status_code == 200
    p = c.post("/api/budget/preview", json={"data": b64(BNP)}).json()
    assert p["new"] == 3 and p["categorized"] == 1
    r = c.post("/api/budget/import", json={"data": b64(BNP)}).json()
    assert r["added"] == 3
    assert c.post("/api/budget/import", json={"data": b64(BNP)}).json() == {"added": 0, "dups": 3, "categorized": 0}
    r = c.post("/api/budget/rules", json={"contains": "SNCF", "cat": cats["Transports"]}).json()
    assert r["applied"] == 1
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
    assert c.get("/api/budget/tx?cat=none").json()["count"] == 1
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
    assert read_statement(sg)["rows"] == [{"date": "2026-12-15", "label": "CARTE X1234", "amount": -49.99}]
    assert read_statement(bourso)["rows"] == [{"date": "2026-12-14", "label": "CARTE 13/12/26 PICARD", "amount": -23.1}]
    assert read_statement(lbp)["rows"] == [{"date": "2026-12-12", "label": "ACHAT CB BOULANGERIE 11.12.26", "amount": -3.5}]
    assert read_statement(n26)["rows"] == [{"date": "2026-12-10", "label": "Spotify", "amount": -10.99}]
    assert read_statement(lcl)["rows"][0] == {"date": "2026-12-11", "label": "CB MONOP 10/12", "amount": -42.0}
