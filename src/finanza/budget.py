"""Budget : opérations importées depuis un relevé de banque, catégories et règles de classement.

- Import : releves.py lit le fichier (CSV, Excel, OFX, QIF) et reconnaît ses colonnes ; l'utilisateur peut les désigner lui-même,
  et son choix vaut pour les relevés suivants du même format. Une opération déjà importée n'est jamais ajoutée deux fois,
  et un import peut être annulé.
- Catégories : celles de l'utilisateur (une liste est proposée, rien n'est imposé). Type dépense, revenu ou mouvement
  interne (virement vers l'épargne : ni dépense ni revenu). Budget mensuel facultatif. Chacune peut en contenir de plus précises,
  ajoutées d'elles-mêmes quand une opération en a besoin (classement.py) : le groupe compte toujours l'ensemble.
- Classement : les règles de l'utilisateur d'abord, puis ce qu'il a déjà choisi pour ce commerçant, puis ce que dit le libellé.
  Une catégorie choisie à la main n'est jamais changée."""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import re
import secrets
import time
from collections import Counter
from typing import Callable, Optional

from .classement import GROUPS, ITEMS, find, flat, guess, home, own_name, owners, people, tag, topics, way_of
from .db import Database, atomic
from .recurrents import merchant, nice, party
from .releves import Unread, norm, parse_amount, parse_date, read_statement

KINDS = {"depense": "Dépense", "revenu": "Revenu", "interne": "Mouvement interne"}
SUGGESTED = (
    ("Logement", "depense", "home"), ("Courses", "depense", "cart"), ("Transports", "depense", "car"),
    ("Restaurants", "depense", "fork"), ("Loisirs", "depense", "ticket"), ("Santé", "depense", "heart"),
    ("Abonnements", "depense", "sync"), ("Shopping", "depense", "bag"), ("Impôts et taxes", "depense", "receipt"),
    ("Divers", "depense", "list"), ("Salaire", "revenu", "brief"), ("Autres revenus", "revenu", "coins"),
    ("Épargne", "interne", "target"), ("Virements internes", "interne", "sync"),
)
MAX_CATS = 200
MAX_TX = 50000
HABITS = 4000                         # opérations relues pour savoir où va d'habitude chaque commerçant
NEAR = 3                              # jours d'écart entre la date du relevé et celle donnée par la banque
MAX_FORMATS = 60                      # formats de relevé retenus
MAX_IMPORTS = 30                      # imports que l'on peut encore annuler


def _id(p: str) -> str:
    return p + secrets.token_hex(4)


def dress(cats: list[dict], only: Optional[dict] = None) -> list[dict]:
    """Retient ce que désigne chaque catégorie (`tag`) et lui donne l'icône qui va avec (`only` : à celle-ci seulement)."""
    base = {g: i for n, _, i in SUGGESTED for g, names in GROUPS.items() if norm(n) in names}
    for c in tag(cats):
        if only is None or c is only:
            c["icon"] = ITEMS[c["key"]].icon if c.get("key") else base.get(c.get("group")) or c.get("icon") or "list"
    return cats


def _firm(label: str) -> str:
    """L'entreprise qui verse, écrite d'un seul tenant : « A.B.C. SERVICES » et « ABC SERVICES » sont la même. Vide pour une personne."""
    who = flat(party(label)[0]) if way_of(flat(label)) == "vir" else ""
    return "" if people(who) else who.replace(" ", "")


class Budget:
    convert: Optional[Callable[[float, str, str], float]] = None          # taux de change, branché par api.py
    nets: Optional[Callable[[], list[tuple[str, float]]]] = None          # (mois, net payé) des fiches de paye, branché par api.py
    planned: Optional[Callable[[], list[str]]] = None                     # noms des dépenses planifiées, branché par api.py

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

    def more(self) -> list[dict]:
        """Le catalogue, moins ce que l'utilisateur a déjà. `parent` : le groupe où chacune ira."""
        cats = self.categories()
        return [{"id": f"k:{k}", "name": it.name, "kind": it.kind, "icon": it.icon, "parent": (home(cats, k) or {}).get("id")} for k, it in ITEMS.items() if not find(cats, k)]

    def family(self, cid: str) -> set:
        """Cette catégorie et celles qu'elle contient."""
        return {cid, *(c["id"] for c in self.categories() if c.get("parent") == cid)}

    @atomic
    def _ensure(self, key: str, asked: bool = False) -> Optional[str]:
        """L'identifiant d'une catégorie du catalogue, ajoutée à la liste si besoin sous le groupe où elle va. Celle que l'utilisateur
        a supprimée ne revient pas d'elle-même : son groupe la remplace. `asked` : c'est lui qui la demande."""
        cats, it = self.categories(), ITEMS[key]
        c, up, off = find(cats, key), home(cats, key), self.db.kv_get("cats_off", None) or []
        if c:
            return c["id"]
        if key in off and not asked:
            return up["id"] if up else None
        if not up:                                 # aucun groupe ne convient : celui d'une installation neuve
            n, k, i = next(s for s in SUGGESTED if norm(s[0]) in GROUPS[it.homes[0]])
            up = {"id": _id("c"), "name": n, "kind": k, "icon": i, "budget": None, "group": it.homes[0]}
            cats.append(up)
        if len(cats) >= MAX_CATS:
            return up["id"]
        c = {"id": _id("c"), "name": it.name, "kind": it.kind, "icon": it.icon, "budget": None, "key": key, "parent": up["id"]}
        self.db.kv_set("categories", [*cats, c])
        if key in off:
            self.db.kv_set("cats_off", [k for k in off if k != key])
        return c["id"]

    def _real(self, cat: Optional[str], asked: bool = False) -> Optional[str]:
        """« k:restaurant » (une catégorie du catalogue) devient un identifiant ; les autres ne changent pas."""
        if cat and cat.startswith("k:"):
            return self._ensure(cat[2:], asked) if cat[2:] in ITEMS else None
        return cat

    def _cat_body(self, body: dict, cur: Optional[dict] = None) -> dict:
        c = dict(cur or {})
        if "name" in body or not cur:
            name = re.sub(r"\s+", " ", str(body.get("name") or "")).strip()[:40]
            if not name:
                raise ValueError("Donne un nom à la catégorie.")
            if any(norm(x["name"]) == norm(name) and x["id"] != c.get("id") for x in self.categories()):
                raise ValueError("Cette catégorie existe déjà.")
            c["name"] = name
            known = tag([{"name": name, "kind": body.get("kind") or c.get("kind") or "depense"}])[0]
            if cur and {"key", "group"} & set(known) and not any(x["id"] != c["id"] and any(x.get(f) and x.get(f) == known.get(f) for f in ("key", "group")) for x in self.categories()):
                c = {**{k: v for k, v in c.items() if k not in ("key", "group")}, **{f: known[f] for f in ("key", "group") if f in known}}      # « Autres » devient « Restaurants »
        if "kind" in body or not cur:
            k = body.get("kind") or "depense"
            if k not in KINDS:
                raise ValueError("Type de catégorie inconnu.")
            c["kind"] = k
        if "parent" in body:
            up = next((x for x in self.categories() if x["id"] == body["parent"]), None) if body["parent"] else None
            if body["parent"] and (up is None or up.get("parent") or up["id"] == c.get("id")):
                raise ValueError("Choisis une autre catégorie.")
            if up and cur and len(self.family(c["id"])) > 1:
                raise ValueError("Cette catégorie en contient déjà d'autres.")
            c["parent"] = up["id"] if up else None
        if c.get("parent"):                        # du même type que son groupe
            c["kind"] = next((x["kind"] for x in self.categories() if x["id"] == c["parent"]), c["kind"])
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
        if str(body.get("key") or "") in ITEMS:       # une catégorie du catalogue, demandée telle quelle
            self._ensure(body["key"], asked=True)
            return self.categories()
        if len(cats) >= MAX_CATS:
            raise ValueError(f"{MAX_CATS} catégories au plus.")
        new = {"id": _id("c"), "icon": "list", "budget": None, **self._cat_body(body)}
        cats = dress([*cats, new], new)
        self.db.kv_set("categories", cats)
        self.db.kv_set("cats_off", [k for k in self.db.kv_get("cats_off", None) or [] if (home(cats, k) or {}).get("id") != new["id"]])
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
                for x in cats:
                    if x.get("parent") == cid:
                        x["kind"] = cats[i]["kind"]
                self.db.kv_set("categories", cats)
                return cats
        raise KeyError(cid)

    @atomic
    def cat_delete(self, cid: str) -> list[dict]:
        """Une catégorie détaillée rend ses opérations et ses règles à son groupe ; un groupe s'en va avec ce qu'il contient.
        Ce qui est supprimé ne revient pas tout seul."""
        was = self.categories()
        old = next((c for c in was if c["id"] == cid), None)
        if old is None:
            raise KeyError(cid)
        gone, to = self.family(cid), old.get("parent")
        cats = [c for c in was if c["id"] not in gone]
        self.db.kv_set("categories", cats)
        off = {c["key"] for c in was if c["id"] in gone and c.get("key")} | {k for k in ITEMS if (home(was, k) or {}).get("id") == cid}
        self.db.kv_set("cats_off", sorted(off | set(self.db.kv_get("cats_off", None) or [])))
        txs = self._tx()
        for t in txs:
            if t.get("cat") in gone:
                t["cat"] = to
        self.db.kv_set("tx", txs)
        self.db.kv_set("rules", [{**r, "cat": to} if r["cat"] in gone else r for r in self.rules() if to or r["cat"] not in gone])
        return cats

    # --- règles ----------------------------------------------------------------------------------
    def rules(self) -> list[dict]:
        return self.db.kv_get("rules", None) or []

    @atomic
    def rule_add(self, body: dict) -> dict:
        word = re.sub(r"\s+", " ", str(body.get("contains") or "")).strip()[:60]
        if len(norm(word)) < 2:
            raise ValueError("Indique un mot du libellé (2 lettres au moins).")
        cat = self._real(body.get("cat"), asked=True)
        if not any(c["id"] == cat for c in self.categories()):
            raise ValueError("Choisis une catégorie.")
        rules = [r for r in self.rules() if norm(r["contains"]) != norm(word)]
        rules.insert(0, {"id": _id("r"), "contains": word, "cat": cat})
        self.db.kv_set("rules", rules[:300])
        return {"rules": rules, "applied": self.apply_rules(word)}

    @atomic
    def rule_delete(self, rid: str) -> list[dict]:
        rules = [r for r in self.rules() if r["id"] != rid]
        if len(rules) == len(self.rules()):
            raise KeyError(rid)
        self.db.kv_set("rules", rules)
        return rules

    def _names(self, txs: list[dict]) -> set:
        """Noms des titulaires, pour reconnaître un virement vers soi-même : ceux que la banque donne, et celui du profil."""
        mine = own_name((self.db.kv_get("profile", None) or {}).get("name") or "")
        return owners(t["label"] for t in txs[:HABITS]) | ({mine} if mine else set())

    @staticmethod
    def _habits(txs: list[dict]) -> tuple[dict, dict]:
        """Où va d'habitude chaque commerçant : ce que l'utilisateur a choisi (s'il l'a fait pour la moitié de ses opérations au moins,
        une exception ne fait pas une règle), et ce qui a été classé tout seul. Dépenses et rentrées ne se mélangent pas."""
        hand, auto, n = {}, {}, Counter()
        for t in txs[:HABITS]:
            if t["h"].startswith("m") or not (m := merchant(t["label"])):          # saisie à la main : son libellé n'est pas celui d'une banque
                continue
            k = (m, t["amount"] < 0)
            n[k] += 1
            if t.get("cat"):
                (hand if t.get("manual") else auto).setdefault(k, []).append(t["cat"])
        return ({k: c[0] for k, c in hand.items() if 2 * c.count(c[0]) >= n[k]}, {k: Counter(c).most_common(1)[0][0] for k, c in auto.items()})

    @staticmethod
    def _employers(txs: list[dict], own: set, paid: Callable) -> dict:
        """Qui verse la paye, et combien d'habitude : le mot « salaire », le net d'une fiche de paye, ou un virement d'entreprise d'un montant
        voisin au moins trois mois différents. Ses autres versements, plus petits, sont des frais remboursés."""
        sure, seen = {}, {}
        for t in txs[:HABITS]:
            if t["amount"] <= 0 or not (f := _firm(t["label"])):
                continue
            key = guess(t["label"], t["amount"], own, paid(t["date"], t["amount"]))
            if key in (None, "salaire"):
                (sure if key else seen).setdefault(f, []).append((t["date"][:7], t["amount"]))
        for f, l in seen.items():
            big = sorted(a for _, a in l)
            mid = big[len(big) // 2]
            if f not in sure and mid >= 500 and len({m for m, a in l if .7 * mid <= a <= 1.3 * mid}) >= 3:
                sure[f] = [(m, a) for m, a in l if a >= .7 * mid]
        return {f: sorted(a for _, a in l)[len(l) // 2] for f, l in sure.items()}

    def _matcher(self, habits: bool = True):
        """Opération → catégorie : un identifiant, ou « k:restaurant » si elle n'est pas encore dans la liste. Tout est lu une seule
        fois : un relevé de 5 000 lignes se classe d'un coup. `habits` : sans certitude, suivre ce qui a déjà été fait."""
        cats, txs = self.categories(), self._tx()
        if not cats:
            return lambda *_: None
        kinds, off = {c["id"]: c["kind"] for c in cats}, set(self.db.kv_get("cats_off", None) or [])
        mine = {c["id"] for c in tag([dict(c) for c in cats]) if not (c.get("key") or c.get("group") or c.get("parent"))}      # inventées par l'utilisateur : rien dans le libellé ne les désigne
        plans = topics(self.planned()) if self.planned else set()
        rules = [(norm(r["contains"]), flat(r["contains"]), r["cat"]) for r in self.rules() if r["cat"] in kinds]          # la règle la plus récente l'emporte
        own, nets, (hand, auto), spots = self._names(txs), self.nets() if self.nets else [], self._habits(txs), {}

        def spot(key: str) -> tuple:
            """La catégorie de l'utilisateur, et le groupe où elle se trouve."""
            if key not in spots:
                c, up = find(cats, key), home(cats, key)
                there = (up or {}).get("id")
                spots[key] = (c["id"], c.get("parent") or c["id"]) if c else (there if key in off else f"k:{key}", there)
            return spots[key]

        def paid(day: str, amount: float) -> bool:
            """Le net d'une fiche de paye, versé entre le 20 de son mois et le 15 du suivant."""
            return any(abs(amount - v) < .02 and f"{m}-20" <= day <= (dt.date.fromisoformat(f"{m}-28") + dt.timedelta(days=18)).isoformat() for m, v in nets)

        bosses = self._employers(txs, own, paid) if any(c.get("key") == "salaire" for c in cats) or nets else {}

        def match(label: str, amount: float, day: str = "", now: Optional[str] = None) -> Optional[str]:
            n, s = norm(label), flat(label)
            key = guess(label, amount, own, bool(nets and amount > 0 and paid(day, amount)), plans)
            if key is None and amount > 0 and bosses and (usual := bosses.get(_firm(label))):
                key = "salaire" if amount >= usual * .5 else "fraispro"
            fine, group = spot(key) if key else (None, None)
            wrong = "revenu" if amount < 0 else "depense" if way_of(s) == "vir" else ""       # une dépense n'est pas un revenu, un virement reçu pas une dépense
            rule = next((c for w, f, c in rules if (w in n or f and f in s) and kinds[c] != wrong), None)
            if rule:
                return fine if group == rule else rule                        # la règle dit le groupe, le libellé la catégorie précise
            if now in mine:
                return now
            k = (merchant(label), amount < 0)
            return hand.get(k) or fine or (auto.get(k) if habits else None)
        return match

    def unknown(self) -> list[dict]:
        """Les dépenses que rien n'a su reconnaître : sans catégorie, ou restées dans « Divers » (ou « Autres ») sans que l'utilisateur
        l'ait voulu, ni à la main ni par une règle."""
        rest, match = {c["id"] for c in self.categories() if c.get("group") == "divers" and not c.get("parent")}, self._matcher(habits=False)
        return [t for t in self._tx() if t["amount"] < 0 and not t.get("manual") and (not t.get("cat") or t["cat"] in rest and not match(t["label"], t["amount"], t["date"]))]

    @atomic
    def apply_rules(self, word: str = "", fresh: bool = False) -> int:
        """Reclasse les opérations, sauf celles classées à la main : toutes, ou celles dont le libellé contient `word`. Sans certitude,
        une opération garde sa catégorie. `fresh` : sans tenir compte des classements d'avant."""
        txs, n, match, w = self._tx(), 0, self._matcher(habits=not fresh), norm(word)
        for t in txs:
            if t.get("manual") or w and w not in norm(t["label"]):
                continue
            c = self._real(match(t["label"], t["amount"], t["date"], t.get("cat")))
            if c and c != t.get("cat"):
                t["cat"], n = c, n + 1
                t.pop("ia", None)
        n += self._pockets(txs, txs)
        self.db.kv_set("tx", txs)
        return n

    def _pockets(self, txs: list[dict], new: list[dict]) -> int:
        """Un virement parti d'un compte et arrivé sur un autre, même montant et même nom à trois jours près : l'argent a seulement
        changé de poche. Ni une dépense ni un revenu, même quand la banque ne le dit pas."""
        if len({t["account"] for t in txs if t.get("account")}) < 2:
            return 0
        kinds, day = {c["id"]: c["kind"] for c in self.categories()}, lambda t: dt.date.fromisoformat(t["date"]).toordinal()
        by, n = {}, 0
        for t in txs:
            if t.get("account") and not t.get("manual") and way_of(flat(t["label"])) == "vir":
                by.setdefault(t["amount"], []).append(t)
        for t in new:
            if t not in by.get(t["amount"], ()) or kinds.get(t.get("cat")) == "interne":
                continue
            who = own_name(party(t["label"])[0])
            o = next((o for o in by.get(-t["amount"], ()) if o["account"] != t["account"] and abs(day(o) - day(t)) <= NEAR and who and own_name(party(o["label"])[0]) == who), None)
            if o and (cat := self._ensure("transfert")):
                kinds[cat] = "interne"
                for x in (t, o):
                    n += x.get("cat") != cat
                    x["cat"] = cat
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

    def _fit(self, rows: list[dict], account: str, src: str, fmt: str = "", twin: bool = False) -> list[dict]:
        """Range chaque ligne reçue : nouvelle, ou déjà là (`old` : l'opération d'avant). N'écrit rien.

        De la lecture la plus sûre à la plus souple :
        1. la référence donnée par la banque, puis l'empreinte (compte, date, montant, libellé) ;
        2. la même ligne, importée une fois sans compte et une fois avec ;
        3. la même opération venue d'ailleurs, relevé d'un côté et banque de l'autre : le libellé change, pas le montant,
           et la date bouge de trois jours au plus ;
        4. la même opération dans un relevé d'un autre format (`fmt`) : CSV un mois, OFX le suivant.
        Une opération d'avant ne sert qu'une fois : deux cafés identiques le même jour restent deux opérations.
        `twin` : ces lignes viennent d'un compte qui se révèle être celui-ci ; tout ce qu'il contient peut donc les reconnaître.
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
                        "name": key[2], "cat": match(r["label"], r["amount"], r["date"]), "old": None, "same": False})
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
            other = (lambda t: twin or t.get("src") != "bank") if src == "bank" else (lambda t: t.get("src") == "bank")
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
    def _write(self, rows: list[dict], account: str, src: str, fmt: str = "", imp: str = "", twin: bool = False) -> dict:
        """Ajoute les nouvelles lignes ; les opérations retrouvées gardent leur libellé et leur catégorie, et retiennent
        l'empreinte de cette lecture : la prochaine les reconnaît d'emblée."""
        txs, fit = self._tx(), self._fit(rows, account, src, fmt, twin)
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
                keep = {f: o["row"][f] for f in ("id", "cat", "manual", "note", "ia", "f", "imp") if o["row"].get(f)}      # opération déplacée d'un compte à l'autre
                new.append({"id": _id("t"), "h": h, "date": o["date"], "label": o["label"], "amount": o["amount"],
                            "account": account, "cat": keep.get("cat") or self._real(o["cat"]), "src": src, **({"alt": [o["rh"]]} if o["rh"] else {}),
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
                    t["label"], t["cat"] = o["label"], t.get("cat") or self._real(o["cat"])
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
            self._pockets(txs, new)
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

    def alike(self, a: str, b: str) -> bool:
        """Les mêmes opérations sur ces deux comptes, à trois jours près ? Il en faut dix au moins, et quatre sur cinq."""
        day, by = lambda t: dt.date.fromisoformat(t["date"]).toordinal(), {}
        for t in self._tx():
            if t.get("account") == b:
                by.setdefault(t["amount"], []).append(day(t))
        if not by:
            return False
        lo, hi = min(min(d) for d in by.values()), max(max(d) for d in by.values())
        mine = [(t["amount"], day(t)) for t in self._tx() if t.get("account") == a and lo <= day(t) <= hi]
        return len(mine) >= 10 and sum(any(abs(d - x) <= NEAR for x in by.get(m, ())) for m, d in mine) >= .8 * len(mine)

    @atomic
    def move(self, frm: str, to: str) -> int:
        """Deux comptes n'en font qu'un : les opérations du premier passent sur le second, sans doublon."""
        txs = self._tx()
        rows = sorted((t for t in txs if t.get("account") == frm), key=lambda t: (t["date"], t["amount"], t["label"]))
        self.db.kv_set("tx", [t for t in txs if t.get("account") != frm])
        return self._write(rows, to, "bank", twin=True)["added"]

    @atomic
    def add(self, body: dict) -> dict:
        d = parse_date(str(body.get("date") or "")) or dt.date.today().isoformat()
        amt = parse_amount(body.get("amount"))
        label = re.sub(r"\s+", " ", str(body.get("label") or "")).strip()[:140]
        if amt is None or not label:
            raise ValueError("Indique un libellé et un montant.")
        cat = self._real(body.get("cat"), asked=True)
        if cat and cat not in [c["id"] for c in self.categories()]:
            raise ValueError("Catégorie inconnue.")
        t = {"id": _id("t"), "h": _id("m"), "date": d, "label": label, "amount": round(amt, 2),
             "account": str(body.get("account") or ""), "cat": cat or self._real(self._matcher()(label, amt, d)), "manual": bool(cat)}
        txs = self._tx()
        txs.append(t)
        txs.sort(key=lambda x: x["date"], reverse=True)
        self.db.kv_set("tx", txs)
        return t

    @atomic
    def update(self, tid: str, body: dict) -> dict:
        """Change une opération. `like` : combien d'autres du même commerçant sont classées ailleurs ; `all` les classe pareil."""
        txs, like = self._tx(), []
        for t in txs:
            if t["id"] == tid:
                if "cat" in body:
                    c = self._real(body["cat"] or None, asked=True)
                    if c and not any(x["id"] == c for x in self.categories()):
                        raise ValueError("Catégorie inconnue.")
                    m = merchant(t["label"])
                    like = [x for x in txs if c and m and x is not t and x.get("cat") != c and (x["amount"] < 0) == (t["amount"] < 0) and merchant(x["label"]) == m]
                    for x in (t, *(like if body.get("all") else ())):
                        x["cat"], x["manual"] = c, bool(c)
                        x.pop("ia", None)
                if "note" in body:
                    t["note"] = str(body["note"] or "")[:200]
                self.db.kv_set("tx", txs)
                return {**t, "like": len(like)}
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
            fam = self.family(cat)
            txs = [t for t in txs if t.get("cat") in fam]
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

        def split(which: str) -> list[dict]:
            """Les groupes du plus gros au plus petit, chacun avec le détail de ce qu'il contient ; ceux qui ont un budget sont toujours là."""
            by, sign = {c["id"]: 0.0 for c in cats.values() if c["kind"] == which == "depense" and c.get("budget")}, -1 if which == "depense" else 1
            for t in txs:
                if t["date"].startswith(month) and kind(t) == which:
                    k = t["cat"] if t.get("cat") in cats else ""
                    by[k] = by.get(k, 0.0) + sign * t["amount"]
            groups: dict[str, dict] = {}
            for k, v in by.items():
                c = cats.get(k) or {}
                up = cats.get(c.get("parent")) or c
                g = groups.setdefault(up.get("id") or "none", {"id": up.get("id") or "none", "name": up.get("name") or "Sans catégorie", "icon": up.get("icon", "list"),
                                                               "spent": 0.0, "budget": up.get("budget"), "subs": []})
                g["spent"] += v
                if up is not c:
                    g["subs"].append({"id": k, "name": c["name"], "icon": c.get("icon", "list"), "spent": round(v, 2), "budget": c.get("budget")})
            for g in groups.values():
                g["spent"] = round(g["spent"], 2)
                g["subs"].sort(key=lambda x: -x["spent"])
            return sorted(groups.values(), key=lambda g: -g["spent"])

        inc, out = totals(month)
        rows = split("depense")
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
        planned = [x for r in rows for x in ([r] if r["budget"] else r["subs"]) if x["budget"]]      # le budget d'un groupe comprend ceux de son détail
        budget_total, budget_spent = sum(x["budget"] for x in planned), sum(x["spent"] for x in planned)
        return {"month": month, "income": inc, "spent": out, "left": round(inc - out, 2), "expected": usual if waiting else None, "budget": budget_total or None, "budget_spent": round(budget_spent, 2),
                "by_cat": rows, "by_income": split("revenu"), "history": hist, "uncategorized": sum(1 for t in txs if t["date"].startswith(month) and not t.get("cat")),
                "count": sum(1 for t in txs if t["date"].startswith(month)), "has_data": bool(txs),
                "last": [{**t, "name": nice(t["label"])} for t in txs[:6]]}
