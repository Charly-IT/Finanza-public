"""Import des positions d'un courtier : le fichier « portefeuille » ou « positions » exporté depuis l'espace client
(Boursorama, Bourse Direct, Fortuneo, Degiro, Saxo, Interactive Brokers…), en CSV ou en Excel. On y lit, ligne par ligne, le nom
du titre, son code ISIN ou son symbole, la quantité et le prix de revient ; les codes ISIN sont ensuite traduits en symboles Yahoo."""
from __future__ import annotations

import re
from typing import Optional

from .releves import _at, _decimal, _head, _txt, norm, parse_amount, parse_date, table

ISIN_RE = re.compile(r"\b([A-Z]{2}[A-Z0-9]{9}[0-9])\b")
NAME = ("libelle", "nom", "produit", "titre", "instrument", "designation", "name", "description", "security description", "security name", "security",
        "stock", "holding", "investment", "investment name", "company", "libelle valeur", "valeur", "actif", "product", "produkt", "bezeichnung", "wertpapier",
        "wertpapiername", "wertpapierbezeichnung", "gattungsbezeichnung", "titel", "titolo", "descrizione", "strumento", "prodotto", "nome", "producto",
        "nombre", "denominacion", "descripcion", "titulo", "produto", "designacao", "ativo", "naam", "omschrijving", "effect", "fonds")
ISIN = ("isin", "code isin", "symbole isin", "symbol isin", "symbool isin", "simbolo isin", "isin code", "codice isin", "codigo isin", "isin wkn")
SYMBOL = ("symbole", "ticker", "mnemo", "mnemonique", "symbol", "code", "simbolo", "symbool", "kurzel", "epic", "ticker symbol")
QTY = ("quantite", "qte", "quantity", "qty", "nb titres", "nombre de titres", "nombre de parts", "nb de titres", "quantite detenue", "shares", "units", "units held",
       "no of shares", "number of shares", "stuck", "stuck nominale", "stuck nom", "stuckzahl", "anzahl", "bestand", "menge", "nominale", "nominal", "quantita",
       "qta", "cantidad", "titulos", "participaciones", "num titulos", "quantidade", "qtd", "aantal", "position", "nombre", "amount")
PRU = ("pru", "prix de revient unitaire", "prix moyen d achat", "prix d achat moyen", "prix moyen", "cours moyen", "pmp", "cours de revient", "prix de revient",
       "average price", "avg price", "average cost", "average cost basis", "avg cost", "average cost per share", "cost share", "cost per share", "unit cost",
       "cost price", "open price", "average open price", "prix d achat", "prix d ouverture", "cout unitaire", "cout moyen", "cout de revient", "pam", "buyingprice", "buying price", "einstandskurs", "einstandspreis",
       "kaufkurs", "o kaufkurs", "o einstandskurs", "durchschnittskurs", "durchschnittlicher einstandskurs", "kaufpreis", "eroffnungskurs", "prezzo medio",
       "prezzo medio di carico", "p zo medio di carico", "prezzo di carico", "pmc", "precio medio", "precio medio de compra", "coste medio", "precio de compra",
       "preco medio", "preco medio de compra", "preco de compra", "gemiddelde aankoopprijs", "gemiddelde aankoopkoers", "gem aankoopprijs", "aankoopkoers",
       "aankoopprijs", "gak")
COST = ("montant investi", "prix de revient total", "valeur d achat", "cout total", "cost basis", "cost basis total", "total cost", "book cost", "cost",
        "book value", "montant achat", "total achat", "einstandswert", "kaufwert", "anschaffungswert", "controvalore di carico", "valore di carico", "ctv di carico",
        "coste total", "coste", "valor de compra", "importe de compra", "custo total", "valor de aquisicao", "aankoopwaarde", "kostprijs")
SKIP = re.compile(r"(total|especes|liquidit|cash|solde|sous total|summe|gesamt|guthaben|saldo|efectivo|liquidez|dinheiro|contanti|kontant|geld|account total|pending activity)")
UNITS = re.compile(r"\s*(?:stück|stk|st|titres?|parts?|shares?|units?|pcs?|azioni|quote|aandelen)\.?$", re.I)       # « 12 Stück »
SHORT = {"valeur", "code", "position", "nom", "actif", "nombre", "amount", "cost", "name", "coste", "stock", "nome", "naam"}      # trop courts pour « commence par »


def _find(heads: list[str], names: tuple, taken: set) -> Optional[int]:
    free = [i for i, h in enumerate(heads) if h and i not in taken]
    return next((i for n in names for i in free if heads[i] == n), None) if any(heads[i] in names for i in free) else \
        next((i for n in names if n not in SHORT for i in free if heads[i].startswith(n)), None)


def _columns(row: list) -> Optional[dict]:
    """Les colonnes utiles, si cette ligne est l'en-tête des positions : une quantité, et de quoi reconnaître le titre."""
    heads, taken, found = [_head(c) if isinstance(c, str) and len(c) < 60 else "" for c in row], set(), {}
    for k, names in (("isin", ISIN), ("symbol", SYMBOL), ("cost", COST), ("pru", PRU), ("qty", QTY), ("name", NAME)):
        found[k] = _find(heads, names, taken)
        if found[k] is not None:
            taken.add(found[k])
    known = found["isin"] is not None or found["symbol"] is not None
    if found["qty"] is None or not (known or found["name"] is not None) or heads[found["qty"]] == "amount" and not known:
        return None                              # « Amount » est une quantité chez Degiro, un montant partout ailleurs
    return found


def read_positions(raw: bytes) -> dict:
    rows = table(raw)
    best = None
    for i, row in enumerate(rows[:400]):         # le relevé d'Interactive Brokers contient plusieurs tableaux : le bon est le plus complet
        c = _columns(row)
        score = sum(j is not None for j in c.values()) if c else 0
        if c and (best is None or score > best[0]):
            best = (score, i, c)
    if best is None:
        raise ValueError("Colonnes introuvables : il faut au moins le nom ou le code du titre, et la quantité.")
    _, start, cols = best
    header, body = rows[start], rows[start + 1:]
    section = _txt(header[0]) if len(header) > 2 and norm(header[1]) == "header" else ""        # « Open Positions,Header,… » puis « Open Positions,Data,… »
    if section:
        body = [r for r in body if _txt(r[0]) == section and _txt(_at(r, 1)) == "Data"]
        kind = next((j for j, h in enumerate(header) if norm(h) == "datadiscriminator"), None)
        body = [r for r in body if kind is None or norm(_at(r, kind)) in ("summary", "position")]
    taken = {j for j in cols.values() if j is not None} - {cols["qty"], cols["pru"], cols["cost"]}
    dec = _decimal(c for r in body for j, c in enumerate(r) if j not in taken and isinstance(c, str) and re.search(r"\d", c) and not re.search(r"[^\W\d_]{4}", c) and not parse_date(c))
    num = lambda r, k: parse_amount(UNITS.sub("", v) if isinstance(v := _at(r, cols[k]), str) else v, dec)  # noqa: E731
    out, skipped = [], 0
    for r in body:
        cell = lambda k: _txt(_at(r, cols[k])) if cols[k] is not None else ""  # noqa: E731,B023
        name, qty = cell("name")[:80], num(r, "qty") if cols["qty"] is not None else None
        m = ISIN_RE.search(cell("isin").upper()) or ISIN_RE.search(" ".join(_txt(c) for c in r).upper())
        isin = m.group(1) if m else ""
        symbol = re.sub(r"\*+$", "", cell("symbol").upper())
        if symbol and (ISIN_RE.fullmatch(symbol) or not re.fullmatch(r"[A-Z0-9.^=\-]{1,20}", symbol)):
            symbol = ""
        if not qty or qty <= 0 or not (name or isin or symbol) or not isin and SKIP.match(_head(name or symbol)):
            skipped += 1
            continue
        pru = num(r, "pru") if cols["pru"] is not None else None
        if pru is None and cols["cost"] is not None:
            cost = num(r, "cost")
            pru = abs(cost) / qty if cost else None
        out.append({"name": name, "isin": isin, "symbol": symbol, "qty": round(qty, 6),
                    "pru": round(abs(pru), 4) if pru else None})
    if not out:
        raise ValueError("Aucune position reconnue dans ce fichier.")
    return {"rows": out, "skipped": skipped, "columns": {k: _txt(header[j]) for k, j in cols.items() if j is not None}}


def resolve(src, rows: list[dict]) -> list[dict]:
    """Trouve le symbole Yahoo de chaque ligne (par code ISIN, sinon par nom). Préfère la cotation à Paris."""
    out = []
    for r in rows:
        r = dict(r)
        if not r["symbol"]:
            q = r["isin"] or r["name"]
            try:
                found = src.search(q) if q else []
            except Exception:                            # noqa: BLE001  source en panne : l'utilisateur complète
                found = []
            found = [f for f in found if f.get("type") not in ("Option", "Future")]
            best = next((f for f in found if f.get("exchange") in ("Paris", "PAR")), found[0] if found else None)
            if best:
                r["symbol"] = best["symbol"]
                r["name"] = r["name"] or best["name"]
                r["guess"] = not r["isin"]               # trouvé par le nom : à vérifier
        out.append(r)
    return out
