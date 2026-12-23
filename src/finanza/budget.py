"""Budget : opérations importées depuis un relevé CSV de banque, catégories et règles de classement.

- Import : le fichier est lu tel quel (UTF-8 ou Windows-1252, séparateur ; , ou tabulation). Les colonnes (date, libellé,
  montant, ou débit / crédit) sont reconnues d'après l'en-tête des banques françaises et des néobanques ; sans
  en-tête, d'après le contenu. Une opération déjà importée n'est jamais ajoutée deux fois.
- Catégories : créées par l'utilisateur (une liste est proposée, rien n'est imposé). Type dépense, revenu ou mouvement
  interne (virement vers l'épargne : ni dépense ni revenu). Budget mensuel facultatif.
- Règles : « le libellé contient … » → catégorie. Appliquées à l'import et sur demande."""
from __future__ import annotations

import base64
import csv
import datetime as dt
import hashlib
import io
import re
import secrets
import unicodedata
from collections import Counter
from typing import Callable, Optional

from .db import Database, atomic

AMOUNT_MAX = 1e11
KINDS = {"depense": "Dépense", "revenu": "Revenu", "interne": "Mouvement interne"}
SUGGESTED = (
    ("Logement", "depense", "home"), ("Courses", "depense", "receipt"), ("Transports", "depense", "compass"),
    ("Restaurants", "depense", "coins"), ("Loisirs", "depense", "sun"), ("Santé", "depense", "shield"),
    ("Abonnements", "depense", "sync"), ("Shopping", "depense", "wallet"), ("Impôts et taxes", "depense", "book"),
    ("Divers", "depense", "list"), ("Salaire", "revenu", "brief"), ("Autres revenus", "revenu", "plus"),
    ("Épargne", "interne", "target"), ("Virements internes", "interne", "sync"),
)
MAX_TX = 50000
NEAR = 3                              # jours d'écart entre la date du relevé et celle donnée par la banque
MAX_FILE = 5 * 1024 * 1024


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s).strip()


def _id(p: str) -> str:
    return p + secrets.token_hex(4)


# --- lecture des relevés --------------------------------------------------------------------------------
H_DATE = ("date operation", "date d'operation", "date de l'operation", "date op", "dateop", "date", "started date",
          "completed date", "date de comptabilisation", "booking date", "date comptable")
H_LABEL = ("libelle simplifie", "libelle operation", "libelle", "label", "description", "payee", "intitule", "detail",
           "nature de l'operation", "beneficiaire", "communication", "reference")
H_AMOUNT = ("montant", "amount", "montant (eur)", "amount (eur)", "montant(euros)", "montant en euros", "valeur")
H_DEBIT = ("debit", "debit euros", "debit (eur)", "debits")
H_CREDIT = ("credit", "credit euros", "credit (eur)", "credits")
H_BALANCE = ("accountbalance", "solde", "balance", "solde (eur)")
H_CUR = ("devise", "currency", "monnaie")
DATE_RES = ((re.compile(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})"), "dmy"), (re.compile(r"(\d{4})-(\d{2})-(\d{2})"), "ymd"),
            (re.compile(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2})\b"), "dmy2"))


def parse_date(s: str) -> Optional[str]:
    s = (s or "").strip()
    for rx, kind in DATE_RES:
        m = rx.search(s)
        if not m:
            continue
        a, b, c = m.groups()
        try:
            if kind == "ymd":
                d = dt.date(int(a), int(b), int(c))
            elif kind == "dmy":
                d = dt.date(int(c), int(b), int(a))
            else:
                d = dt.date(2000 + int(c), int(b), int(a))
        except ValueError:
            return None
        return d.isoformat()
    return None


def parse_amount(s) -> Optional[float]:
    if s is None:
        return None
    if isinstance(s, (int, float)):
        return float(s) if abs(s) <= AMOUNT_MAX else None       # montant absurde, infini ou NaN : refusé
    t = str(s).strip().replace("\u00a0", "").replace("\u202f", "").replace(" ", "").replace("€", "").replace("EUR", "")
    if not t or not re.fullmatch(r"[+\-]?[\d.,]+[+\-]?", t):
        return None
    neg = t.startswith("-") or t.endswith("-")
    t = t.strip("+-")
    if "," in t and "." in t:                     # 1.234,56 ou 1,234.56 : le dernier séparateur est la virgule décimale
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


def _decode(raw: bytes) -> str:
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def _find(header: list[str], names: tuple) -> Optional[int]:
    h = [norm(x).strip(" :\"'") for x in header]
    for n in names:                               # l'ordre des noms donne la priorité (date d'opération avant date de valeur)
        for i, x in enumerate(h):
            if x == n:
                return i
    for n in names:
        for i, x in enumerate(h):
            if x.startswith(n) and "valeur" not in x:
                return i
    return None


def read_statement(raw: bytes) -> dict:
    """Lit un relevé CSV. Renvoie les opérations reconnues et les colonnes utilisées."""
    if len(raw) > MAX_FILE:
        raise ValueError("Fichier trop gros (5 Mo au plus).")
    text = _decode(raw)
    lines = [l for l in text.splitlines() if l.strip()]
    if not lines:
        raise ValueError("Le fichier est vide.")
    sample = "\n".join(lines[:40])
    delim = max((";", ",", "\t", "|"), key=lambda d: sum(l.count(d) for l in lines[:40]))
    rows = list(csv.reader(io.StringIO("\n".join(lines)), delimiter=delim))
    cols, start = None, 0
    for i, row in enumerate(rows[:30]):           # l'en-tête peut venir après quelques lignes d'informations
        di, li = _find(row, H_DATE), _find(row, H_LABEL)
        ai, de, cr = _find(row, H_AMOUNT), _find(row, H_DEBIT), _find(row, H_CREDIT)
        if di is not None and li is not None and (ai is not None or de is not None or cr is not None):
            cols, start = {"date": di, "label": li, "amount": ai, "debit": de, "credit": cr}, i + 1
            header = row
            break
    if cols is None:                              # pas d'en-tête : on devine d'après le contenu
        header = None
        width = max((len(r) for r in rows[:40]), default=0)
        score = {k: [0] * width for k in ("date", "amount", "text")}
        for r in rows[:40]:
            for j, v in enumerate(r):
                if parse_date(v):
                    score["date"][j] += 1
                elif parse_amount(v) is not None:
                    score["amount"][j] += 1
                elif len(v.strip()) > 3:
                    score["text"][j] += len(v.strip())
        di = max(range(width), key=lambda j: score["date"][j]) if width else None
        ai = max((j for j in range(width) if j != di), key=lambda j: score["amount"][j], default=None)
        li = max((j for j in range(width) if j not in (di, ai)), key=lambda j: score["text"][j], default=None)
        if di is None or ai is None or li is None or not score["date"][di] or not score["amount"][ai]:
            raise ValueError("Colonnes introuvables : il faut au moins une date, un libellé et un montant.")
        cols = {"date": di, "label": li, "amount": ai, "debit": None, "credit": None}
    cj = _find(header, H_CUR) if header else None
    out, skipped = [], 0
    for r in rows[start:]:
        def cell(k):
            j = cols[k]
            return r[j] if j is not None and j < len(r) else ""
        d = parse_date(cell("date"))
        label = re.sub(r"\s+", " ", cell("label")).strip()[:140]
        if cols["amount"] is not None:
            amt = parse_amount(cell("amount"))
        else:
            deb, cre = parse_amount(cell("debit")), parse_amount(cell("credit"))
            amt = (cre or 0) - abs(deb or 0) if (deb is not None or cre is not None) else None
        if not d or amt is None or not label:
            skipped += 1
            continue
        cur = r[cj].strip().upper() if cj is not None and cj < len(r) else ""
        out.append({"date": d, "label": label, "amount": round(amt, 2), **({"cur": cur} if re.fullmatch("[A-Z]{3}", cur) else {})})
    if not out:
        raise ValueError("Aucune opération reconnue dans ce fichier.")
    balance = _balance(rows[:start] if header else [], header, rows[start:], cols)
    names = {k: (header[j] if header and j is not None and j < len(header) else (f"colonne {j + 1}" if j is not None else None))
             for k, j in cols.items()}
    return {"rows": out, "skipped": skipped, "columns": {k: v for k, v in names.items() if v}, "delimiter": delim, "balance": balance}


def _balance(before: list[list[str]], header: Optional[list[str]], body: list[list[str]], cols: dict) -> Optional[dict]:
    """Solde du compte, quand le relevé le donne : ligne « Solde au … » avant l'en-tête, ou colonne de solde."""
    for row in before:
        txt = " ".join(row)
        if "solde" in norm(txt):
            amounts = [parse_amount(c) for c in row if parse_amount(c) is not None and not parse_date(c)]
            if amounts:
                return {"amount": round(amounts[-1], 2), "date": parse_date(txt)}
    j = _find(header, H_BALANCE) if header else None
    if j is not None and j not in cols.values():
        best = None
        for r in body:
            d = parse_date(r[cols["date"]]) if cols["date"] < len(r) else None
            v = parse_amount(r[j]) if j < len(r) else None
            if d and v is not None and (best is None or d > best["date"]):
                best = {"amount": round(v, 2), "date": d}
        return best
    return None


class Budget:
    convert: Optional[Callable[[float, str, str], float]] = None          # taux de change, branché par api.py

    def __init__(self, db: Database):
        self.db = db

    def currency(self) -> str:
        return (self.db.kv_get("profile", None) or {}).get("currency") or "EUR"

    # --- catégories ------------------------------------------------------------------------------
    def categories(self) -> list[dict]:
        return self.db.kv_get("categories", None) or []

    def suggested(self) -> list[dict]:
        have = {norm(c["name"]) for c in self.categories()}
        return [{"name": n, "kind": k, "icon": i, "have": norm(n) in have} for n, k, i in SUGGESTED]

    def _cat_body(self, body: dict, cur: Optional[dict] = None) -> dict:
        c = dict(cur or {})
        if "name" in body or not cur:
            name = re.sub(r"\s+", " ", str(body.get("name") or "")).strip()[:40]
            if not name:
                raise ValueError("Donne un nom à la catégorie.")
            if any(norm(x["name"]) == norm(name) and x["id"] != c.get("id") for x in self.categories()):
                raise ValueError("Cette catégorie existe déjà.")
            c["name"] = name
        if "kind" in body or not cur:
            k = body.get("kind") or "depense"
            if k not in KINDS:
                raise ValueError("Type de catégorie inconnu.")
            c["kind"] = k
        if "icon" in body:
            c["icon"] = re.sub(r"[^a-z]", "", str(body.get("icon") or ""))[:20] or "list"
        if "budget" in body:
            b = body.get("budget")
            b = None if b in (None, "") else parse_amount(b)
            if b is not None and b < 0:
                raise ValueError("Le budget doit être positif.")
            c["budget"] = b
        return c

    @atomic
    def cat_add(self, body: dict) -> list[dict]:
        cats = self.categories()
        if len(cats) >= 80:
            raise ValueError("80 catégories au plus.")
        cats.append({"id": _id("c"), "icon": "list", "budget": None, **self._cat_body(body)})
        self.db.kv_set("categories", cats)
        return cats

    @atomic
    def cat_add_many(self, names: list[str]) -> list[dict]:
        for n, k, i in SUGGESTED:
            if n in names and not any(norm(c["name"]) == norm(n) for c in self.categories()):
                self.cat_add({"name": n, "kind": k, "icon": i})
        return self.categories()

    @atomic
    def cat_update(self, cid: str, body: dict) -> list[dict]:
        cats = self.categories()
        for i, c in enumerate(cats):
            if c["id"] == cid:
                cats[i] = self._cat_body(body, c)
                self.db.kv_set("categories", cats)
                return cats
        raise KeyError(cid)

    @atomic
    def cat_delete(self, cid: str) -> list[dict]:
        cats = [c for c in self.categories() if c["id"] != cid]
        if len(cats) == len(self.categories()):
            raise KeyError(cid)
        self.db.kv_set("categories", cats)
        txs = self._tx()
        for t in txs:
            if t.get("cat") == cid:
                t["cat"] = None
        self.db.kv_set("tx", txs)
        self.db.kv_set("rules", [r for r in self.rules() if r["cat"] != cid])
        return cats

    # --- règles ----------------------------------------------------------------------------------
    def rules(self) -> list[dict]:
        return self.db.kv_get("rules", None) or []

    @atomic
    def rule_add(self, body: dict) -> dict:
        word = re.sub(r"\s+", " ", str(body.get("contains") or "")).strip()[:60]
        cat = body.get("cat")
        if len(norm(word)) < 2:
            raise ValueError("Indique un mot du libellé (2 lettres au moins).")
        if not any(c["id"] == cat for c in self.categories()):
            raise ValueError("Choisis une catégorie.")
        rules = [r for r in self.rules() if norm(r["contains"]) != norm(word)]
        rules.insert(0, {"id": _id("r"), "contains": word, "cat": cat})
        self.db.kv_set("rules", rules[:300])
        n = self.apply_rules(only_empty=bool(body.get("only_empty", True)))
        return {"rules": rules, "applied": n}

    @atomic
    def rule_delete(self, rid: str) -> list[dict]:
        rules = [r for r in self.rules() if r["id"] != rid]
        if len(rules) == len(self.rules()):
            raise KeyError(rid)
        self.db.kv_set("rules", rules)
        return rules

    def _matcher(self):
        """Libellé → catégorie, d'après les règles lues une seule fois : un relevé de 5 000 lignes se classe d'un coup."""
        rules = [(norm(r["contains"]), r["cat"]) for r in self.rules()]          # la règle la plus récente l'emporte

        def match(label: str) -> Optional[str]:
            n = norm(label)
            return next((c for w, c in rules if w in n), None)
        return match

    @atomic
    def apply_rules(self, only_empty: bool = True) -> int:
        txs, n, match = self._tx(), 0, self._matcher()
        for t in txs:
            if only_empty and t.get("cat"):
                continue
            if t.get("manual"):
                continue
            c = match(t["label"])
            if c and c != t.get("cat"):
                t["cat"], n = c, n + 1
        self.db.kv_set("tx", txs)
        return n

    # --- opérations ------------------------------------------------------------------------------
    def _tx(self) -> list[dict]:
        return self.db.kv_get("tx", None) or []

    @staticmethod
    def _sum(text: str) -> str:
        return hashlib.sha1(text.encode()).hexdigest()[:16]

    def _hash(self, account: str, r: dict, k: int) -> str:
        return self._sum(f"{account}|{r['date']}|{r.get('fx') or format(r['amount'], '.2f')}|{norm(r['label'])}|{k}")

    def _open(self, data: str) -> dict:
        try:
            raw = base64.b64decode(data or "", validate=True)
        except Exception:                          # noqa: BLE001
            raise ValueError("Fichier illisible.")
        st = read_statement(raw)
        abroad = {r["cur"] for r in st["rows"] if r.get("cur")} - {self.currency()}
        st["rows"] = self.home(st["rows"])
        if abroad:
            st["balance"] = None                   # solde dans une autre devise : il ne vaut pas tel quel
        return st

    def home(self, rows: list[dict]) -> list[dict]:
        """Ramène les montants à la devise du profil. Le montant d'origine reste dans le libellé et sert d'empreinte :
        le taux change tous les jours, pas lui. Va chercher le taux : à appeler hors verrou."""
        to, rate = self.currency(), {}
        for r in rows:
            c = r.pop("cur", None)
            if not c or c == to or not self.convert:
                continue
            if c not in rate:
                rate[c] = self.convert(1.0, c, to)
            r["fx"] = f"{r['amount']:.2f} {c}"
            r["label"] = f"{r['label'][:120]} · {format(abs(r['amount']), '.2f').replace('.', ',')} {c}"
            r["amount"] = round(r["amount"] * rate[c], 2)
        return rows

    def _fit(self, rows: list[dict], account: str, src: str) -> list[dict]:
        """Range chaque ligne reçue : nouvelle, ou déjà là (`old` : l'opération d'avant). N'écrit rien.

        De la lecture la plus sûre à la plus souple :
        1. la référence donnée par la banque, puis l'empreinte (compte, date, montant, libellé) ;
        2. la même ligne, importée une fois sans compte et une fois avec ;
        3. la même opération venue d'ailleurs, relevé d'un côté et banque de l'autre : le libellé change, pas le montant,
           et la date bouge de trois jours au plus.
        Une opération d'avant ne sert qu'une fois : deux cafés identiques le même jour restent deux opérations.
        Celles saisies à la main ne sont jamais rapprochées : un paiement en espèces peut avoir le même montant."""
        txs, match = self._tx(), self._matcher()
        known = {k: t for t in txs for k in (t["h"], *t.get("alt", ()))}
        twice = {ref for ref, n in Counter(r.get("ref") for r in rows).items() if n > 1}
        out, seen, used = [], Counter(), set()
        for r in rows:
            key = (r["date"], r.get("fx") or r["amount"], norm(r["label"]))
            ref = r.get("ref")
            out.append({"date": r["date"], "label": r["label"], "amount": r["amount"], "row": r, "h": self._hash(account, r, seen[key]), "k": seen[key],
                        "rh": self._sum(f"{account}|#{ref}") if ref and ref not in twice else None,
                        "name": key[2], "cat": match(r["label"]), "old": None, "same": False})
            seen[key] += 1
        for field in ("rh", "h"):
            for o in out:
                t = known.get(o[field]) if o[field] and not o["old"] else None
                if t is not None and t["id"] not in used:
                    used.add(t["id"])
                    o["old"], o["same"] = t, True
        read = [t for t in txs if t["id"] not in used and not t["h"].startswith("m")]
        self._pair(out, [t for t in read if bool(t.get("account")) != bool(account)], 0)
        if account:
            other = (lambda t: t.get("src") != "bank") if src == "bank" else (lambda t: t.get("src") == "bank")
            self._pair(out, [t for t in read if t.get("account") == account and other(t)], NEAR, sure=True)
            if src == "bank":
                self._pair(out, [t for t in read if not t.get("account")], NEAR)
        return out

    @staticmethod
    def _pair(out: list[dict], pool: list[dict], gap: int, sure: bool = False) -> None:
        """Rapproche les lignes encore seules des opérations de `pool` : même montant, `gap` jours d'écart au plus, la date la
        plus proche d'abord. Sans certitude sur le compte (`sure`), il faut que la moitié des lignes de la période se retrouvent :
        les mêmes frais prélevés le même jour sur deux comptes ne suffisent pas."""
        taken = {o["old"]["id"] for o in out if o["old"]}
        day = lambda d: dt.date.fromisoformat(d).toordinal()
        by: dict[tuple, list[dict]] = {}
        for t in pool:
            if t["id"] not in taken:
                by.setdefault((t["amount"], day(t["date"])), []).append(t)
        if not by:
            return
        found = []
        for i, o in enumerate(out):
            if o["old"] is None:
                d = day(o["date"])
                found += [(abs(g), i, t["id"], t) for g in range(-gap, gap + 1) for t in by.get((o["amount"], d + g), ())
                          if gap or norm(t["label"]) == o["name"]]
        found.sort(key=lambda f: f[:3])
        got: dict[int, dict] = {}
        for _, i, tid, t in found:
            if i not in got and tid not in taken:
                got[i] = t
                taken.add(tid)
        if not sure:
            lo, hi = min(d for _, d in by), max(d for _, d in by)
            if 2 * len(got) < sum(1 for o in out if o["old"] is None and lo <= day(o["date"]) <= hi):
                return
        for i, t in got.items():
            out[i]["old"] = t

    @atomic
    def _write(self, rows: list[dict], account: str, src: str) -> dict:
        """Ajoute les nouvelles lignes ; les opérations retrouvées gardent leur libellé et leur catégorie, et retiennent
        l'empreinte de cette lecture : la prochaine les reconnaît d'emblée."""
        txs, fit = self._tx(), self._fit(rows, account, src)
        by_id = {t["id"]: t for t in txs}
        taken = {k for t in txs for k in (t["h"], *t.get("alt", ()))}
        new, changed = [], False
        for o in fit:
            if o["old"] is None:
                h, k = o["h"], o["k"]
                while h in taken:                          # même date, même montant et même libellé qu'une autre
                    k += 1
                    h = self._hash(account, o["row"], k)
                taken.add(h)
                keep = {f: o["row"][f] for f in ("id", "cat", "manual", "note", "ia") if f in o["row"]}      # opération déplacée d'un compte à l'autre
                new.append({"id": _id("t"), "h": h, "date": o["date"], "label": o["label"], "amount": o["amount"],
                            "account": account, "cat": o["cat"], "src": src, **({"alt": [o["rh"]]} if o["rh"] else {}), **keep})
                continue
            t = by_id[o["old"]["id"]]
            if account and not t.get("account"):
                t["account"], changed = account, True      # on sait maintenant de quel compte elle vient
            if o["same"] and src == "bank" and not t.get("src"):
                t["src"], changed = "bank", True
            more = [h for h in (o["h"], o["rh"]) if h and h not in taken]
            if more:
                t["alt"], changed = [*t.get("alt", ()), *more][-8:], True
                taken.update(more)
        if len(txs) + len(new) > MAX_TX:
            raise ValueError(f"{MAX_TX} opérations au plus.")
        if new or changed:
            txs.extend(new)
            txs.sort(key=lambda t: t["date"], reverse=True)
            self.db.kv_set("tx", txs)
        return {"added": len(new), "dups": len(fit) - len(new), "categorized": sum(1 for t in new if t["cat"])}

    def preview(self, body: dict) -> dict:
        account = str(body.get("account") or "")
        st = self._open(body.get("data", ""))
        rows = self._fit(st["rows"], account, "csv")
        new = [r for r in rows if r["old"] is None]
        return {"columns": st["columns"], "skipped": st["skipped"], "total": len(rows), "new": len(new),
                "dups": len(rows) - len(new), "from": min(r["date"] for r in rows), "to": max(r["date"] for r in rows),
                "categorized": sum(1 for r in new if r["cat"]), "balance": st["balance"],
                "sample": [{k: r[k] for k in ("date", "label", "amount", "cat")} for r in new[:8]]}

    def import_(self, body: dict) -> dict:
        st = self._open(body.get("data", ""))
        return {**self._insert(st["rows"], str(body.get("account") or "")), "balance": st["balance"]}

    @atomic
    def _insert(self, rows: list[dict], account: str) -> dict:
        return self._write(rows, account, "csv")

    @atomic
    def add_rows(self, rows: list[dict], account: str) -> int:
        """Opérations venues directement de la banque : mêmes règles et même anti-doublon qu'un relevé importé."""
        return self._write(sorted(rows, key=lambda r: (r["date"], r["amount"], r["label"])), account, "bank")["added"]

    @atomic
    def move(self, frm: str, to: str) -> int:
        """Deux comptes n'en font qu'un : les opérations du premier passent sur le second, sans doublon."""
        txs = self._tx()
        rows = sorted((t for t in txs if t.get("account") == frm), key=lambda t: (t["date"], t["amount"], t["label"]))
        self.db.kv_set("tx", [t for t in txs if t.get("account") != frm])
        return self._write(rows, to, "bank")["added"]

    @atomic
    def add(self, body: dict) -> dict:
        d = parse_date(str(body.get("date") or "")) or dt.date.today().isoformat()
        amt = parse_amount(body.get("amount"))
        label = re.sub(r"\s+", " ", str(body.get("label") or "")).strip()[:140]
        if amt is None or not label:
            raise ValueError("Indique un libellé et un montant.")
        if body.get("cat") and body["cat"] not in [c["id"] for c in self.categories()]:
            raise ValueError("Catégorie inconnue.")
        t = {"id": _id("t"), "h": _id("m"), "date": d, "label": label, "amount": round(amt, 2),
             "account": str(body.get("account") or ""), "cat": body.get("cat") or self._matcher()(label), "manual": bool(body.get("cat"))}
        txs = self._tx()
        txs.append(t)
        txs.sort(key=lambda x: x["date"], reverse=True)
        self.db.kv_set("tx", txs)
        return t

    @atomic
    def update(self, tid: str, body: dict) -> dict:
        txs = self._tx()
        for t in txs:
            if t["id"] == tid:
                if "cat" in body:
                    c = body["cat"] or None
                    if c and not any(x["id"] == c for x in self.categories()):
                        raise ValueError("Catégorie inconnue.")
                    t["cat"], t["manual"] = c, bool(c)
                    t.pop("ia", None)
                if "note" in body:
                    t["note"] = str(body["note"] or "")[:200]
                self.db.kv_set("tx", txs)
                return t
        raise KeyError(tid)

    @atomic
    def delete(self, tid: str) -> None:
        txs = self._tx()
        rest = [t for t in txs if t["id"] != tid]
        if len(rest) == len(txs):
            raise KeyError(tid)
        self.db.kv_set("tx", rest)

    def list(self, month: str = "", cat: str = "", q: str = "", limit: int = 300) -> dict:
        txs = self._tx()
        if month:
            txs = [t for t in txs if t["date"].startswith(month)]
        if cat == "none":
            txs = [t for t in txs if not t.get("cat")]
        elif cat:
            txs = [t for t in txs if t.get("cat") == cat]
        if q:
            nq = norm(q)
            txs = [t for t in txs if nq in norm(t["label"])]
        return {"items": txs[:limit], "count": len(txs), "total": round(sum(t["amount"] for t in txs), 2)}

    def months(self) -> list[str]:
        return sorted({t["date"][:7] for t in self._tx()}, reverse=True)

    # --- synthèse --------------------------------------------------------------------------------
    def summary(self, month: str = "") -> dict:
        month = month or dt.date.today().strftime("%Y-%m")
        if not re.fullmatch(r"\d{4}-\d{2}", month):
            raise ValueError("Mois invalide.")
        cats = {c["id"]: c for c in self.categories()}
        txs = self._tx()

        def kind(t):
            c = cats.get(t.get("cat"))
            if c:
                return c["kind"]
            return "revenu" if t["amount"] > 0 else "depense"

        def totals(m):
            inc = sum(t["amount"] for t in txs if t["date"].startswith(m) and kind(t) == "revenu")
            out = -sum(t["amount"] for t in txs if t["date"].startswith(m) and kind(t) == "depense")
            return round(inc, 2), round(out, 2)

        inc, out = totals(month)
        by = {}
        for t in txs:
            if t["date"].startswith(month) and kind(t) == "depense":
                k = t.get("cat") or ""
                by[k] = by.get(k, 0) - t["amount"]
        rows = []
        for k, v in sorted(by.items(), key=lambda x: -x[1]):
            c = cats.get(k)
            rows.append({"id": k or "none", "name": c["name"] if c else "Sans catégorie", "icon": (c or {}).get("icon", "list"),
                         "spent": round(v, 2), "budget": (c or {}).get("budget")})
        for c in cats.values():                   # catégories avec budget mais sans dépense ce mois-ci
            if c["kind"] == "depense" and c.get("budget") and c["id"] not in by:
                rows.append({"id": c["id"], "name": c["name"], "icon": c.get("icon", "list"), "spent": 0.0, "budget": c["budget"]})
        y, m = map(int, month.split("-"))
        hist = []
        for i in range(5, -1, -1):
            yy, mm = y, m - i
            while mm < 1:
                yy, mm = yy - 1, mm + 12
            key = f"{yy:04d}-{mm:02d}"
            a, b = totals(key)
            hist.append({"month": key, "income": a, "spent": b})
        # revenus habituels, tant que ceux du mois ne sont pas arrivés (paye versée le 28) : le « reste » ne plonge pas dans le rouge pour rien
        known = sorted(h["income"] for h in hist[2:-1] if h["income"] > 0)
        usual = known[len(known) // 2] if known else 0
        waiting = month == dt.date.today().strftime("%Y-%m") and inc < usual * .6
        budget_total = sum(c.get("budget") or 0 for c in cats.values() if c["kind"] == "depense")
        budget_spent = sum(r["spent"] for r in rows if r.get("budget"))      # seules les catégories qui ont un budget comptent
        return {"month": month, "income": inc, "spent": out, "left": round(inc - out, 2), "expected": usual if waiting else None, "budget": budget_total or None, "budget_spent": round(budget_spent, 2),
                "by_cat": rows, "history": hist, "uncategorized": sum(1 for t in txs if t["date"].startswith(month) and not t.get("cat")),
                "count": sum(1 for t in txs if t["date"].startswith(month)), "has_data": bool(txs),
                "last": txs[:6]}
