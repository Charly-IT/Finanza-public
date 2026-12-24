"""Relevés de banque : formats des banques, OFX, QIF, Excel, colonnes désignées à la main, import annulé, changement de format."""
import base64
import io
import os
import time
import zipfile

import pytest
from fastapi.testclient import TestClient

from finanza.api import create_app
from finanza.brokers import read_positions
from finanza.releves import parse_amount, parse_date, read_statement
from tests.releves_banques import FORMATS

b64 = lambda x: base64.b64encode(x if isinstance(x, bytes) else x.encode()).decode()  # noqa: E731
LIGNES = [("22/12/2026", "CARTE CARREFOUR", -42.10), ("20/12/2026", "PRLV NETFLIX", -9.99), ("18/12/2026", "SNCF", -18.5),
          ("10/12/2026", "LOYER", -720.0), ("05/12/2026", "CAFE", -2.5), ("03/12/2026", "VIR SALAIRE", 2460.0)]


def client(tmp_path, **profil):
    c = TestClient(create_app(str(tmp_path / "f.db"), lock=False, defaults=False))
    if profil:
        assert c.put("/api/profile", json=profil).status_code == 200
    return c


def classeur(lignes: list[list]) -> bytes:
    """Un .xlsx comme en écrit une banque : textes partagés, et dates en nombres avec un format de date (`(46378,)`)."""
    textes: list[str] = []

    def case(ref, v):
        if v is None:
            return ""
        if isinstance(v, tuple):
            return f'<c r="{ref}" s="1"><v>{v[0]}</v></c>'
        if isinstance(v, (int, float)):
            return f'<c r="{ref}"><v>{v}</v></c>'
        if v not in textes:
            textes.append(v)
        return f'<c r="{ref}" t="s"><v>{textes.index(v)}</v></c>'
    rows = "".join(f'<row r="{i + 1}">' + "".join(case(f"{chr(65 + j)}{i + 1}", v) for j, v in enumerate(r)) + "</row>" for i, r in enumerate(lignes))
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/workbook.xml", f'<workbook {ns}><sheets><sheet name="F" sheetId="1"/></sheets></workbook>')
        z.writestr("xl/styles.xml", f'<styleSheet {ns}><numFmts count="1"><numFmt numFmtId="164" formatCode="dd/mm/yyyy"/></numFmts>'
                                    '<cellXfs count="2"><xf numFmtId="0"/><xf numFmtId="164"/></cellXfs></styleSheet>')
        z.writestr("xl/worksheets/sheet1.xml", f"<worksheet {ns}><sheetData>{rows}</sheetData></worksheet>")
        z.writestr("xl/sharedStrings.xml", f"<sst {ns}>" + "".join(f"<si><t>{t}</t></si>" for t in textes) + "</sst>")
    return b.getvalue()


CLASSEUR = [["Compte courant", None, "Solde au 22/12/2026", 1250.33], [], ["Date operation", "Libelle operation", "Montant operation"],
            *[[(46378 - 22 + int(d[:2]),), l, a] for d, l, a in LIGNES]]


@pytest.mark.parametrize("nom", FORMATS)
def test_formats_des_banques(nom):
    f = FORMATS[nom]
    st = read_statement(f["t"].encode(f.get("enc", "utf-8")), country=f.get("pays", "FR"))
    achat, paye = f.get("mots", ("carrefour", "salaire"))
    ops = sorted((r["date"], r["amount"], r["label"].lower()) for r in st["rows"])
    assert [o[:2] for o in ops] == [("2026-12-03", 2460.0), ("2026-12-22", -42.1)], ops
    assert paye in ops[0][2] and achat in ops[1][2], ops
    assert (st["balance"] or {}).get("amount") == f.get("solde")


def test_dates_et_montants():
    assert parse_date("20261222") == parse_date("22 Dec 26") == parse_date("Dec 22, 2026") == parse_date("22. Dezember 2026") == "2026-12-22"
    assert parse_date("12/22/2026", "mdy") == "2026-12-22" and parse_date("12/22/2026") is None
    assert parse_date("CARTE 13/12/26 PICARD", strict=True) is None
    assert parse_amount("-42,10EUR") == -42.1 and parse_amount("(42.10)") == -42.1 and parse_amount("CHF 1'250.33") == 1250.33 and parse_amount("$1,250.33") == 1250.33
    assert parse_amount("2.460", ",") == 2460 and parse_amount("2.460") == 2.46
    assert parse_amount("42,10 €") == 42.1 and parse_amount("42.10 DR") == -42.1 and parse_amount("abc") is None and parse_amount("1e99") is None


def test_le_pays_tranche_les_dates_ambigues():
    t = "Date,Description,Amount\n12/04/2026,COFFEE,-2.50\n12/03/2026,RENT,-900.00\n"
    assert [r["date"] for r in read_statement(t.encode(), country="US")["rows"]] == ["2026-12-04", "2026-12-03"]
    assert [r["date"] for r in read_statement(t.encode(), country="FR")["rows"]] == ["2026-04-12", "2026-03-12"]
    sans_doute = t + "11/28/2026,SHOP,-10.00\n"                    # 28 ne peut pas être un mois
    assert read_statement(sans_doute.encode(), country="FR")["rows"][0]["date"] == "2026-12-04"


OFX = """OFXHEADER:100
DATA:OFXSGML
CHARSET:1252

<OFX><BANKMSGSRSV1><STMTTRNRS><STMTRS><CURDEF>EUR<BANKACCTFROM><ACCTID>000123</BANKACCTFROM><BANKTRANLIST>
%s</BANKTRANLIST><LEDGERBAL><BALAMT>1250.33<DTASOF>20261222</LEDGERBAL><AVAILBAL><BALAMT>1550.33<DTASOF>20261222</AVAILBAL></STMTRS></STMTTRNRS></BANKMSGSRSV1></OFX>
""" % "".join(f"<STMTTRN><TRNTYPE>OTHER<DTPOSTED>2026{d[3:5]}{d[:2]}<TRNAMT>{a:.2f}<FITID>F{i}<NAME>{l} N{i}</STMTTRN>\n" for i, (d, l, a) in enumerate(LIGNES))


def test_ofx_qif_excel():
    r = read_statement(OFX.encode("cp1252"))
    assert [(x["date"], x["amount"]) for x in r["rows"]] == [("2026-" + d[3:5] + "-" + d[:2], a) for d, _, a in LIGNES] and r["balance"] == {"amount": 1250.33, "date": "2026-12-22"}
    assert r["rows"][0]["ref"] == "F0" and r["rows"][0]["cur"] == "EUR" and r["format"] == "OFX"
    xml = '<?xml version="1.0"?><?OFX OFXHEADER="200"?><OFX><CURDEF>USD</CURDEF><BANKTRANLIST><STMTTRN><DTPOSTED>20261222120000[-5:EST]</DTPOSTED><TRNAMT>-42.10</TRNAMT><NAME>A &amp; B</NAME></STMTTRN></BANKTRANLIST></OFX>'
    assert read_statement(xml.encode())["rows"] == [{"date": "2026-12-22", "label": "A & B", "amount": -42.1, "cur": "USD"}]
    q = read_statement("!Type:Bank\nD22/12/2026\nT-42.10\nPCB CARREFOUR\n^\nD03/12/2026\nT2,460.00\nPSALAIRE\nMpaie\n^\n".encode())
    assert q["rows"] == [{"date": "2026-12-22", "label": "CB CARREFOUR", "amount": -42.1}, {"date": "2026-12-03", "label": "SALAIRE paie", "amount": 2460.0}]
    assert read_statement(b"!Type:Bank\nD12/22'26\nT-42.10\nPSHOP\n^\nD12/ 3'26\nT10\nPX\n^\n", country="US")["rows"][1]["date"] == "2026-12-03"
    x = read_statement(classeur(CLASSEUR))
    assert [(r["date"], r["amount"]) for r in x["rows"]] == [("2026-12-" + d[:2], a) for d, _, a in LIGNES] and x["balance"]["amount"] == 1250.33 and x["format"] == "Excel"
    page = "<html><table><tr><th>Date</th><th>Libellé</th><th>Montant</th></tr><tr><td>22/12/2026</td><td>CB&nbsp;CARREFOUR</td><td>-1&nbsp;042,10</td></tr></table></html>"
    assert read_statement(page.encode())["rows"] == [{"date": "2026-12-22", "label": "CB CARREFOUR", "amount": -1042.1}]


def test_fichiers_refuses():
    for raw, mot in ((b"%PDF-1.7 ...", "PDF"), (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"0" * 600, ".xlsx"), (b"", "vide"), (b"PK\x03\x04rien", "illisible"),
                     (b"Bonjour,\nvoici ma liste de courses.\n", "Colonnes"), (b"Date;Libelle;Montant\n;;\n", "Aucune")):
        with pytest.raises(ValueError, match=mot):
            read_statement(raw)


def test_operations_refusees_et_soldes_ne_comptent_pas():
    t = ("Type,Product,Started Date,Completed Date,Description,Amount,Fee,Currency,State,Balance\n"
         "CARD_PAYMENT,Current,2026-12-22 10:00:00,2026-12-23 10:00:00,Shop,-42.10,0.50,EUR,COMPLETED,57.40\n"
         "CARD_PAYMENT,Current,2026-12-21 10:00:00,,Hotel,-300.00,0.00,EUR,REVERTED,\n"
         "TOPUP,Current,2026-12-03 10:00:00,2026-12-03 10:00:00,Top-up,100.00,0.00,EUR,COMPLETED,100.00\n")
    r = read_statement(t.encode())
    assert [(x["label"], x["amount"]) for x in r["rows"]] == [("Shop", -42.6), ("Top-up", 100.0)] and r["balance"]["amount"] == 57.4       # frais compris
    t = ("Buchungstag;Vorgang;Betrag\n22.12.2026;REWE;-42,10\n01.12.2026;Anfangssaldo;1.292,43\n22.12.2026;Endsaldo;1.250,33\n")
    r = read_statement(t.encode())
    assert len(r["rows"]) == 1 and r["balance"] == {"amount": 1250.33, "date": "2026-12-22"}
    assert read_statement("Letzter Kontostand;;1.292,43\nBuchungstag;Verwendungszweck;Betrag\n22.12.2026;REWE;-42,10\n".encode())["balance"] is None    # solde d'avant


def test_cas_limites():
    lit = lambda t, **k: read_statement(t.encode(), **k)  # noqa: E731
    r = lit("Date;Libellé;Montant\n22/12/2026;SOLDE DE TOUT COMPTE ACME;1 830,20\n20/12/2026;SOLDE DU PRET AUTO;-900,00\n19/12/2026;Solde du compte;10,00\n")
    assert [x["amount"] for x in r["rows"]] == [1830.2, -900.0]                                      # une paie et un prêt, puis une vraie ligne de solde
    r = lit("Date;Libellé;Montant;Pointage\n22/12/2026;LOYER;-720,00;C\n20/12/2026;SNCF;-18,50;C\n")
    assert [x["amount"] for x in r["rows"]] == [-720.0, -18.5]                                       # « C » partout : pointé, pas crédit
    sans = "22/12/2026;CARREFOUR;-42,10\nCARTE 1234;PARIS;FRANCE\n20/12/2026;SNCF;-18,50\n18/12/2026;LOYER;-720,00\n"
    assert [x["amount"] for x in lit(sans)["rows"]] == [-42.1, -18.5, -720.0]                       # sans en-tête : la ligne de suite n'en est pas un
    vire = OFX.replace("<NAME>LOYER", "<BANKACCTTO><BANKID>1<ACCTID>999</BANKACCTTO><NAME>LOYER")
    assert lit(vire)["accounts"] == 1 and lit(vire)["balance"]["amount"] == 1250.33                  # le compte du destinataire n'est pas un compte du fichier


def test_colonnes_designees_puis_retenues(tmp_path):
    c = client(tmp_path)
    t = "Kiedy;Co;Ile;Uwagi\n" + "\n".join(f"{d};{l};{abs(a)};-" for d, l, a in LIGNES) + "\n"        # des tirets : une colonne vide, pas un sens
    p = c.post("/api/budget/preview", json={"data": b64(t)}).json()
    assert p["head"][0] == ["Kiedy", "Co", "Ile", "Uwagi"] and p["total"] == 6 and p["doubt"] and p["columns"]["label"] == "Co" and p["skipped"] == 0        # lu d'après le contenu ; tout est positif : à vérifier
    cols = {"date": 0, "label": 1, "amount": 2, "flip": True}
    p = c.post("/api/budget/preview", json={"data": b64(t), "cols": cols}).json()
    assert p["sample"][0]["amount"] == -42.1 and not p["doubt"] and p["at"] == {"date": 0, "label": 1, "amount": 2}
    assert c.post("/api/budget/import", json={"data": b64(t), "cols": cols, "name": "grudzien.csv"}).json()["added"] == 6
    suite = "Kiedy;Co;Ile;Uwagi\n28/12/2026;NOWY;7.5;x\n"                                         # le mois suivant : rien à redire
    assert c.post("/api/budget/preview", json={"data": b64(suite)}).json()["sample"][0]["amount"] == -7.5
    p = c.post("/api/budget/preview", json={"data": b64(suite)}).json()
    assert p["own"] and p["flip"] and p["at"] == {"date": 0, "label": 1, "amount": 2}                             # l'écran sait que ces colonnes ont été désignées
    assert c.post("/api/budget/preview", json={"data": b64(suite), "cols": {}}).json()["sample"][0]["amount"] == 7.5       # retour à la reconnaissance automatique
    assert c.post("/api/budget/preview", json={"data": b64(suite), "cols": {"date": 0}}).status_code == 422
    assert c.post("/api/budget/preview", json={"data": b64(suite), "cols": "x"}).status_code == 422
    inconnu = "a;b;c\nx1;y;z\nx2;y;z\n"
    p = c.post("/api/budget/preview", json={"data": b64(inconnu)}).json()
    assert p["choose"] and p["head"][1] == ["x1", "y", "z"]


def test_import_annule(tmp_path):
    c = client(tmp_path)
    t = "Date;Libellé;Montant\n" + "\n".join(f"{d};{l};{a}" for d, l, a in LIGNES)
    acc = c.post("/api/accounts", json={"name": "Courant", "type": "courant", "balance": 10, "date": "2026-12-01"}).json()["id"]
    c.post("/api/budget/tx", json={"date": "2026-12-19", "label": "Marché", "amount": "-20"})
    c.post("/api/budget/import", json={"data": b64(t), "account": acc, "name": "releve.csv"})
    i = c.get("/api/budget/imports").json()["items"]
    assert len(i) == 1 and i[0]["name"] == "releve.csv" and i[0]["added"] == 6 and i[0]["account_name"] == "Courant"
    assert c.post("/api/budget/import", json={"data": b64(t), "account": acc}).json()["added"] == 0 and len(c.get("/api/budget/imports").json()["items"]) == 1
    assert c.delete(f"/api/budget/imports/{i[0]['id']}").json() == {"removed": 6}
    assert [x["label"] for x in c.get("/api/budget/tx").json()["items"]] == ["Marché"] and c.get("/api/budget/imports").json()["items"] == []
    assert c.delete(f"/api/budget/imports/{i[0]['id']}").status_code == 404
    assert c.post("/api/budget/import", json={"data": b64(t), "account": acc}).json()["added"] == 6                       # on peut le refaire


def test_meme_compte_dans_deux_formats(tmp_path):
    c = client(tmp_path)
    acc = c.post("/api/accounts", json={"name": "Courant", "type": "courant", "balance": 10, "date": "2026-12-01"}).json()["id"]
    t = "Date;Libellé;Montant\n" + "\n".join(f"{d};{l};{a}" for d, l, a in LIGNES)
    assert c.post("/api/budget/import", json={"data": b64(t), "account": acc}).json()["added"] == 6
    assert c.post("/api/budget/import", json={"data": b64(OFX), "account": acc}).json()["added"] == 0                 # autres libellés, mêmes opérations
    assert c.post("/api/budget/import", json={"data": b64(classeur(CLASSEUR)), "account": acc}).json()["added"] == 0
    seule = OFX.split("<STMTTRN>")[0] + "<STMTTRN><DTPOSTED>20261222<TRNAMT>-42.10<NAME>CB CARREF 2212</STMTTRN></BANKTRANLIST></OFX>"
    c2 = client(tmp_path / "b") if (tmp_path / "b").mkdir() is None else None
    acc2 = c2.post("/api/accounts", json={"name": "Courant", "type": "courant", "balance": 10, "date": "2026-12-01"}).json()["id"]
    assert c2.post("/api/budget/import", json={"data": b64(t), "account": acc2}).json()["added"] == 6
    assert c2.post("/api/budget/import", json={"data": b64(seule), "account": acc2}).json()["added"] == 0             # une seule ligne en commun, et c'est la seule du fichier
    autre = "Date,Description,Amount\n2026-12-22,Autre,-42.10\n2026-12-15,Encore,-1.00\n"                            # un seul montant en commun : rien de sûr
    assert c.post("/api/budget/import", json={"data": b64(autre), "account": acc}).json()["added"] == 2


def test_dossier_surveille_et_excel(tmp_path):
    c = client(tmp_path)
    d = tmp_path / "Telechargements"
    d.mkdir()
    acc = c.post("/api/accounts", json={"name": "Courant", "type": "courant", "balance": 10, "date": "2026-12-01"}).json()["id"]
    c.post("/api/watch", json={"folder": str(d), "account": acc})
    planning = classeur([["Date", "Tâche", "Heures"], *[[(46378 - i,), f"Projet {i}", 7.5] for i in range(8)]])
    (d / "planning.xlsx").write_bytes(planning)                    # un classeur quelconque du dossier n'entre jamais dans le budget
    (d / "releve.xlsx").write_bytes(classeur(CLASSEUR))
    assert c.post("/api/watch/scan").json()["added"] == 0
    c.post("/api/budget/import", json={"data": b64(classeur(CLASSEUR[:-1])), "account": acc})       # importé une fois à la main : le format est connu
    (d / "releve2.xlsx").write_bytes(classeur([*CLASSEUR, [(46379,), "CB BOULANGERIE", -3.2]]))
    r = c.post("/api/watch/scan").json()
    assert r["added"] == 2 and c.get("/api/budget/imports").json()["items"][0]["name"] == "releve2.xlsx"
    (d / "export.ofx").write_bytes(OFX.encode())
    assert c.post("/api/watch/scan").json()["added"] == 0


def test_regle_d_avant_n_importe_pas_les_vieux_classeurs(tmp_path):
    from finanza.db import Database
    d = tmp_path / "Telechargements"
    d.mkdir()
    (d / "vieux.ofx").write_bytes(OFX.encode())
    os.utime(d / "vieux.ofx", (time.time() - 3600,) * 2)
    c = client(tmp_path)
    acc = c.post("/api/accounts", json={"name": "Courant", "type": "courant", "balance": 10, "date": "2026-12-01"}).json()["id"]
    c.post("/api/watch", json={"folder": str(d), "account": acc})
    db = Database(str(tmp_path / "f.db"))
    w = db.kv_get("watch", None)                                   # la règle, telle que l'écrivait la 1.15 : elle ne connaissait que les CSV
    w.pop("since"), w.update(seen={})
    db.kv_set("watch", w)
    assert c.post("/api/watch/scan").json()["added"] == 0
    os.utime(d / "vieux.ofx", (time.time() + 5,) * 2)                                                 # téléchargé depuis
    assert c.post("/api/watch/scan").json()["added"] == 6


# --- courtiers ---------------------------------------------------------------------------------------------
W = "LU1681043599"
COURTIERS = {
    "Bourse Direct": (f"Valeur;Code;Quantité;PRU;Cours;Valorisation\nAMUNDI MSCI WORLD;{W};12;520.000;706.88;8482.56\nTotal;;;;;8482.56\n", [(W, 12, 520.0)]),
    "Degiro (anglais)": ('Product,Symbol/ISIN,Amount,Closing,Local value,,Value in EUR\n"APPLE INC",US0378331005,3,337.76,USD,1013.28,866.05\n'
                         '"CASH & CASH FUND & FTX CASH (EUR)",,,,EUR,12.40,12.40\n', [("US0378331005", 3, None)]),
    "ING (Allemagne)": (f"Depotbewertung\n\nISIN;Wertpapiername;Stück/Nominale;Einstandskurs;;Einstandswert;;Kurs;\n{W};Amundi;12 Stück;520,00;EUR;6.240,00;EUR;706,88;EUR\n", [(W, 12, 520.0)]),
    "Fineco (Italie)": (classeur([["Portafoglio"], ["Titolo", "ISIN", "Quantità", "P.zo medio di carico", "Valore di carico"], ["AMUNDI", W, 12, 520, 6240], ["Totale", None, None, None, 6240]]),
                        [(W, 12, 520.0)]),
    "MyInvestor (Espagne)": (f"Nombre;ISIN;Participaciones;Coste medio;Valor de mercado\nAMUNDI;{W};12,345;520,00;8.726,43\n", [(W, 12.345, 520.0)]),
    "Schwab": ('"Positions for account ...123"\n\n"Symbol","Description","Qty (Quantity)","Price","Cost Basis"\n"AAPL","APPLE INC","1,200","$250.00","$144,300.00"\n'
               '"Cash & Cash Investments","--","--","--","--"\n"Account Total","","--","--","$144,300.00"\n', [("AAPL", 1200, 120.25)]),
    "Interactive Brokers": ('Statement,Header,Field Name,Field Value\nStatement,Data,BrokerName,Interactive Brokers\n'
                            'Open Positions,Header,DataDiscriminator,Asset Category,Currency,Symbol,Quantity,Mult,Cost Price,Cost Basis,Close Price,Value,Unrealized P/L,Code\n'
                            'Open Positions,Data,Summary,Stocks,EUR,VWCE,10,1,105.5,1055,140.2,1402,347,\nOpen Positions,Data,Lot,Stocks,EUR,VWCE,4,,100,400,,,,\n'
                            'Open Positions,Data,Summary,Stocks,USD,AAPL,"1,200",1,120.25,144300,250,300000,155700,\nOpen Positions,Total,,Stocks,EUR,,,,,1055,,1402,347,\n'
                            'Trades,Header,DataDiscriminator,Asset Category,Currency,Symbol,Date/Time,Quantity,T. Price\nTrades,Data,Order,Stocks,EUR,VWCE,"2026-12-01, 10:00:00",10,105\n',
                            [("VWCE", 10, 105.5), ("AAPL", 1200, 120.25)]),
    "Un titre nommé Total": ("Libellé;ISIN;Quantité;PRU\nTOTALENERGIES;FR0000120271;10;52,30\nTotal;;10;\n", [("FR0000120271", 10, 52.3)]),
}


@pytest.mark.parametrize("nom", COURTIERS)
def test_positions_des_courtiers(nom):
    t, attendu = COURTIERS[nom]
    r = read_positions(t if isinstance(t, bytes) else t.encode())["rows"]
    assert [(x["isin"] or x["symbol"], x["qty"], x["pru"]) for x in r] == attendu
