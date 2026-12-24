"""Lecture des fichiers que donnent les banques et les courtiers : CSV ou texte, Excel (.xlsx et .xls), OFX, QIF, et les tableaux HTML nommés « .xls ».

- `table` rend les lignes et les colonnes du fichier ; `read_statement` y reconnaît les opérations.
- Les colonnes sont reconnues d'après leur en-tête, dans les sept langues de Finanza ; sans en-tête, d'après leur contenu.
- L'ordre jour-mois, le séparateur décimal et le sens des montants se décident sur toutes les lignes, jamais sur une seule : « 2.460 »
  vaut 2 460 dans un relevé allemand, « 12/03/2026 » le 3 décembre dans un relevé américain. Le solde après chaque opération,
  quand le fichier le donne, sert de preuve.
- Rien n'est deviné en silence : ce qui n'est pas reconnu est compté, et l'utilisateur peut désigner lui-même les colonnes."""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import html
import io
import re
import unicodedata
import zipfile
from collections import Counter
from html.parser import HTMLParser
from typing import Iterable, Optional
from xml.etree import ElementTree

from . import xls

MAX_FILE = 5 * 1024 * 1024
MAX_OPEN = 60 * 1024 * 1024                      # contenu d'un .xlsx, une fois décompressé
AMOUNT_MAX = 1e11
CODES = frozenset(("EUR USD GBP CHF CAD JPY AUD NZD SEK NOK DKK PLN CZK HUF RON BGN TRY BRL MXN SGD HKD CNY INR ZAR ILS AED MAD TND DZD "
                   "XOF XAF").split())
MDY = {"US", "CA"}                               # pays qui écrivent le mois avant le jour


class Refused(ValueError):
    """Un refus dont la phrase est déjà la bonne pour l'utilisateur."""


class Unread(ValueError):
    """Le tableau se lit, mais pas ses colonnes : l'utilisateur peut les désigner."""
    def __init__(self, text: str, rows: list[list]):
        super().__init__(text)
        self.head, self.sig = sample(rows), signature(rows)


def norm(s) -> str:
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s).strip()


# --- dates -------------------------------------------------------------------------------------------------
D_ISO = re.compile(r"(?<!\d)((?:19|20)\d{2})[-/.](\d{1,2})[-/.](\d{1,2})(?!\d)")
D_NUM = re.compile(r"(?<!\d)(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4}|\d{2})(?!\d)")
D_TXT = re.compile(r"(?<!\d)(\d{1,2})(?:er)?[ .\-/]+([^\W\d_]{3,10})\.?[ .,\-/]+(?:de )?(\d{4}|\d{2})(?!\d)")
D_USA = re.compile(r"([^\W\d_]{3,10})\.? (\d{1,2})(?:st|nd|rd|th)?,? (\d{4})(?!\d)")
D_RAW = re.compile(r"((?:19|20)\d{2})([01]\d)([0-3]\d)(?:\d{6})?(?:\.\d+)?(?:\[.*\]?)?")       # 20261222, et les dates OFX
D_TIME = re.compile(r"[ T,]*(?:\d{1,2}[:.h]\d{2}.*)?")
MONTHS = {p: n for n, words in enumerate(("jan gen ene", "feb fev", "mar mrt maa", "apr avr abr", "may mai mei mag maj", "jun juin giu",
                                          "jul juil lug", "aug aou ago", "sep set", "oct okt ott out", "nov", "dec dez dic des"), 1)
          for p in words.split()}


def _date(m: re.Match, rx: re.Pattern, order: str) -> Optional[dt.date]:
    a, b, c = m.groups()
    try:
        if rx is D_ISO or rx is D_RAW:
            return dt.date(int(a), int(b), int(c))
        if rx is D_NUM:
            d, mo = (b, int(a)) if order == "mdy" else (a, int(b))
        else:
            d, w = (a, norm(b)) if rx is D_TXT else (b, norm(a))
            mo = MONTHS.get(w[:4]) or MONTHS.get(w[:3]) or 0
        return dt.date(int(c) + (2000 if len(c) == 2 else 0), mo, int(d))
    except ValueError:
        return None


def parse_date(s, order: str = "dmy", strict: bool = False) -> Optional[str]:
    """La date écrite dans `s`, en AAAA-MM-JJ. `strict` : la case ne contient que la date (et l'heure), pas un texte qui en cite une."""
    s = str(s or "").strip()
    m = D_RAW.fullmatch(s)
    if m:
        d = _date(m, D_RAW, order)
        return d.isoformat() if d else None
    for rx in (D_ISO, D_NUM, D_TXT, D_USA):
        m = rx.search(s)
        if m and (not strict or m.start() == 0 and D_TIME.fullmatch(s[m.end():])):
            d = _date(m, rx, order)
            if d or rx is not D_USA:
                return d.isoformat() if d else None
    return None


def _order(cells: list[str], hint: str) -> str:
    """Jour ou mois en premier ? Un nombre au-dessus de 12 le dit ; sinon l'ordre des lignes et les dates à venir ; sinon le pays."""
    ab = [(int(m[1]), int(m[2])) for c in cells if not D_ISO.search(c) and (m := D_NUM.search(c))]
    first, second = sum(a > 12 for a, _ in ab), sum(b > 12 for _, b in ab)
    if first or second:
        return "dmy" if first >= second else "mdy"
    late = (dt.date.today() + dt.timedelta(days=7)).isoformat()

    def mess(o: str) -> tuple:
        ds = [d for d in (parse_date(c, o) for c in cells) if d]
        return sum(d > late for d in ds), min(sum(a > b for a, b in zip(ds, ds[1:])), sum(a < b for a, b in zip(ds, ds[1:])))
    a, b = mess("dmy"), mess("mdy")
    return hint if a == b else "dmy" if a < b else "mdy"


# --- montants ----------------------------------------------------------------------------------------------
def parse_amount(s, dec: str = "") -> Optional[float]:
    """Le montant écrit dans `s`. `dec` : séparateur décimal du fichier, quand il est connu."""
    if s is None:
        return None
    if isinstance(s, (int, float)):
        return float(s) if abs(s) <= AMOUNT_MAX else None       # montant absurde, infini ou NaN : refusé
    t = re.sub(r"[\s'’€£$¥]", "", str(s)).replace("\u2212", "-").replace("\u2013", "-")
    if t[:3].upper() in CODES:
        t = t[3:]
    if t[-3:].upper() in CODES:
        t = t[:-3]
    neg = False
    if t[-2:].upper() in ("CR", "DR"):
        neg, t = t[-2:].upper() == "DR", t[:-2]
    if t.startswith("(") and t.endswith(")"):
        neg, t = True, t[1:-1]
    if not t or not re.fullmatch(r"[+\-]?[\d.,]+[+\-]?", t):
        return None
    neg = neg or t.startswith("-") or t.endswith("-")
    t = t.strip("+-")
    if dec:
        t = t.replace("," if dec == "." else ".", "").replace(dec, ".")
    elif "," in t and "." in t:                   # 1.234,56 ou 1,234.56 : le dernier séparateur est la virgule décimale
        t = t.replace(".", "").replace(",", ".") if t.rfind(",") > t.rfind(".") else t.replace(",", "")
    elif "," in t:
        t = t.replace(",", ".")
    elif t.count(".") > 1:
        t = t.replace(".", "")
    try:
        v = float(t)
    except ValueError:
        return None
    if v > AMOUNT_MAX:
        return None
    return -v if neg else v


def _decimal(cells: Iterable) -> str:
    """Le séparateur décimal du fichier. « 2.460 » ou « 2,460 » seuls ne disent rien : les autres montants tranchent, sinon ce sont des milliers."""
    votes, thousands = Counter(), Counter()
    for c in cells:
        t = re.sub(r"[^\d.,]", "", c) if isinstance(c, str) else ""
        if "," in t and "." in t:
            votes[t[max(t.rfind(","), t.rfind("."))]] += 3
            continue
        for sep, other in ((",", "."), (".", ",")):
            head, _, tail = t.partition(sep)
            if t.count(sep) > 1:
                votes[other] += 2
            elif sep in t and (len(tail) != 3 or head in ("", "0") or len(head) > 3):
                votes[sep] += 2
            elif sep in t:
                thousands[other] += 1
    best = votes or thousands
    return best.most_common(1)[0][0] if best else ""


def _amountish(v) -> bool:
    """Un montant, et non un numéro de compte, une référence ou une date collée."""
    if isinstance(v, float):
        return True
    n = len(re.sub(r"\D", "", v))
    return bool(n) and parse_amount(v) is not None and (n <= 6 or bool(re.search(r"[.,]\d{1,2}\D*$", v)))


# --- du fichier au tableau -----------------------------------------------------------------------------------
def decode(raw: bytes) -> str:
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", "replace")
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def _csv(text: str) -> list[list]:
    lines = [l for l in text.splitlines() if l.strip()]
    if not lines:
        raise Refused("Le fichier est vide.")
    m = re.fullmatch(r'"?sep=(.)"?', lines[0].strip(), re.I)      # première ligne ajoutée par Excel

    def read(sep: str, part: list[str], **k) -> list[list[str]]:
        return list(csv.reader(io.StringIO("\n".join(part)), delimiter=sep, **k))

    def regular(sep: str) -> int:                                 # un bon séparateur donne beaucoup de colonnes, et autant à chaque ligne
        return sum((w - 1) * n * n for w, n in Counter(len(r) for r in read(sep, lines[:60])).items())
    try:
        sep = m[1] if m else max((";", "\t", "|", ","), key=regular)
        body = lines[1:] if m else lines
        rows = read(sep, body)
        if len(rows) < len(body) / 2 and text.count('"') % 2:     # guillemet jamais refermé : il avalerait la suite du fichier
            rows = read(sep, body, quoting=csv.QUOTE_NONE)
    except csv.Error:
        raise ValueError("Fichier illisible.")
    clean = lambda c: re.sub(r'^="(.*)"$', r"\1", c.strip())  # noqa: E731  ="0123" : texte forcé par Excel
    return [[clean(c) for c in r] for r in rows]


class _Html(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[list] = []
        self.cell: Optional[list] = None

    def _close(self) -> None:
        if self.cell is not None and self.rows:
            self.rows[-1].append(re.sub(r"\s+", " ", "".join(self.cell)).strip())
        self.cell = None

    def handle_starttag(self, tag, attrs) -> None:
        if tag == "tr":
            self._close()
            self.rows.append([])
        elif tag in ("td", "th"):
            self._close()
            self.cell = []

    def handle_endtag(self, tag) -> None:
        if tag in ("td", "th", "tr", "table"):
            self._close()

    def handle_data(self, data) -> None:
        if self.cell is not None:
            self.cell.append(data)


_tag = lambda e: e.tag.rsplit("}", 1)[-1]  # noqa: E731  les espaces de noms varient d'un logiciel à l'autre


def _attr(e, name: str) -> str:
    return next((v for k, v in e.attrib.items() if k.rsplit("}", 1)[-1] == name), "")


def _xml2003(text: str) -> list[list]:
    rows = []
    for row in (e for e in ElementTree.fromstring(text).iter() if _tag(e) == "Row"):
        cells: list = []
        for c in (e for e in row if _tag(e) == "Cell"):
            at = _attr(c, "Index")
            cells += [""] * (int(at) - 1 - len(cells) if at.isdecimal() and int(at) < 500 else 0)
            d = next((e for e in c if _tag(e) == "Data"), None)
            v = "".join(d.itertext()).strip() if d is not None else ""
            cells.append(_number(v) if d is not None and _attr(d, "Type") == "Number" else v[:10] if d is not None and _attr(d, "Type") == "DateTime" else v)
        rows.append(cells)
    return rows


def _number(v: str):
    try:
        return float(v)
    except ValueError:
        return v


def _xlsx(raw: bytes) -> list[list]:
    """La feuille du classeur qui a le plus de lignes. Les nombres restent des nombres, les dates deviennent AAAA-MM-JJ."""
    z = zipfile.ZipFile(io.BytesIO(raw))
    if sum(i.file_size for i in z.infolist()) > MAX_OPEN:
        raise Refused("Fichier trop gros (5 Mo au plus).")
    names = set(z.namelist())
    get = lambda n: ElementTree.fromstring(z.read(n)) if n in names else []  # noqa: E731
    shared = ["".join(t.text or "" for r in si if _tag(r) != "rPh" for t in r.iter() if _tag(t) == "t") for si in get("xl/sharedStrings.xml")]
    custom, dates = {}, []
    for part in get("xl/styles.xml"):
        if _tag(part) == "numFmts":
            custom = {f.get("numFmtId"): f.get("formatCode") or "" for f in part}
        elif _tag(part) == "cellXfs":
            for x in part:
                i = x.get("numFmtId") or ""
                dates.append(i.isdecimal() and xls.is_date(int(i), custom.get(i, "")))
    old = any(_tag(e) == "workbookPr" and e.get("date1904") in ("1", "true") for e in get("xl/workbook.xml"))
    base = dt.date(1904, 1, 1) if old else dt.date(1899, 12, 30)
    best: list[list] = []
    for name in sorted(n for n in names if re.fullmatch(r"xl/worksheets/[^/]+\.xml", n)):
        rows = []
        for row in (e for e in get(name).iter() if _tag(e) == "row"):
            cells: list = []
            for c in (e for e in row if _tag(e) == "c"):
                col = 0
                for ch in re.match(r"[A-Z]{0,3}", c.get("r") or "")[0]:
                    col = col * 26 + ord(ch) - 64
                cells += [""] * (min(col, 500) - 1 - len(cells))
                kind, v = c.get("t") or "n", next((e.text or "" for e in c if _tag(e) == "v"), "")
                if kind == "s":
                    v = shared[int(v)] if v.isdecimal() and int(v) < len(shared) else ""
                elif kind == "inlineStr":
                    v = "".join(t.text or "" for t in c.iter() if _tag(t) == "t")
                elif kind == "n" and v:
                    s = c.get("s") or "0"
                    v = _number(v)
                    if isinstance(v, float) and s.isdecimal() and int(s) < len(dates) and dates[int(s)] and 0 < v < 80000:
                        v = (base + dt.timedelta(days=int(v))).isoformat()
                cells.append(v.strip() if isinstance(v, str) else v)
            rows.append(cells)
        if len(rows) > len(best):
            best = rows
    return best


def table(raw: bytes) -> list[list]:
    """Les lignes du fichier, sans les lignes vides : texte, ou nombre quand le fichier en contient de vrais (Excel)."""
    if len(raw) > MAX_FILE:
        raise ValueError("Fichier trop gros (5 Mo au plus).")
    if raw[:5] == b"%PDF-":
        raise ValueError("Un PDF ne s'importe pas ici : dans l'espace client, choisis CSV, Excel, OFX ou QIF.")
    bad = "Fichier illisible."
    try:
        if raw[:8] == xls.SIGN:
            bad = "Classeur Excel illisible ou protégé : ouvre-le dans Excel ou LibreOffice, enregistre-le en .xlsx ou en CSV, puis importe-le."
            rows = xls.rows(raw)
        elif raw[:4] == b"PK\x03\x04":
            rows = _xlsx(raw)
        else:
            text = decode(raw)
            start = text[:3000].lower()
            if "office:spreadsheet" in start:
                rows = _xml2003(text)
            elif "<table" in start or "<html" in start:
                p = _Html()
                p.feed(text)
                rows = p.rows
            else:
                rows = _csv(text)
    except Refused:
        raise
    except Exception:                              # noqa: BLE001  un fichier abîmé lève n'importe quoi, selon l'endroit du dégât
        raise ValueError(bad)
    rows = [r for r in rows if any(c != "" for c in r)]
    if not rows:
        raise ValueError("Le fichier est vide.")
    return rows


# --- colonnes ----------------------------------------------------------------------------------------------
DATE = ("date operation", "date d operation", "date de l operation", "date op", "dateop", "date", "started date", "completed date",
        "date de comptabilisation", "booking date", "date comptable")
DATE_MORE = ("transaction date", "trans date", "date de transaction", "posting date", "post date", "posted date", "date posted", "execution date",
             "buchungstag", "buchungsdatum", "buchung", "datum", "abschlussdatum", "transaktionsdatum", "fecha operacion", "fecha de operacion",
             "f operacion", "fecha", "fecha contable", "data operazione", "data contabile", "data registrazione", "data", "data mov", "data movimento",
             "data do movimento", "data lancamento", "data lanc", "data operacao", "data da operacao", "transactiedatum", "boekdatum", "boekingsdatum",
             "uitvoeringsdatum", "transactiondate", "datetime", "created on", "dato", "bokforingsdag", "bokforingsdatum", "data operacji", "data transakcji")
LABEL = ("libelle simplifie", "libelle operation", "libelle", "label", "description", "payee", "intitule")
PAYEE = ("empfanger zahlungspflichtiger", "partner name", "counter party", "counterparty", "counterparty name", "merchant", "merchant name", "marchand", "nom de la contrepartie",
         "nom contrepartie contient", "nom du tiers", "tiers", "beguenstigter zahlungspflichtiger", "begunstigter auftraggeber",
         "auftraggeber empfanger", "auftraggeber beguenstigter", "name zahlungsbeteiligter", "zahlungsempfanger in", "zahlungsempfanger", "empfanger",
         "naam omschrijving", "naam tegenpartij", "naam van de tegenpartij", "tegenrekeninghouder", "beneficiario")
NAME = ("nom", "name", "naam", "nome")           # le tiers, sauf si une autre colonne le désigne mieux : c'est alors le titulaire
TEXT = ("beschreibung1", "beschreibung", "buchungstext", "avisierungstext", "verwendungszweck", "vorgang verwendungszweck", "concepto", "descripcion",
        "movimiento", "detalle", "descrizione", "descrizione operazioni", "descrizione operazione", "descrizione completa", "causale", "operazione",
        "dettagli", "descricao", "descritivo", "movimento", "omschrijving", "omschrijving 1", "mededelingen", "mededeling", "transaction description",
        "transaction details", "memo", "narrative", "particulars", "description 1", "transaction", "tekst", "text", "opis operacji",
        "nature de l operation", "beneficiaire", "communication", "communications", "detail", "details", "description 2", "reference",
        "payment reference", "reference de paiement", "type de transaction", "type d operation", "type operation", "transaction type", "umsatzart", "type")
PURPOSE = ("verwendungszweck", "vorgang verwendungszweck", "concepto", "causale", "motif", "objet", "payment reference", "reference de paiement", "omschrijving 1", "omschrijving", "mededelingen", "mededeling",
           "communication", "communications", "reference", "notes")
PAYER = ("zahlungspflichtige r", "payer name", "ordonnateur", "ordenante", "ordinante")
AMOUNT = ("montant", "amount", "valeur")
AMOUNT_MORE = ("net", "montant net", "transaction amount", "betrag", "umsatz", "importe", "importo", "montante", "valor", "bedrag", "value", "belopp",
               "belob", "belb", "belop", "belp", "kwota", "kwota operacji", "suma", "cad", "usd")
DEBIT = ("debit", "debits", "debit amount", "montant debit", "money out", "paid out", "withdrawal", "withdrawals", "outflow", "soll", "belastung",
         "lastschrift", "cargo", "cargos", "debe", "uscite", "addebiti", "addebito", "dare", "debito", "debitos", "debet", "depense", "depenses",
         "sortie", "sorties", "retrait", "retraits", "af")
CREDIT = ("credit", "credits", "credit amount", "montant credit", "money in", "paid in", "deposit", "deposits", "inflow", "haben", "gutschrift",
          "abono", "abonos", "haber", "entrate", "accrediti", "accredito", "avere", "credito", "creditos", "recette", "recettes", "entree", "entrees",
          "depot", "depots", "versement", "versements", "bij")
BALANCE = ("accountbalance", "solde", "balance", "running balance", "running bal", "runningbalance", "endsaldo", "saldo", "kontostand", "saldo contabile", "saldo contabilistico")
STATE = ("state", "status", "etat", "statut", "stato", "estado", "staat")
WITH_FEES = {"started date", "date de debut"}      # Revolut : les frais sont à part, le solde les compte
FEE = ("fee", "frais", "gebuhr", "commissione", "comision", "comissao", "kosten")
OWN = ("accountnum", "auftragskonto", "iban auftragskonto", "iban bban")       # compte du titulaire : plusieurs numéros, plusieurs comptes
OTHER_CUR = ("origin", "ursprung", "foreign", "etrang", "local", "oorspr", "auslagen", "detail", "extranjer", "strangeir", "estera")
NOT_DONE = ("revert", "declin", "fail", "cancel", "pend", "annul", "refus", "echou", "en attente", "rejet", "vorgemerkt", "abgelehnt", "storn",
            "rechaz", "anulad", "rifiut", "in sospeso", "recus", "geweiger", "in behandeling")
OUT = {"af", "d", "dr", "db", "debit", "debet", "debito", "s", "soll", "-", "ausgang", "out", "cargo", "addebito", "dare", "sortie", "depense", "dbit"}
IN = {"bij", "c", "cr", "credit", "kredit", "credito", "h", "haben", "+", "eingang", "in", "abono", "accredito", "avere", "entree", "recette", "crdt"}
CARD = re.compile(r"card|kart|carte|carta|tarjeta|cartao|betaalautomaat|bancontact|visa|maestro|presentment|pasvolgnr")
END = re.compile(r"\b(fin|final|finale|ending|closing|schluss\w*|endsaldo|actuel|nouveau|dernier|current|neuer|eind\w*|laatste|actual|attuale|atual)\b")
START = re.compile(r"\b(debut|initial|beginning|opening|starting|anfang\w*|inicial|iniziale|precedent|ancien|begin\w*|previous|alter|letzter|anterior|vorig\w*)\b")
BALANCE_ROW = re.compile(r"(anfangs|end|schluss|begin|eind)saldo\b|(alter|neuer|letzter) (konto|saldo)|kontostand\b|saldo (inicial|final|iniziale|finale|anterior|contabil)"
                         r"|solde (initial|final|au|en|du (compte|mois|releve|\d)|de (debut|fin|depart|cloture|periode)|precedent|crediteur|debiteur|comptable)|(opening|closing|beginning|ending|starting) balance"
                         r"|balance (brought|carried) forward")
IN_MONEY = re.compile(r"\b(?:(?:en|in) )?(?:euros?|" + "|".join(CODES).lower() + r")\b")
IBAN = re.compile(r"[A-Z]{2}\d{2}[A-Z0-9 ]{8,}")


def _head(h) -> str:
    """Un en-tête sans accents, ponctuation ni devise : « Montant(EUROS) » et « Betrag (€) » deviennent « montant » et « betrag »."""
    s = re.sub(r"[^a-z0-9]+", " ", norm(h)).strip()
    if s.upper() in CODES:                       # « CAD$ » : la devise est tout l'en-tête
        return s
    return re.sub(r"\s+", " ", IN_MONEY.sub(" ", s)).strip()


def _cur(h) -> str:
    """La devise écrite dans un en-tête ou à côté d'un montant."""
    s = str(h)
    m = re.search(r"(?<![A-Za-z])(" + "|".join(CODES) + r")(?![A-Za-z])", s)
    return m[1] if m else "EUR" if "€" in s or re.search(r"\beuros?\b", s, re.I) else "GBP" if "£" in s else ""


def _named(heads: list[str], names: tuple, begins: bool = False, bad: tuple = ()) -> list[int]:
    """Les colonnes qui portent un de ces noms, le meilleur d'abord."""
    good = [i for i, h in enumerate(heads) if h and not any(b in h for b in bad)]
    out = [i for n in names for i in good if heads[i] == n]
    if begins:
        out += [i for n in names for i in good if heads[i].startswith(n) and i not in out]
    return list(dict.fromkeys(out))


def _roles(row: list) -> dict:
    heads = [_head(c) if isinstance(c, str) and len(c) < 60 else "" for c in row]
    date = _named(heads, DATE) or _named(heads, DATE, True, ("valeur", "value", "val ", "echeance")) or _named(heads, DATE_MORE)
    payee = _named(heads, PAYEE) or _named(heads, NAME)
    label = _named(heads, LABEL) + _named(heads, LABEL, True, ("valeur",)) + payee + _named(heads, TEXT) + _named(heads, ("detail",), True)
    amount = _named(heads, AMOUNT, True, OTHER_CUR + ("debit", "credit", "date")) + _named(heads, AMOUNT_MORE, False, OTHER_CUR)
    deb, cre = _named(heads, DEBIT) or _named(heads, ("debit",), True, OTHER_CUR), _named(heads, CREDIT) or _named(heads, ("credit",), True, OTHER_CUR)
    if deb and deb == cre:                       # « Debit Credit » : un sens, pas deux colonnes de montants
        deb = cre = []
    bal = _named(heads, BALANCE, True, ("disponi", "available")) or _named(heads, BALANCE, True)
    one = lambda l: l[0] if l else None  # noqa: E731
    used = {date[0]} if date else set()
    label = [i for i in dict.fromkeys(label) if i not in used and i not in amount and i not in bal]
    return {"date": one(date), "label": label, "payee": set(payee), "purpose": _named(heads, PURPOSE), "payer": one(_named(heads, PAYER)),
            "one": one(_named(heads, ("description 1",))), "two": one(_named(heads, ("description 2",))),
            "amount": list(dict.fromkeys(i for i in amount if i not in bal)), "debit": one(deb), "credit": one(cre), "balance": one(bal),
            "state": one(_named(heads, STATE)), "fee": one(_named(heads, FEE)) if WITH_FEES & set(heads) else None,
            "own": one(_named(heads, OWN)), "money": bool(amount or deb or cre)}


def _at(r: list, j: Optional[int]):
    return r[j] if j is not None and j < len(r) else ""


def _txt(v) -> str:
    return re.sub(r"\s+", " ", (format(v, ".15g") if isinstance(v, float) else v)).strip()


def _sense(vals: list, bals: list) -> int:
    """Le solde confirme-t-il les montants ? 1 : la plus récente d'abord, -1 : la plus ancienne d'abord, 0 : non, ou rien à comparer."""
    near = lambda a, b: abs(abs(a) - abs(b)) < 0.006  # noqa: E731
    pairs = [(vals[i], vals[i + 1], bals[i] - bals[i + 1]) for i in range(len(vals) - 1) if None not in (bals[i], bals[i + 1], vals[i], vals[i + 1])]
    down, up = sum(near(d, a) for a, _, d in pairs), sum(near(d, b) for _, b, d in pairs)
    if not pairs or max(down, up) < 0.8 * len(pairs):
        return 0
    return 1 if down >= up else -1


def _guess(rows: list[list]) -> Optional[dict]:
    """Les colonnes d'un fichier sans en-tête, d'après leur contenu."""
    width = max(len(r) for r in rows)
    days = [sum(1 for r in rows if parse_date(_at(r, j), strict=True) or parse_date(_at(r, j), "mdy", True)) for j in range(width)]
    if width < 3 or not max(days):
        return None
    date = days.index(max(days))
    body = [r for r in rows if parse_date(_at(r, date), strict=True) or parse_date(_at(r, date), "mdy", True)]
    n = len(body)
    cols = {j: [_at(r, j) for r in body] for j in range(width) if j != date}
    filled = {j: [v for v in c if v != ""] for j, c in cols.items()}
    nums = [j for j, f in filled.items() if f and all(map(_amountish, f)) and not (len(f) > 1 and len(set(f)) == 1 and not re.search(r"[.,]\d\d$", str(f[0])))]
    if not nums:
        return None
    dec = _decimal(v for j in nums for v in filled[j])
    val = {j: [parse_amount(v, dec) if v != "" else None for v in cols[j]] for j in nums}
    full = [j for j in nums if len(filled[j]) >= 0.95 * n]
    either = [(d, c) for d in nums for c in nums if d < c and all((a is None) != (b is None) or not (a and b) for a, b in zip(val[d], val[c]))
              and len(filled[d]) + len(filled[c]) >= n and d not in full and c not in full]
    out = {"date": date, "amount": [], "debit": None, "credit": None, "balance": None}
    for b in full:                               # un solde prouve quel nombre est le montant
        for d, c in either:
            if b not in (d, c) and _sense([(y or 0) - abs(x or 0) for x, y in zip(val[d], val[c])], val[b]):
                return _texts({**out, "debit": d, "credit": c, "balance": b}, cols, n)
        for a in full:
            if a != b and _sense(val[a], val[b]) and any(v is not None and v < 0 for v in val[a]) >= any(v is not None and v < 0 for v in val[b]):
                after = next((c for c in full if c not in (a, b) and all(None not in t and abs(t[0] + t[1] - t[2]) < 0.006 for t in zip(val[b], val[a], val[c]))), b)
                return _texts({**out, "amount": [a], "balance": after}, cols, n)       # « avant » et « après » : c'est le second qui compte
    if either and not any(v < 0 for j in full for v in val[j] if v is not None):
        return _texts({**out, "debit": either[0][0], "credit": either[0][1]}, cols, n)
    rank = lambda j: (not any(v is not None and v < 0 for v in val[j]), -len(filled[j]), not any(re.search(r"[.,]\d\d?\D*$", str(v)) for v in filled[j]), j)  # noqa: E731
    return _texts({**out, "amount": [min(nums, key=rank)]}, cols, n)


def _texts(roles: dict, cols: dict, n: int) -> Optional[dict]:
    """Ajoute la colonne du libellé : celle où l'on lit le plus de mots, et des mots différents."""
    score = {}
    for j, c in cols.items():
        texts = [v for v in c if isinstance(v, str) and re.search(r"[^\W\d_]{2}", v) and not IBAN.fullmatch(v) and v.upper() not in CODES and not parse_date(v, strict=True)]
        if texts and j not in (roles["debit"], roles["credit"], roles["balance"], *roles["amount"]):
            score[j] = sum(len(re.sub(r"[\W\d_]", "", v)) for v in texts) / n * (1 + len(set(texts)) / n)
    if not score:
        return None
    best = sorted(score, key=score.get, reverse=True)
    return {**roles, "label": best, "payee": set(), "purpose": [], "payer": None, "one": None, "two": None, "state": None, "fee": None, "own": None, "money": True}


def header(rows: list[list]) -> tuple[Optional[int], Optional[dict]]:
    """La ligne d'en-tête et le rôle des colonnes ; elle peut venir après des lignes d'informations."""
    spare = None
    for i, r in enumerate(rows[:60]):
        ro = _roles(r)
        if ro["date"] is None or not ro["money"] or parse_date(_at(r, ro["date"])):
            continue
        if ro["label"]:
            return i, ro
        spare = spare or (i, ro)
    return spare or (None, None)


def _title(rows: list[list]) -> Optional[int]:
    """La ligne d'en-tête, même quand ses noms de colonnes sont inconnus."""
    i = header(rows)[0]
    if i is not None:
        return i
    dated = 0
    for k, r in enumerate(rows[:60]):
        if any(parse_date(_txt(c), strict=True) or parse_date(_txt(c), "mdy", True) for c in r):
            dated += 1
            if dated > 3:                        # les opérations ont commencé : une ligne de texte plus bas n'est pas un en-tête
                return None
        elif sum(1 for c in r if isinstance(c, str) and re.search(r"[^\W\d_]{3}", c)) >= 3 and not any(isinstance(c, float) or c and _amountish(c) for c in r):
            return k
    return None


def signature(rows: list[list]) -> str:
    """Ce qui distingue un format de banque d'un autre : son en-tête, sinon sa largeur et la place des dates."""
    i = _title(rows)
    if i is None:
        wide = Counter(len(r) for r in rows).most_common(1)[0][0]
        i = f"{wide}:" + ",".join(str(j) for j in range(wide) if sum(1 for r in rows if parse_date(_txt(_at(r, j)), strict=True)) * 2 > len(rows))
    else:
        i = "|".join(_head(c) if isinstance(c, str) else "" for c in rows[i])
    return hashlib.sha1(i.encode()).hexdigest()[:10]


def sample(rows: list[list]) -> list[list[str]]:
    """L'en-tête et les premières lignes, telles que l'écran les montre pour désigner les colonnes."""
    i = _title(rows)
    if i is None:
        i = next((k for k, r in enumerate(rows) if any(parse_date(_txt(c), strict=True) for c in r)), 0)
    return [[_txt(c)[:40] for c in r[:40]] for r in rows[i:i + 7]]


# --- opérations ----------------------------------------------------------------------------------------------
def read_statement(raw: bytes, cols: Optional[dict] = None, country: str = "", known: Optional[dict] = None) -> dict:
    """Les opérations d'un relevé. `cols` : colonnes désignées par l'utilisateur (date, label, amount ou debit et credit, balance ;
    flip : montants à inverser) ; `known` : celles qu'il a déjà désignées, par format."""
    if len(raw) > MAX_FILE:
        raise ValueError("Fichier trop gros (5 Mo au plus).")
    hint = "mdy" if country in MDY else "dmy"
    text = decode(raw[:4000]).lstrip("\ufeff \r\n\t")
    if re.search(r"<OFX>|^OFXHEADER", text, re.I):
        return {**_ofx(decode(raw)), "sig": "ofx"}
    if re.match(r"!(type|account|option|clear)", text, re.I):
        return {**_qif(decode(raw), hint), "sig": "qif"}
    rows = table(raw)
    sig = signature(rows)
    st = read_table(rows, (known or {}).get(sig) if cols is None else cols, hint)
    return {**st, "sig": sig, "head": sample(rows), "format": "Excel" if raw[:4] in (b"PK\x03\x04", xls.SIGN[:4]) else ""}


def read_table(rows: list[list], cols: Optional[dict] = None, hint: str = "dmy") -> dict:
    top, ro = header(rows)
    named, cols = ro is not None, cols or {}
    if "date" in cols:
        ro = {**(ro or _roles([])), "label": [cols["label"]], "payee": set(), "purpose": [], "payer": None, "one": None, "two": None, "date": cols["date"],
              "fee": None, "amount": [cols["amount"]] if "amount" in cols else [], "debit": cols.get("debit"), "credit": cols.get("credit"),
              "balance": cols.get("balance")}
    elif ro is None:
        ro = _guess(rows)
        if ro is None:
            text = "Colonnes introuvables : il faut au moins une date, un libellé et un montant."
            raise Unread(text, rows) if max(len(r) for r in rows) > 2 and len(rows) > 1 else ValueError(text)
    elif not ro["label"]:
        body = [r for r in rows[top + 1:] if parse_date(_at(r, ro["date"]))]
        width = max((len(r) for r in body), default=0)
        ro = _texts(ro, {j: [_at(r, j) for r in body] for j in range(width) if j != ro["date"]}, max(1, len(body))) or ro
    if top is None:                              # noms de colonnes inconnus : ils servent quand même à l'affichage
        top, cash = _title(rows), [j for j in (*ro["amount"], ro["debit"], ro["credit"]) if j is not None]
        if top and any(parse_date(_txt(_at(r, ro["date"])), strict=True) and any(_amountish(_at(r, j)) for j in cash if _at(r, j) != "") for r in rows[:top]):
            top = None                           # des opérations au-dessus : ce n'était pas l'en-tête
    st = _operations(rows, 0 if top is None else top + 1, ro, rows[top] if top is not None else None, hint, bool(cols.get("flip")))
    if not st["rows"]:
        raise Unread("Aucune opération reconnue dans ce fichier.", rows)
    return {**st, "named": named, "own": "date" in cols, "flip": bool(cols.get("flip"))}


def _operations(rows: list[list], start: int, ro: dict, names: Optional[list], hint: str, flip: bool = False) -> dict:
    body = rows[start:]
    order = _order([_txt(_at(r, ro["date"])) for r in body], hint)
    money = [j for j in (*ro["amount"], ro["debit"], ro["credit"], ro["balance"]) if j is not None]
    dec = _decimal(_at(r, j) for r in body for j in money)
    num = lambda r, j: parse_amount(_at(r, j), dec) if _at(r, j) != "" else None  # noqa: E731
    notes = [r for r in body if any(isinstance(c, str) and BALANCE_ROW.match(norm(c)) for c in r)]      # « Endsaldo » : un solde, pas une opération
    dated = [(k, r, d) for k, r in enumerate(body) if r not in notes and (d := parse_date(_txt(_at(r, ro["date"])), order))]

    def split(r):
        deb, cre = num(r, ro["debit"]), num(r, ro["credit"])
        return None if deb is None and cre is None else (cre or 0) - abs(deb or 0)
    single = lambda r: next(((v, j) for j in ro["amount"] if (v := num(r, j)) is not None), (None, None))  # noqa: E731
    two = ro["debit"] is not None or ro["credit"] is not None
    both = two and sum(split(r) is not None for _, r, _ in dated) > sum(single(r)[0] is not None for _, r, _ in dated)
    ops, last = [], -1
    for k, r, d in dated:
        amt, j = (split(r), ro["debit"] if num(r, ro["debit"]) is not None else ro["credit"]) if both else single(r)
        if amt is None:
            continue
        last = k
        if norm(_at(r, ro["state"])).startswith(NOT_DONE):
            continue
        ops.append({"r": r, "d": d, "v": amt - (num(r, ro["fee"]) or 0), "was": amt, "j": j, "b": num(r, ro["balance"])})
    sense = _sense([o["v"] for o in ops], [o["b"] for o in ops])
    sure = both or bool(ops) and _signs(ops, ro) or bool(sense)
    if sense and not both and all(o["v"] >= 0 for o in ops):
        _down(ops, sense)
    if flip:
        for o in ops:
            o["v"], o["b"] = -o["v"], None
    doubt = not sure and not flip and len(ops) > 4 and sum(o["v"] > 0 for o in ops) > 0.8 * len(ops)       # tout en positif, et rien pour le confirmer
    code = next((j for j in _wide(ops) if j not in money and j != ro["date"] and not (names and any(b in _head(_at(names, j)) for b in OTHER_CUR))
                 and all(_txt(_at(o["r"], j)).upper() in CODES or _at(o["r"], j) == "" for o in ops) and any(_at(o["r"], j) != "" for o in ops)), None)
    out = []
    for o in ops:
        label = _label(o["r"], ro, o["v"])
        if not label:
            continue
        cur = _txt(_at(o["r"], code)).upper() if code is not None else ""
        cur = cur or (_cur(_at(names, o["j"])) if names else "") or _cur(_txt(_at(o["r"], o["j"])))
        out.append({"date": o["d"], "label": label, "amount": round(o["v"], 2), **({"cur": cur} if cur else {}),
                    **({"was": round(o["was"], 2)} if ro["fee"] is not None and round(o["was"], 2) != round(o["v"], 2) else {})})       # sans les frais
    title = lambda j: _txt(_at(names, j)) if names and _txt(_at(names, j)) else f"colonne {j + 1}"  # noqa: E731
    shown = {"date": ro["date"], "label": ro["label"][0] if ro["label"] else None, "amount": None if both else (ro["amount"] or [None])[0],
             "debit": ro["debit"] if both else None, "credit": ro["credit"] if both else None}
    own = {_txt(_at(o["r"], ro["own"])) for o in ops} - {""} if ro["own"] is not None else set()
    return {"rows": out, "skipped": len(body) - len(out), "doubt": doubt, "columns": {k: title(j) for k, j in shown.items() if j is not None}, "accounts": max(1, len(own)),
            "at": {**{k: j for k, j in shown.items() if j is not None}, **({"balance": ro["balance"]} if ro["balance"] is not None else {})},
            "balance": _balance(rows[:max(start - 1, 0)], [r for r in notes if r not in body[last + 1:]] + body[last + 1:], ops, sense) if out and len(own) < 2 and not flip else None}


def _wide(ops: list[dict]) -> range:
    return range(max((len(o["r"]) for o in ops), default=0))


def _signs(ops: list[dict], ro: dict) -> bool:
    """Le sens écrit dans une autre colonne : « Af » ou « Bij », « Debit » ou « Credit ». Renvoie vrai quand il y en a un."""
    for j in _wide(ops):
        words = [norm(_txt(_at(o["r"], j))) for o in ops]
        if j == ro["date"] or j in ro["amount"] or not all(w in OUT or w in IN for w in words) or set(words) == {"-"} or not OUT & set(words):
            continue                             # des tirets partout : une colonne vide ; « C » partout : un état, pas un sens
        against = [(o["v"] > 0) == (w in OUT) for o, w in zip(ops, words) if o["v"]]
        if all(o["v"] >= 0 for o in ops) or all(against):       # montants sans signe, ou carte de crédit : les achats y sont en positif
            for o, w in zip(ops, words):
                o["v"] = -abs(o["v"]) if w in OUT else abs(o["v"])
        return True
    return False


def _down(ops: list[dict], sense: int) -> None:
    """Montants sans signe, mais solde après chaque opération : quand il baisse, c'est une dépense."""
    for a, b in zip(ops, ops[1:]):
        new, old = (a, b) if sense == 1 else (b, a)
        if None not in (new["b"], old["b"]) and new["b"] < old["b"]:
            new["v"] = -abs(new["v"])


def _label(r: list, ro: dict, amount: float) -> str:
    """Le libellé : le nom du commerçant ou le texte de la banque. Pour un virement, le motif s'ajoute au nom."""
    order = ro["label"]
    if ro["payer"] is not None and amount > 0 and order and order[0] in ro["payee"]:
        order = [ro["payer"], *order]
    cells = [(j, _txt(_at(r, j))) for j in order]
    j, main = next(((j, t) for j, t in cells if re.search(r"[^\W\d_]{2}", t)), next(((j, t) for j, t in cells if t), (None, "")))
    if j is not None and j == ro["one"] and (more := _txt(_at(r, ro["two"]))) and norm(more) not in norm(main):
        main = f"{main} {more}"
    if j is not None and (j in ro["payee"] or j == ro["payer"]) and not CARD.search(norm(" ".join(_txt(c) for c in r))):
        more = next((t for p in ro["purpose"] if p != j and re.search(r"[^\W\d_]{3}", t := _txt(_at(r, p)))), "")
        if more and norm(main) in norm(more):
            main = more
        elif more and norm(more) not in norm(main):
            main = f"{main[:80]} · {more}"
    return main[:140].strip()


def _balance(before: list[list], after: list[list], ops: list[dict], sense: int) -> Optional[dict]:
    """Solde du compte, quand le relevé le donne : ligne « Solde au … » autour du tableau (celle d'après compte plus que celle d'avant),
    sinon colonne de solde. Un solde de début de période n'est jamais pris."""
    newest = max(o["d"] for o in ops)
    best = None
    for rank, row in [(0, r) for r in before] + [(1, r) for r in after]:
        text = " ".join(_txt(c) for c in row)
        n = norm(text)
        if not re.search(r"solde|saldo|kontostand|balance", n) or START.search(n):
            continue
        amounts = [v for c in row if (v := parse_amount(c)) is not None and _amountish(c) and not parse_date(_txt(c))]
        if not amounts:                          # tout dans une seule case : « Solde au 22/12/2026 1 234,56 € »
            m = re.search(r"([+\-\u2212]?\d[\d\s.,'’]*[.,]\d{2})\s*(?:€|[A-Z]{3})?\s*$", D_NUM.sub(" ", text))
            amounts = [v] if m and (v := parse_amount(m[1])) is not None else []
        score = (bool(END.search(n)), rank)
        if amounts and (best is None or score > best[0]):
            best = (score, {"amount": round(amounts[-1], 2), "date": parse_date(text) or newest})
    if best:
        return best[1]
    seen = [o for o in ops if o["b"] is not None]
    if not seen:
        return None
    down = sense == 1 or sense == 0 and seen[0]["d"] >= seen[-1]["d"]
    o = seen[0] if down else seen[-1]
    return {"amount": round(o["b"], 2), "date": o["d"]}


def _ofx(text: str) -> dict:
    def tag(block: str, name: str) -> str:
        m = re.search(rf"<{name}>([^<\r\n]*)", block, re.I)
        return re.sub(r"\s+", " ", html.unescape(m[1])).strip() if m else ""
    blocks = [re.split(r"</STMTTRN>|</BANKTRANLIST>", b, flags=re.I)[0] for b in re.split(r"<STMTTRN>", text, flags=re.I)[1:]]
    dec, cur = _decimal(tag(b, "TRNAMT") for b in blocks), tag(text, "CURDEF").upper()
    out = []
    for b in blocks:
        d, v = parse_date(tag(b, "DTPOSTED") or tag(b, "DTUSER")), parse_amount(tag(b, "TRNAMT"), dec)
        name, memo = tag(b, "NAME") or tag(b, "PAYEE"), tag(b, "MEMO")
        if not re.search(r"\w", memo) or norm(memo) in norm(name):
            memo = ""
        label = memo if norm(name) in norm(memo) else f"{name} {memo}".strip()
        if d and v is not None and label:
            out.append({"date": d, "label": label[:140].strip(), "amount": round(v, 2), **({"cur": cur} if cur in CODES else {}),
                        **({"ref": tag(b, "FITID")} if tag(b, "FITID") else {})})
    if not out:
        raise ValueError("Aucune opération reconnue dans ce fichier.")
    n = max(1, len({m.strip() for m in re.findall(r"<(?:BANK|CC)ACCTFROM>(?:(?!</?(?:BANK|CC)ACCT).)*?<ACCTID>([^<\r\n]*)", text, re.I | re.S)}))      # pas les comptes destinataires
    led = re.search(r"<LEDGERBAL>(.*?)(?:</LEDGERBAL>|<AVAILBAL>|</STMTRS>|$)", text, re.I | re.S)
    amount = parse_amount(tag(led[1], "BALAMT"), dec) if led else None
    return {"rows": out, "skipped": len(blocks) - len(out), "columns": {}, "format": "OFX", "accounts": n,
            "balance": {"amount": round(amount, 2), "date": parse_date(tag(led[1], "DTASOF")) or max(r["date"] for r in out)} if amount is not None and n == 1 else None}


def _qif(text: str, hint: str) -> dict:
    recs, cur, take = [], {}, False
    for line in text.splitlines():
        k, v = line[:1].upper(), line[1:].strip()
        if k == "!":
            take = bool(re.match(r"type:\s*(bank|cash|ccard|oth)", v, re.I))
        elif k == "^":
            recs += [cur] if take and cur else []
            cur = {}
        elif k and take and k not in cur:
            cur[k] = v
    recs += [cur] if take and cur else []
    day = lambda s: re.sub(r"\s*'\s*", "/", s).replace(" ", "")  # noqa: E731  21/12'26 : l'année après une apostrophe
    order, dec = _order([day(r.get("D", "")) for r in recs], hint), _decimal(r.get("T", "") for r in recs)
    out = []
    for r in recs:
        d, v = parse_date(day(r.get("D", "")), order), parse_amount(r.get("T") or r.get("U"), dec)
        name, memo = r.get("P", ""), r.get("M", "")
        label = re.sub(r"\s+", " ", name if norm(memo) in norm(name) else memo if norm(name) in norm(memo) else f"{name} {memo}").strip()
        if d and v is not None and label:
            out.append({"date": d, "label": label[:140].strip(), "amount": round(v, 2)})
    if not out:
        raise ValueError("Aucune opération reconnue dans ce fichier.")
    return {"rows": out, "skipped": len(recs) - len(out), "columns": {}, "format": "QIF", "accounts": 1, "balance": None}
