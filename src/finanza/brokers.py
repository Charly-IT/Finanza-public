"""Import des positions d'un courtier : le fichier « portefeuille » ou « positions » exporté depuis l'espace client
(Boursorama, Bourse Direct, Fortuneo, Degiro, Saxo, Interactive Brokers…). On y lit, ligne par ligne, le nom du titre,
son code ISIN ou son symbole, la quantité et le prix de revient ; les codes ISIN sont ensuite traduits en symboles Yahoo."""
from __future__ import annotations

import csv
import io
import re
from typing import Optional

from .budget import MAX_FILE, _decode, norm, parse_amount

ISIN_RE = re.compile(r"\b([A-Z]{2}[A-Z0-9]{9}[0-9])\b")
H_NAME = ("libelle", "nom", "produit", "titre", "instrument", "designation", "name", "description", "libelle valeur", "valeur", "actif")
H_ISIN = ("isin", "code isin", "symbole/isin", "isin code")
H_SYMBOL = ("symbole", "ticker", "mnemo", "mnemonique", "symbol", "code")
H_QTY = ("quantite", "qte", "quantity", "qty", "nombre", "nb titres", "nombre de titres", "position", "quantite detenue")
H_PRU = ("pru", "prix de revient unitaire", "prix moyen d'achat", "prix d'achat moyen", "prix moyen", "cours moyen", "pmp",
         "cours de revient", "prix de revient", "average price", "avg price", "cost price", "prix d'achat", "pam")
H_COST = ("montant investi", "prix de revient total", "valeur d'achat", "cout total", "cost basis", "montant achat", "total achat")
SKIP = ("total", "especes", "liquidites", "cash", "solde", "sous-total")
EXACT_ONLY = {"valeur", "code", "position", "nom", "actif"}      # trop courts pour « commence par »


def _find(header: list[str], names: tuple, taken: set) -> Optional[int]:
    h = [norm(x).strip(" :\"'*") for x in header]
    for n in names:
        for i, x in enumerate(h):
            if x == n and i not in taken:
                return i
    for n in names:
        if n in EXACT_ONLY:
            continue
        for i, x in enumerate(h):
            if x.startswith(n) and i not in taken:
                return i
    return None


def read_positions(raw: bytes) -> dict:
    if len(raw) > MAX_FILE:
        raise ValueError("Fichier trop gros (5 Mo au plus).")
    lines = [l for l in _decode(raw).splitlines() if l.strip()]
    if not lines:
        raise ValueError("Le fichier est vide.")
    delim = max((";", ",", "\t", "|"), key=lambda d: sum(l.count(d) for l in lines[:40]))
    rows = list(csv.reader(io.StringIO("\n".join(lines)), delimiter=delim))
    cols, start, header = None, 0, None
    for i, row in enumerate(rows[:30]):
        taken: set = set()
        found = {}
        for k, names in (("qty", H_QTY), ("isin", H_ISIN), ("symbol", H_SYMBOL), ("cost", H_COST), ("pru", H_PRU), ("name", H_NAME)):
            j = _find(row, names, taken)
            found[k] = j
            if j is not None:
                taken.add(j)
        if found["qty"] is not None and (found["name"] is not None or found["isin"] is not None or found["symbol"] is not None):
            cols, start, header = found, i + 1, row
            break
    if cols is None:
        raise ValueError("Colonnes introuvables : il faut au moins le nom ou le code du titre, et la quantité.")
    out, skipped = [], 0
    for r in rows[start:]:
        def cell(k):
            j = cols[k]
            return r[j].strip() if j is not None and j < len(r) else ""
        name = re.sub(r"\s+", " ", cell("name"))[:80]
        qty = parse_amount(cell("qty"))
        if not qty or qty <= 0 or any(norm(name).startswith(s) for s in SKIP):
            skipped += 1
            continue
        m = ISIN_RE.search(cell("isin").upper()) or ISIN_RE.search(" ".join(r).upper())
        isin = m.group(1) if m else ""
        symbol = cell("symbol").upper() if cols["symbol"] is not None else ""
        if symbol and (ISIN_RE.fullmatch(symbol) or not re.fullmatch(r"[A-Z0-9.^=\-]{1,20}", symbol)):
            symbol = ""
        pru = parse_amount(cell("pru")) if cols["pru"] is not None else None
        if pru is None and cols["cost"] is not None:
            cost = parse_amount(cell("cost"))
            pru = abs(cost) / qty if cost else None
        if not (name or isin or symbol):
            skipped += 1
            continue
        out.append({"name": name, "isin": isin, "symbol": symbol, "qty": round(qty, 6),
                    "pru": round(abs(pru), 4) if pru else None})
    if not out:
        raise ValueError("Aucune position reconnue dans ce fichier.")
    used = {k: header[j] for k, j in cols.items() if j is not None and j < len(header)}
    return {"rows": out, "skipped": skipped, "columns": used}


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
