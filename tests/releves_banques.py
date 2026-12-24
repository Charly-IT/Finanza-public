"""Les colonnes des exports de banques, relevées sur leurs formats publics, avec deux opérations inventées : un achat de 42,10 le
22 décembre et un salaire de 2 460 le 3. `mots` : ce que doivent dire leurs libellés ; `solde` : celui du compte, quand le fichier le donne."""
FORMATS = {
    "Caisse d'Epargne": dict(enc="cp1252", t="""Date de comptabilisation;Libelle simplifie;Libelle operation;Reference;Informations complementaires;Type operation;Categorie;Sous categorie;Debit;Credit;Date operation;Date de valeur;Pointage operation
22/12/2026;CARREFOUR;CB CARREFOUR FACT 211226;AB1;;Carte bancaire;Alimentation;Hyper;-42,10;;22/12/2026;22/12/2026;0
03/12/2026;SALAIRE ACME;VIR SALAIRE ACME;AB2;;Virement;Revenus;Salaires;;+2460,00;03/12/2026;03/12/2026;0"""),
    "Caisse d'Epargne (ancien)": dict(enc="cp1252", solde=1250.33, t="""Code de la banque : 12345;Code de l'agence : 00001;Date de début de téléchargement : 01/12/2026;Date de fin de téléchargement : 22/12/2026;
Numéro de compte : 01234567890;Nom du compte : COMPTE DE DEPOT;Devise : EUR;

Solde en fin de période;;;;1250,33
Date;Numéro d'opération;Libellé;Débit;Crédit;Détail;
22/12/2026;A1;CB CARREFOUR;-42,10;;CB CARREFOUR FACT 211226;
03/12/2026;A2;VIR SALAIRE;;2460,00;SALAIRE;
Solde en début de période;;;;1292,43;"""),
    "Credit Mutuel / CIC": dict(enc="cp1252", solde=1250.33, t="""Date;Date de valeur;Débit;Crédit;Libellé;Solde
22/12/2026;22/12/2026;-42,10;;PAIEMENT CB 2112 CARREFOUR;1250,33
03/12/2026;03/12/2026;;2460,00;VIR SALAIRE ACME;1292,43"""),
    "Fortuneo": dict(enc="cp1252", t="""Date opération;Date valeur;libellé;Débit;Crédit;
22/12/2026;22/12/2026;CARTE 21/12 CARREFOUR;-42,10;;
03/12/2026;03/12/2026;VIR SALAIRE;;2460,00;"""),
    "BNP Paribas (en-tete)": dict(enc="cp1252", t="""Date operation;Categorie operation;Sous Categorie operation;Libelle operation;Montant operation;Pointage operation
22/12/2026;Alimentation;Supermarche;FACTURE CARTE DU 211226 CARREFOUR;-42,10;0
03/12/2026;Revenus;Salaires;VIR SEPA RECU SALAIRE;2 460,00;0"""),
    "Revolut (fr)": dict(solde=1250.33, t="""Type,Produit,Date de début,Date de fin,Description,Montant,Frais,Devise,État,Solde
Paiement par carte,Valeur actuelle,2026-12-22 18:02:11,2026-12-23 09:11:02,Carrefour,-42.10,0.00,EUR,TERMINÉ,1250.33
Paiement par carte,Valeur actuelle,2026-12-21 18:02:11,,Hotel annule,-300.00,0.00,EUR,ANNULÉ,
Ajout de fonds,Valeur actuelle,2026-12-03 08:00:00,2026-12-03 08:00:01,Salaire Acme,2460.00,0.00,EUR,TERMINÉ,1292.43"""),
    "N26 (2024)": dict(t=""""Booking Date","Value Date","Partner Name","Partner Iban",Type,"Payment Reference","Account Name","Amount (EUR)","Original Amount","Original Currency","Exchange Rate"
2026-12-22,2026-12-22,CARREFOUR,,Presentment,,"Compte principal",-42.1,42.1,EUR,1
2026-12-03,2026-12-03,"ACME SALAIRE",FR761,"Credit Transfer","Paie decembre","Compte principal",2460,,,"""),
    "N26 (fr)": dict(t=""""Date","Bénéficiaire","Numéro de compte","Type de transaction","Référence de paiement","Montant (EUR)","Montant (Devise étrangère)","Sélectionnez la devise étrangère","Taux de change"
"2026-12-22","CARREFOUR","","Paiement MasterCard","","-42.1","-42.1","EUR","1.0"
"2026-12-03","SALAIRE ACME","FR761","Revenu","Paie","2460.0","","","\""""),
    "Wise": dict(solde=1250.33, t=""""TransferWise ID",Date,Amount,Currency,Description,"Payment Reference","Running Balance","Exchange From","Exchange To","Exchange Rate","Payer Name","Payee Name","Payee Account Number",Merchant,"Total fees"
CARD-1,22-12-2026,-42.10,EUR,"Card transaction issued by Carrefour",,1250.33,,,,,,,Carrefour,0.00
TRANSFER-2,03-12-2026,2460.00,EUR,"Received money Salaire Acme",,1292.43,,,,Acme,,,,0.00"""),
    "BNP Fortis (Belgique)": dict(t="""Nº de séquence;Date d'exécution;Date valeur;Montant;Devise du compte;Numéro de compte;Type de transaction;Contrepartie;Nom de la contrepartie;Communication;Détails;Statut;Motif du refus
2026-00123;22/12/2026;22/12/2026;-42,10;EUR;BE12;Paiement par carte;;CARREFOUR;;PAIEMENT AVEC LA CARTE CARREFOUR BRUXELLES;Accepté;
2026-00100;03/12/2026;03/12/2026;2460,00;EUR;BE12;Virement en euros;BE99;ACME;SALAIRE DECEMBRE;VIREMENT SALAIRE;Accepté;"""),
    "Belfius (Belgique)": dict(enc="cp1252", solde=1250.33, t="""Date de comptabilisation à partir de;01/12/2026
Dernier solde;1250,33 EUR

Compte;Date de comptabilisation;Numéro d'extrait;Numéro de transaction;Compte contrepartie;Nom contrepartie contient;Rue et numéro;Code postal et localité;Transaction;Date valeur;Montant;Devise;BIC;Code pays;Communications
BE12;22/12/2026;12;34;;CARREFOUR;;;ACHAT BANCONTACT CARREFOUR;22/12/2026;-42,10;EUR;;;
BE12;03/12/2026;11;30;BE99;ACME;;;VIREMENT SALAIRE ACME;03/12/2026;2460,00;EUR;;;SALAIRE"""),
    "PayPal (fr)": dict(t=""""Date","Heure","Fuseau horaire","Nom","Type","État","Devise","Avant commission","Commission","Net","De l'adresse email"
"22/12/2026","18:02:11","CET","CARREFOUR","Paiement Express Checkout","Terminé","EUR","-42,10","0,00","-42,10","x"
"03/12/2026","08:00:00","CET","SALAIRE ACME","Paiement reçu","Terminé","EUR","2.460,00","0,00","2.460,00","x\""""),
    "Sparkasse": dict(enc="cp1252", mots=("rewe", "gehalt"), t=""""Auftragskonto";"Buchungstag";"Valutadatum";"Buchungstext";"Verwendungszweck";"Glaeubiger ID";"Mandatsreferenz";"Beguenstigter/Zahlungspflichtiger";"Kontonummer/IBAN";"BIC (SWIFT-Code)";"Betrag";"Waehrung";"Info"
"DE12345678901234567890";"22.12.26";"22.12.26";"KARTENZAHLUNG";"2026-12-21T18:02 Debitk.1";"";"";"REWE Markt GmbH";"DE99345678901234567890";"XXXDEXX";"-42,10";"EUR";"Umsatz gebucht"
"DE12345678901234567890";"03.12.26";"03.12.26";"GUTSCHRIFT";"Gehalt Dezember";"";"";"ACME GmbH";"DE88345678901234567890";"XXXDEXX";"2.460,00";"EUR";"Umsatz gebucht\""""),
    "DKB": dict(solde=1250.33, mots=("rewe", "gehalt"), t=""""Girokonto";"DE12345678901234567890"
""
"Kontostand vom 22.12.2026:";"1.250,33 €"
""
"Buchungsdatum";"Wertstellung";"Status";"Zahlungspflichtige*r";"Zahlungsempfänger*in";"Verwendungszweck";"Umsatztyp";"IBAN";"Betrag (€)";"Gläubiger-ID";"Mandatsreferenz";"Kundenreferenz"
"22.12.26";"22.12.26";"Gebucht";"ISSUER";"REWE";"VISA Debitkartenumsatz";"Ausgang";"DE99";"-42,1";"";"";"4801"
"03.12.26";"03.12.26";"Gebucht";"ACME GmbH";"Titulaire";"Gehalt Dezember";"Eingang";"DE88";"2.460";"";"";"\""""),
    "ING (Allemagne)": dict(enc="cp1252", solde=1250.33, mots=("rewe", "gehalt"), t="""Umsatzanzeige;Datei erstellt am: 22.12.2026 10:11

IBAN;DE12 3456
Kontoname;Girokonto
Bank;ING
Kunde;Titulaire
Zeitraum;01.12.2026 - 22.12.2026
Saldo;1.250,33;EUR

Sortierung;Datum absteigend

Buchung;Wertstellungsdatum;Auftraggeber/Empfänger;Buchungstext;Verwendungszweck;Saldo;Währung;Betrag;Währung
22.12.2026;22.12.2026;REWE;Lastschrift;REWE SAGT DANKE;1.250,33;EUR;-42,10;EUR
03.12.2026;03.12.2026;ACME;Gehalt/Rente;Gehalt Dezember;1.292,43;EUR;2.460,00;EUR"""),
    "Commerzbank": dict(mots=("rewe", "gehalt"), t="""Buchungstag;Wertstellung;Umsatzart;Buchungstext;Betrag;Währung;IBAN Auftraggeberkonto;Kategorie
22.12.2026;22.12.2026;Lastschrift;REWE SAGT DANKE 1234;-42,10;EUR;DE12345678901234567890;
03.12.2026;03.12.2026;Gutschrift;ACME Gehalt Dezember;2460,00;EUR;DE12345678901234567890;"""),
    "UBS (Suisse)": dict(solde=1250.33, mots=("rewe", "gehalt"), t="""Kontonummer:;0123;
Schlusssaldo:;1250.33;

Abschlussdatum;Abschlusszeit;Buchungsdatum;Valutadatum;Währung;Belastung;Gutschrift;Einzelbetrag;Saldo;Transaktions-Nr.;Beschreibung1;Beschreibung2;Beschreibung3;Fussnoten
2026-12-22;18:02:11;2026-12-22;2026-12-22;CHF;-42.10;;;1250.33;99;REWE;Zahlung;;
2026-12-03;08:00:00;2026-12-03;2026-12-03;CHF;;2460.00;;1292.43;98;ACME Gehalt;Gutschrift;;"""),
    "Santander (Espagne)": dict(solde=1250.33, t="""Fecha Operación;Fecha Valor;Concepto;Importe EUR;Saldo
22/12/2026;22/12/2026;COMPRA TARJ. CARREFOUR;-42,10;1.250,33
03/12/2026;03/12/2026;NOMINA SALAIRE;2.460,00;1.292,43"""),
    "CaixaBank": dict(solde=1250.33, t="""Concepto;Fecha;Importe;Saldo
CARREFOUR;22/12/2026;-42,10EUR;+1.250,33EUR
SALAIRE ACME;03/12/2026;2.460,00EUR;+1.292,43EUR"""),
    "UniCredit": dict(enc="cp1252", t="""Data Registrazione;Data valuta;Descrizione;Importo (EUR);
22.12.2026;22.12.2026;PAGAMENTO CARTA CARREFOUR;-42,10;
03.12.2026;03.12.2026;BONIFICO SALAIRE;2.460,00;"""),
    "Poste Italiane": dict(t="""Data Contabile;Data Valuta;Addebiti (euro);Accrediti (euro);Descrizione operazioni
22/12/2026;22/12/2026;42,10;;PAGAMENTO CARREFOUR
03/12/2026;03/12/2026;;2.460,00;BONIFICO SALAIRE"""),
    "CGD (Portugal)": dict(enc="cp1252", solde=1250.33, t="""Consultar saldos e movimentos à ordem - 22-12-2026

Conta ;0123 - EUR - Conta
Data de início ;01-12-2026
Data de fim ;22-12-2026

Data mov. ;Data valor ;Descrição ;Débito ;Crédito ;Saldo contabilístico ;Saldo disponível ;Categoria ;
22-12-2026;22-12-2026;COMPRA CARREFOUR ;42,10;;1.250,33;1.250,33;COMPRAS ;
03-12-2026;03-12-2026;TFI SALAIRE ;;2.460,00;1.292,43;1.292,43;Diversos ;"""),
    "ING (Pays-Bas)": dict(t=""""Datum","Naam / Omschrijving","Rekening","Tegenrekening","Code","Af Bij","Bedrag (EUR)","Mutatiesoort","Mededelingen"
"20261222","CARREFOUR","NL12INGB0001234567","","BA","Af","42,10","Betaalautomaat","Pasvolgnr: 001"
"20261203","SALAIRE ACME","NL12INGB0001234567","NL99","GT","Bij","2460,00","Online bankieren","Salaris\""""),
    "Rabobank": dict(solde=1250.33, t=""""IBAN/BBAN","Munt","BIC","Volgnr","Datum","Rentedatum","Bedrag","Saldo na trn","Tegenrekening IBAN/BBAN","Naam tegenpartij","Naam uiteindelijke partij","Naam initiërende partij","BIC tegenpartij","Code","Batch ID","Transactiereferentie","Machtigingskenmerk","Incassant ID","Betalingskenmerk","Omschrijving-1","Omschrijving-2","Omschrijving-3"
"NL12RABO0123456789","EUR","RABONL2U","000000000000001234","2026-12-22","2026-12-22","-42,10","+1250,33","","CARREFOUR","","","","bc","","","","","","Betaalautomaat 18:02"," "," "
"NL12RABO0123456789","EUR","RABONL2U","000000000000001230","2026-12-03","2026-12-03","+2460,00","+1292,43","NL99","SALAIRE ACME","","","","cb","","","","","","Salaris"," "," \""""),
    "Lloyds": dict(solde=1250.33, t="""Transaction Date,Transaction Type,Sort Code,Account Number,Transaction Description,Debit Amount,Credit Amount,Balance
22/12/2026,DEB,'11-22-33,12345678,CARREFOUR,42.10,,1250.33
03/12/2026,BGC,'11-22-33,12345678,SALAIRE ACME,,2460.00,1292.43"""),
    "Barclays": dict(t="""Number,Date,Account,Amount,Subcategory,Memo
 ,22/12/2026,20-11-22 12345678,-42.10,Card Purchase,CARREFOUR ON 21 DEC
 ,03/12/2026,20-11-22 12345678,2460.00,Direct Credit,SALAIRE ACME"""),
    "Starling": dict(solde=1250.33, t="""Date,Counter Party,Reference,Type,Amount (GBP),Balance (GBP),Spending Category,Notes
22/12/2026,CARREFOUR,,CONTACTLESS,-42.10,1250.33,GROCERIES,
03/12/2026,SALAIRE ACME,PAY DEC,FASTER PAYMENT,2460.00,1292.43,INCOME,"""),
    "Monzo": dict(t="""Transaction ID,Date,Time,Type,Name,Emoji,Category,Amount,Currency,Local amount,Local currency,Notes and #tags,Address,Receipt,Description,Category split,Money Out,Money In
tx_1,22/12/2026,18:02:11,Card payment,CARREFOUR,,Groceries,-42.10,GBP,-42.10,GBP,,,,CARREFOUR LONDON,,-42.10,
tx_2,03/12/2026,08:00:00,Faster payment,SALAIRE ACME,,Income,2460.00,GBP,2460.00,GBP,,,,SALAIRE,,,2460.00"""),
    "Chase": dict(pays="US", solde=1250.33, t="""Details,Posting Date,Description,Amount,Type,Balance,Check or Slip #
DEBIT,12/22/2026,CARREFOUR 1234,-42.10,DEBIT_CARD,1250.33,
CREDIT,12/03/2026,ACME SALAIRE PPD,2460.00,ACH_CREDIT,1292.43,"""),
    "Capital One": dict(pays="US", solde=1250.33, t="""Account Number,Transaction Description,Transaction Date,Transaction Type,Transaction Amount,Balance
1234,CARREFOUR 99,12/22/26,Debit,42.1,1250.33
1234,Deposit SALAIRE,12/03/26,Credit,2460,1292.43"""),
    "Bank of America": dict(pays="US", solde=1250.33, t="""Description,,Summary Amt.
Beginning balance as of 12/01/2026,,"1,292.43"
Total credits,,"2,460.00"
Ending balance as of 12/22/2026,,"1,250.33"

Date,Description,Amount,Running Bal.
12/03/2026,"ACME SALAIRE","2,460.00","1,292.43"
12/22/2026,"CARREFOUR 12/21 PURCHASE","-42.10","1,250.33\""""),
    "Wells Fargo (sans en-tete)": dict(pays="US", t=""""12/22/2026","-42.10","*","","PURCHASE CARREFOUR"
"12/03/2026","2460.00","*","","ACME SALAIRE PAYROLL\""""),
    "TD Canada (sans en-tete)": dict(pays="CA", solde=1250.33, t="""12/22/2026,CARREFOUR 1234,42.10,,1250.33
12/03/2026,ACME SALAIRE,,2460.00,1292.43"""),
    "RBC (Canada)": dict(pays="CA", t=""""Account Type","Account Number","Transaction Date","Cheque Number","Description 1","Description 2","CAD$","USD$"
Chequing,01234-1234567,12/22/2026,,"CARREFOUR","",-42.10,,
Chequing,01234-1234567,12/3/2026,,"PAYROLL","SALAIRE ACME",2460.00,,"""),
    "easybank (Autriche, sans en-tete)": dict(t="""AT12;BG/000001 CARREFOUR WIEN 1010;22.12.2026;22.12.2026;-42,10;EUR
AT12;SALAIRE ACME BG/000002;03.12.2026;03.12.2026;+2.460,00;EUR"""),
    "BNP Fortis (nl)": dict(t="""Volgnummer;Uitvoeringsdatum;Valutadatum;Bedrag;Valuta rekening;Rekeningnummer;Type verrichting;Tegenpartij;Naam van de tegenpartij;Mededeling;Details;Status;Reden van weigering
2026-123;22/12/2026;22/12/2026;-42,10;EUR;BE12;Betaling met kaart;;CARREFOUR;;BETALING MET DEBETKAART CARREFOUR;Geaccepteerd;
2026-100;03/12/2026;03/12/2026;2460,00;EUR;BE12;Overschrijving in euro;BE98;ACME;SALAIRE DEC;OVERSCHRIJVING;Geaccepteerd;
2026-099;02/12/2026;02/12/2026;-500,00;EUR;BE12;Overschrijving in euro;BE98;HUUR;;X;Geweigerd;Saldo ontoereikend"""),
    "KBC (Belgique)": dict(solde=1250.33, t="""Rekeningnummer;Rubrieknaam;Naam;Munt;Afschriftnummer;Datum;Omschrijving;Valuta;Bedrag;Saldo;credit;debet;rekeningnummer tegenpartij;BIC tegenpartij;Naam tegenpartij;Adres tegenpartij;gestructureerde mededeling;Vrije mededeling
BE12;;TITULAIRE;EUR;002;22/12/2026;BETALING VIA BANCONTACT CARREFOUR;22/12/2026;-42,10;1250,33;;-42,10;;;;;;
BE12;;TITULAIRE;EUR;002;03/12/2026;OVERSCHRIJVING SALAIRE ACME;03/12/2026;2460,00;1292,43;2460,00;;BE98;;ACME;;;"""),
    "Keytrade": dict(t="""Uittreksel;Datum;Valutadatum;Rekening;Omschrijving;Bedrag;Valuta
;22.12.2026;22.12.2026;-;Aankoop CARREFOUR;-42,10;EUR
;03.12.2026;03.12.2026;BE98;Overschrijving SALAIRE;2.460,00;EUR"""),
    "Neon (Suisse)": dict(t=""""Date";"Amount";"Original amount";"Original currency";"Exchange rate";"Description";"Subject";"Category";"Tags";"Wise";"Spaces"
"2026-12-22";"-42.10";"";"";"";"CARREFOUR";;"food";"";"no";"no"
"2026-12-03";"2460.00";"";"";"";"SALAIRE ACME";;"income";"";"no";"no\""""),
    "SwissCard": dict(t="""Transaction date,Description,Merchant,Card number,Currency,Amount,Foreign Currency,Amount in foreign currency,Debit/Credit,Status,Merchant Category,Registered Category
22.12.2026,"CARREFOUR 12, GENEVE",CARREFOUR,1234,CHF,42.10,,,Debit,Posted,GROCERY,X
03.12.2026,"SALAIRE REMBOURSE",ACME,1234,CHF,-2460.00,,,Credit,Posted,X,X"""),
    "ZKB (Suisse)": dict(solde=1250.33, t="""Datum;Buchungstext;Whg;Betrag Detail;ZKB-Referenz;Referenznummer;Belastung CHF;Gutschrift CHF;Valuta;Saldo CHF;Zahlungszweck;Details
22.12.2026;Einkauf ZKB Visa Debit Card CARREFOUR;;;Z1;;42.10;;22.12.2026;1250.33;;
03.12.2026;Gutschrift: SALAIRE ACME;;;Z2;;;2460.00;03.12.2026;1292.43;;"""),
    "Deutsche Bank": dict(solde=1250.33, t="""Umsätze Girokonto;;;Kundennummer: 123
01.12.2026 - 22.12.2026
Letzter Kontostand;;;;1.292,43;EUR
Vorgemerkte und noch nicht gebuchte Umsätze sind nicht Bestandteil dieser Übersicht.
Buchungstag;Wert;Umsatzart;Begünstigter / Auftraggeber;Verwendungszweck;IBAN;BIC;Kundenreferenz;Mandatsreferenz ;Gläubiger ID;Fremde Gebühren;Betrag;Abweichender Empfänger;Anzahl der Aufträge;Anzahl der Schecks;Soll;Haben;Währung
22.12.2026;22.12.2026;Kartenzahlung;CARREFOUR;2026-12-21 Karte;DE1;X;;;;;-42,10;;;;-42,10;;EUR
03.12.2026;03.12.2026;Gutschrift;ACME;SALAIRE Dezember;DE2;X;;;;;2.460,00;;;;;2.460,00;EUR
Kontostand;22.12.2026;;;1.250,33;EUR"""),
    "Deutsche Bank (2024)": dict(t="""Umsätze;;;
Konto;Filial-/Kontonummer;IBAN;Währung
AktivKonto;123;DE12;EUR

1.12.2026 - 22.12.2026
Letzter Kontostand;;;;1.292,43;EUR
Buchungstag;Wert;Umsatzart;Begünstigter / Auftraggeber;Verwendungszweck;IBAN / Kontonummer;BIC;Kundenreferenz;Mandatsreferenz;Gläubiger ID;Fremde Gebühren;Betrag;Abweichender Empfänger;Anzahl der Aufträge;Anzahl der Schecks;Soll;Haben;Währung
22.12.2026;22.12.2026;"Debitkartenzahlung";CARREFOUR;Karte;DE1;;;;;;-42,1;;;;-42,1;;EUR
3.12.2026;3.12.2026;Gutschrift;ACME;SALAIRE;DE2;;;;;;2.460;;;;;2.460;EUR"""),
    "Volksbank (13 lignes avant, H/S)": dict(solde=1250.33, t=""""Volksbank eG"

"Umsatzanzeige"

"BLZ:";"12345678";;"Datum:";"22.12.2026"
"Konto:";"123456";;"Uhrzeit:";"10:11:12"
"Abfrage von:";"Titulaire";;"Kontoinhaber:";"Titulaire"

"Zeitraum:";;"von:";"01.12.2026";"bis:";"22.12.2026"
"Betrag in EUR:";;"von:";" ";"bis:";" "
"Primanotanummer:";" ";"Textschlüssel:";" "

"Buchungstag";"Valuta";"Auftraggeber/Zahlungsempfänger";"Empfänger/Zahlungspflichtiger";"Konto-Nr.";"IBAN";"BLZ";"BIC";"Vorgang/Verwendungszweck";"Kundenreferenz";"Währung";"Umsatz";" "
"22.12.2026";"22.12.2026";"Titulaire";"CARREFOUR";;"DE1";;"X";"Basislastschrift EREF 1";"";"EUR";"42,10";"S"
"03.12.2026";"03.12.2026";"Titulaire";"ACME";;"DE2";;"X";"Lohn SALAIRE";"";"EUR";"2.460,00";"H"

"01.12.2026";;;;;;;;"Anfangssaldo";"EUR";"-1.167,57";"H"
"22.12.2026";;;;;;;;"Endsaldo";"EUR";"1.250,33";"H\""""),
    "Volksbank (soldes alignes)": dict(solde=1250.33, t=""""Volksbank eG"

"Umsatzanzeige"

"BLZ:";"12345678";;"Datum:";"22.12.2026"
"Konto:";"123456";;"Uhrzeit:";"10:11:12"
"Abfrage von:";"Titulaire";;"Kontoinhaber:";"Titulaire"

"Zeitraum:";;"von:";"01.12.2026";"bis:";"22.12.2026"
"Betrag in EUR:";;"von:";" ";"bis:";" "
"Primanotanummer:";" ";"Textschlüssel:";" "

"Buchungstag";"Valuta";"Auftraggeber/Zahlungsempfänger";"Empfänger/Zahlungspflichtiger";"Konto-Nr.";"IBAN";"BLZ";"BIC";"Vorgang/Verwendungszweck";"Kundenreferenz";"Währung";"Umsatz";" "
"22.12.2026";"22.12.2026";"Titulaire";"CARREFOUR";;"DE1";;"X";"Basislastschrift EREF 1";"";"EUR";"42,10";"S"
"03.12.2026";"03.12.2026";"Titulaire";"ACME";;"DE2";;"X";"Lohn SALAIRE";"";"EUR";"2.460,00";"H"

"01.12.2026";;;;;;;;;"Anfangssaldo";"EUR";"-1.167,57";"H"
"22.12.2026";;;;;;;;;"Endsaldo";"EUR";"1.250,33";"H\""""),
    "Volksbank (nouveau)": dict(solde=1250.33, t="""Bezeichnung Auftragskonto;IBAN Auftragskonto;BIC Auftragskonto;Bankname Auftragskonto;Buchungstag;Valutadatum;Name Zahlungsbeteiligter;IBAN Zahlungsbeteiligter;BIC (SWIFT-Code) Zahlungsbeteiligter;Buchungstext;Verwendungszweck;Betrag;Waehrung;Saldo nach Buchung;Bemerkung;Gekennzeichneter Umsatz;Glaeubiger ID;Mandatsreferenz
Konto;DE12;X;Volksbank;22.12.2026;22.12.2026;CARREFOUR;DE1;X;Kartenzahlung;girocard;-42,10;EUR;1250,33;;;;
Konto;DE12;X;Volksbank;03.12.2026;03.12.2026;ACME;DE2;X;Lohn;SALAIRE 12;2460,00;EUR;1292,43;;;;"""),
    "KNAB": dict(t="""KNAB EXPORT;;;;;;;;;;;;;;;
"Rekeningnummer";"Transactiedatum";"Valutacode";"CreditDebet";"Bedrag";"Tegenrekeningnummer";"Tegenrekeninghouder";"Valutadatum";"Betaalwijze";"Omschrijving";"Type betaling";"Machtigingsnummer";"Incassant ID";"Adres";"Referentie";"Boekdatum";
"NL12";"22-12-2026";"EUR";"D";"42,10";"";"CARREFOUR";"22-12-2026";"Betaalautomaat";"PAS 1";"";"";"";"";"R1";"22-12-2026";
"NL12";"03-12-2026";"EUR";"C";"2460,00";"NL99";"ACME";"03-12-2026";"Overboeking";"SALAIRE dec";"";"";"";"";"R2";"03-12-2026";"""),
    "Bunq": dict(t=""""Date","Interest Date","Amount","Account","Counterparty","Name","Description"
"2026-12-22","2026-12-22","-42.10","NL12","","CARREFOUR","CARREFOUR Amsterdam, NL"
"2026-12-03","2026-12-03","2,460.00","NL12","NL99","ACME","SALAIRE\""""),
    "AIB (Irlande)": dict(solde=1250.33, t="""Posted Account, Posted Transactions Date, Description, Debit Amount, Credit Amount,Balance,Posted Currency,Transaction Type,Local Currency Amount,Local Currency
12-34,22/12/2026,VDP-CARREFOUR,42.10,,1250.33,EUR,Debit,42.10,EUR
12-34,03/12/2026,SALAIRE ACME,,2460.00,1292.43,EUR,Credit,2460.00,EUR"""),
    "Bank of Ireland": dict(solde=1250.33, t="""Date,Details,Debit,Credit,Balance
22/12/2026,POS CARREFOUR,42.10,,1250.33
03/12/2026,SALAIRE ACME,,2460.00,1292.43"""),
    "NatWest / Ulster": dict(solde=1250.33, t="""Date,Type,Description,Value,Balance,Account Name,Account Number
22/12/2026,D/D,"'CARREFOUR 1234",-42.10,1250.33,"'TITULAIRE","'123456-12345678"
03/12/2026,BAC,"'SALAIRE ACME",2460.00,1292.43,"'TITULAIRE","'123456-12345678\""""),
    "Chase (carte)": dict(pays="US", t="""Transaction Date,Post Date,Description,Category,Type,Amount,Memo
12/22/2026,12/23/2026,CARREFOUR 12,Groceries,Sale,-42.10,
12/03/2026,12/03/2026,SALAIRE Payment Thank You,,Payment,2460.00,"""),
    "BofA (carte)": dict(pays="US", t="""Posted Date,Reference Number,Payee,Address,Amount
12/22/2026,2490,"CARREFOUR","PARIS",-42.10
12/03/2026,2491,"SALAIRE BA ELECTRONIC PAYMENT","",2460.00"""),
    "Schwab": dict(pays="US", solde=1250.33, t=""""Transactions  for Checking account XXX-123 as of 12/22/2026 10:11:12 AM ET"
"Posted Transactions"
"Date","Type","Check #","Description","Withdrawal (-)","Deposit (+)","RunningBalance"
"12/22/2026","VISA","","CARREFOUR","$42.10","","$1,250.33"
"12/03/2026","ACH","","ACME SALAIRE","","$2,460.00","$1,292.43\""""),
    "HSBC (sans en-tete)": dict(t="""22/12/2026,"CARREFOUR ",-42.10
03/12/2026,"SALAIRE ACME ","2,460.00\""""),
    "Barclaycard (sans en-tete, 22 Dec 26)": dict(t="""22 Dec 26, CARREFOUR ,Visa,TITULAIRE,Groceries,,-42.10
03 Dec 26, SALAIRE ,Visa,TITULAIRE,Other,,2460.00"""),
    "Nationwide": dict(solde=1250.33, t=""""Account Name:","FlexAccount ****12345"
"Account Balance:","£1250.33"
"Available Balance: ","£1350.33"

"Date","Transaction type","Description","Paid out","Paid in","Balance"
"22 Dec 2026","Visa purchase","CARREFOUR","£42.10","","£1250.33"
"03 Dec 2026","Bank credit SALAIRE","SALAIRE ACME","","£2460.00","£1292.43\""""),
    "BBVA (Espagne)": dict(t="""F.Valor;Fecha;Concepto;Movimiento;Importe;Divisa;Disponible;Divisa;Observaciones
22/12/2026;22/12/2026;Carrefour;Pago con tarjeta;-42,10;EUR;1.250,33;EUR;x
03/12/2026;03/12/2026;Salaire;Transferencia recibida;2.460,00;EUR;1.292,43;EUR;"""),
    "Intesa (Italie)": dict(t="""Data contabile;Data valuta;Descrizione;Accrediti;Addebiti;Descrizione estesa;Mezzo
22/12/2026;22/12/2026;Pagamento Pos CARREFOUR;;-42,10;x;Carta
03/12/2026;03/12/2026;Stipendio SALAIRE;2.460,00;;x;Bonifico"""),
    "Millennium BCP (Portugal)": dict(solde=1250.33, t="""Data lançamento;Data valor;Descrição;Montante;Tipo;Saldo
22-12-2026;22-12-2026;COMPRA CARREFOUR;-42,10;Débito;1.250,33
03-12-2026;03-12-2026;TRF SALAIRE;2.460,00;Crédito;1.292,43"""),
    "ABN AMRO (sans en-tete, tab)": dict(solde=1250.33, t="""123456789\tEUR\t20261222\t1292,43\t1250,33\t20261222\t-42,10\tBEA, Betaalpas CARREFOUR,PAS123
123456789\tEUR\t20261203\t-1167,57\t1292,43\t20261203\t2460,00\tSEPA Overboeking SALAIRE ACME"""),
    "Shine / Qonto": dict(t=""""Date de la valeur (UTC)","Date de l'opération (UTC)","Contrepartie","Montant total (TTC)","Devise","Méthode de paiement","Statut"
"22-12-2026 18:02:11","22-12-2026 18:02:11","CARREFOUR","-42,10","EUR","Carte","Exécuté"
"03-12-2026 08:00:00","03-12-2026 08:00:00","SALAIRE ACME","2460,00","EUR","Virement","Exécuté\""""),
}
