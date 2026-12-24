"""Budget : opérations importées depuis un relevé de banque, catégories et règles de classement.

- Import : releves.py lit le fichier (CSV, Excel, OFX, QIF) et reconnaît ses colonnes ; l'utilisateur peut les désigner lui-même,
  et son choix vaut pour les relevés suivants du même format. Une opération déjà importée n'est jamais ajoutée deux fois,
  et un import peut être annulé.
- Catégories : créées par l'utilisateur (une liste est proposée, rien n'est imposé). Type dépense, revenu ou mouvement
  interne (virement vers l'épargne : ni dépense ni revenu). Budget mensuel facultatif.
- Règles : « le libellé contient … » → catégorie. Appliquées à l'import et sur demande."""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import re
import secrets
import time
from collections import Counter
from typing import Callable, Optional

from .db import Database, atomic
from .recurrents import nice
from .releves import Unread, norm, parse_amount, parse_date, read_statement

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
MAX_FORMATS = 60                      # formats de relevé retenus
MAX_IMPORTS = 30                      # imports que l'on peut encore annuler


def _id(p: str) -> str:
    return p + secrets.token_hex(4)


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

    # --- relevés ---------------------------------------------------------------------------------
    def formats(self) -> dict:
        """Formats de relevé déjà importés : {signature: {at, cols}}. `cols` : les colonnes que l'utilisateur a désignées."""
        return self.db.kv_get("releve_formats", None) or {}

    def read(self, raw: bytes, cols: Optional[dict] = None) -> dict:
        known = {k: f["cols"] for k, f in self.formats().items() if f.get("cols")}
        country = (self.db.kv_get("profile", None) or {}).get("country") or "FR"
        return read_statement(raw, cols, country, known)

    @staticmethod
    def _cols(v) -> Optional[dict]:
        """Les colonnes demandées. Rien : celles déjà retenues pour ce format ; vide : reconnaissance automatique."""
        if v is None:
            return None
        if not isinstance(v, dict):
            raise ValueError("Colonnes invalides.")
        out = {k: v[k] for k in ("date", "label", "amount", "debit", "credit", "balance") if type(v.get(k)) is int and 0 <= v[k] < 200}
        if out and not ("date" in out and "label" in out and {"amount", "debit", "credit"} & set(out)):
            raise ValueError("Indique au moins la date, le libellé et le montant.")
        return {**out, "flip": True} if v.get("flip") is True else out

    def _open(self, body: dict) -> dict:
        try:
            raw = base64.b64decode(body.get("data") or "", validate=True)
        except Exception:                          # noqa: BLE001
            raise ValueError("Fichier illisible.")
        st = self.read(raw, self._cols(body.get("cols")))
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

    def _fit(self, rows: list[dict], account: str, src: str, fmt: str = "") -> list[dict]:
        """Range chaque ligne reçue : nouvelle, ou déjà là (`old` : l'opération d'avant). N'écrit rien.

        De la lecture la plus sûre à la plus souple :
        1. la référence donnée par la banque, puis l'empreinte (compte, date, montant, libellé) ;
        2. la même ligne, importée une fois sans compte et une fois avec ;
        3. la même opération venue d'ailleurs, relevé d'un côté et banque de l'autre : le libellé change, pas le montant,
           et la date bouge de trois jours au plus ;
        4. la même opération dans un relevé d'un autre format (`fmt`) : CSV un mois, OFX le suivant.
        Une opération d'avant ne sert qu'une fois : deux cafés identiques le même jour restent deux opérations.
        Celles saisies à la main ne sont jamais rapprochées : un paiement en espèces peut avoir le même montant."""
        txs, match = self._tx(), self._matcher()
        known = {k: t for t in txs for k in (t["h"], *t.get("alt", ()))}
        twice = {ref for ref, n in Counter(r.get("ref") for r in rows).items() if n > 1}
        out, seen, used = [], Counter(), set()
        for r in rows:
            key = (r["date"], r.get("fx") or r["amount"], norm(r["label"]))
            ref = r.get("ref")
            was = self._hash(account, {**r, "amount": r["was"]}, seen[key]) if "was" in r and "fx" not in r else None      # montant lu sans les frais, avant la 1.16
            out.append({"date": r["date"], "label": r["label"], "amount": r["amount"], "row": r, "h": self._hash(account, r, seen[key]), "k": seen[key], "was": was,
                        "rh": self._sum(f"{account}|#{ref}") if ref and ref not in twice else None,
                        "name": key[2], "cat": match(r["label"]), "old": None, "same": False})
            seen[key] += 1
        for field in ("rh", "h", "was"):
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
        if src != "bank":
            other = [t for t in read if (t.get("account") or "") == account and t.get("src") != "bank" and t.get("f") != fmt]
            self._pair(out, other, 0, least=1 if account else 2)   # même compte, même jour, même montant
            self._pair(out, other, NEAR, least=3)
        return out

    @staticmethod
    def _pair(out: list[dict], pool: list[dict], gap: int, sure: bool = False, least: int = 0) -> None:
        """Rapproche les lignes encore seules des opérations de `pool` : même montant, `gap` jours d'écart au plus, la date la
        plus proche d'abord. Sans certitude sur le compte (`sure`), il faut que la moitié des lignes de la période se retrouvent,
        et `least` au moins : les mêmes frais prélevés le même jour sur deux comptes ne suffisent pas."""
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
                          if gap or least or norm(t["label"]) == o["name"]]
        found.sort(key=lambda f: f[:3])
        got: dict[int, dict] = {}
        for _, i, tid, t in found:
            if i not in got and tid not in taken:
                got[i] = t
                taken.add(tid)
        if not sure:
            lo, hi = min(d for _, d in by), max(d for _, d in by)
            alone = sum(1 for o in out if o["old"] is None and lo <= day(o["date"]) <= hi)
            if len(got) < least or (len(got) if len(got) == 1 else 2 * len(got)) < alone:      # une seule retrouvée : il faut qu'elle soit la seule
                return
        for i, t in got.items():
            out[i]["old"] = t

    @atomic
    def _write(self, rows: list[dict], account: str, src: str, fmt: str = "", imp: str = "") -> dict:
        """Ajoute les nouvelles lignes ; les opérations retrouvées gardent leur libellé et leur catégorie, et retiennent
        l'empreinte de cette lecture : la prochaine les reconnaît d'emblée."""
        txs, fit = self._tx(), self._fit(rows, account, src, fmt)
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
                keep = {f: o["row"][f] for f in ("id", "cat", "manual", "note", "ia", "f", "imp") if f in o["row"]}      # opération déplacée d'un compte à l'autre
                new.append({"id": _id("t"), "h": h, "date": o["date"], "label": o["label"], "amount": o["amount"],
                            "account": account, "cat": o["cat"], "src": src, **({"alt": [o["rh"]]} if o["rh"] else {}),
                            **({"f": fmt} if fmt else {}), **({"imp": imp} if imp else {}), **keep})
                continue
            t = by_id[o["old"]["id"]]
            if account and not t.get("account"):
                t["account"], changed = account, True      # on sait maintenant de quel compte elle vient
            if o["same"] and src == "bank" and not t.get("src"):
                t["src"], changed = "bank", True
            if fmt and "f" not in t and t.get("src") != "bank":        # lue par une version d'avant, qui se trompait parfois de colonne
                t["f"], changed = fmt, True
                if not o["same"]:
                    t["label"], t["cat"] = o["label"], t.get("cat") or o["cat"]
                elif o["was"] and t["h"] == o["was"]:
                    t["amount"] = o["amount"]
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
        try:
            st = self._open(body)
        except Unread as e:                        # le tableau se lit, pas ses colonnes : à l'utilisateur de les montrer
            return {"choose": str(e), "head": e.head, "at": self._cols(body.get("cols")) or {}}
        rows = self._fit(st["rows"], account, "csv", st["sig"])
        new = [r for r in rows if r["old"] is None]
        return {"columns": st["columns"], "skipped": st["skipped"], "total": len(rows), "new": len(new),
                "dups": len(rows) - len(new), "from": min(r["date"] for r in rows), "to": max(r["date"] for r in rows),
                "categorized": sum(1 for r in new if r["cat"]), "balance": st["balance"], "format": st["format"], "accounts": st["accounts"],
                "head": st.get("head"), "at": st.get("at") or {}, "own": st.get("own", False), "flip": st.get("flip", False), "doubt": st.get("doubt", False),
                "sample": [{k: r[k] for k in ("date", "label", "amount", "cat")} for r in new[:8]]}

    def import_(self, body: dict) -> dict:
        st, cols = self._open(body), self._cols(body.get("cols"))
        name = re.sub(r"\s+", " ", str(body.get("name") or "")).strip()[:80]
        return {**self._insert(st, str(body.get("account") or ""), cols, name, body.get("auto") is True), "balance": st["balance"]}

    @atomic
    def _insert(self, st: dict, account: str, cols: Optional[dict], name: str, auto: bool) -> dict:
        imp = _id("i")
        r = self._write(st["rows"], account, "csv", st["sig"], imp)
        f = self.formats()
        cols = (f.get(st["sig"]) or {}).get("cols") if cols is None else cols
        f[st["sig"]] = {"at": int(time.time()), **({"cols": cols} if cols else {})}
        self.db.kv_set("releve_formats", dict(sorted(f.items(), key=lambda x: -x[1]["at"])[:MAX_FORMATS]))
        if r["added"]:
            log = [{"id": imp, "at": int(time.time()), "name": name, "account": account, "added": r["added"], "auto": auto}, *self.imports()]
            self.db.kv_set("releve_imports", log[:MAX_IMPORTS])
        return r

    def imports(self) -> list[dict]:
        return self.db.kv_get("releve_imports", None) or []

    @atomic
    def undo(self, iid: str) -> int:
        """Retire du budget les opérations ajoutées par cet import. Les fichiers et les soldes ne changent pas."""
        log = self.imports()
        if not any(i["id"] == iid for i in log):
            raise KeyError(iid)
        txs = self._tx()
        rest = [t for t in txs if t.get("imp") != iid]
        self.db.kv_set("tx", rest)
        self.db.kv_set("releve_imports", [i for i in log if i["id"] != iid])
        return len(txs) - len(rest)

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
            txs = [t for t in txs if nq in norm(t["label"]) or nq in norm(nice(t["label"]))]
        return {"items": [{**t, "name": nice(t["label"])} for t in txs[:limit]], "count": len(txs), "total": round(sum(t["amount"] for t in txs), 2)}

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
                "last": [{**t, "name": nice(t["label"])} for t in txs[:6]]}
