"""Ce qui revient chaque mois : abonnements et charges fixes, repérés dans les opérations, avec la date du prochain prélèvement et une
hausse éventuelle. Et le nom lisible d'une opération : « FACTURE CARTE DU 121226 PRLVNETFLIX CARTE 4974XXXXXXXX0000 » devient « Netflix »."""
from __future__ import annotations

import datetime as dt
import re
from typing import Optional

from .db import atomic
from .releves import norm

HEAD = re.compile(r"^(?:remb(?:ourst|oursement)?\.? (?:cb|carte)|avoir (?:cb|carte)|facture carte|paiement par carte|paiement cb|paiement|achat cb|achat|carte|cb|prlv sepa|prlv europeen|prlv|prelevement|prélèvement|card payment to|card payment|card purchase|"
                  r"direct debit|dd|kartenzahlung|lastschrift|sepa-lastschrift|compra tarjeta|compra|recibo|pagamento carta|pagamento|addebito|incasso|betaalautomaat)\s+", re.I)
CUT = (re.compile(r"^(?:du|le|on|am|del|vom)\s+(?:\d{6}|\d{2}[/.]\d{2}(?:[/.]\d{2,4})?)\s+", re.I), re.compile(r"\bcarte\s+(?:\d{4}x+\d{4}|n?°?\s*\*+\d+|\d{4,})\b", re.I),
       re.compile(r"\b\d{4}x{4,}\d{4}\b", re.I), re.compile(r"\b[A-Z]{3}\s+\d+[.,]\d+\s*[A-Z]{3}\b"), re.compile(r"\b\d{2}[/.]\d{2}(?:[/.]\d{2,4})?\b"), re.compile(r"\s+/.*$"),
       re.compile(r"\b(?:ref|réf|mandat|rum|ics|id)\b[ :.]*\S*\d\S*", re.I))
PROC = re.compile(r"^(?:uep|sumup|sq|zettle|izettle|paypal|stripe|payplug|lydia)\s*\*\s*", re.I)          # l'intermédiaire de paiement, pas le commerçant
MOVE = re.compile(r"^(?:vir|virement|transfer|transferencia|überweisung|ueberweisung|bonifico|transferência|overboeking)\b", re.I)
MOVE_HEAD = re.compile(MOVE.pattern + r"(?:\s+(?:sepa|inst|instantan[eé]|permanent|[eé]mis|europ[eé]en|vers|pour|to|an|para|naar)\b)*\s+", re.I)
DEBIT = re.compile(r"^(?:prlv|pr[eé]l[eè]vement|direct debit|dd|lastschrift|sepa-lastschrift|recibo|adeudo|addebito|incasso|d[eé]bito directo?)\b", re.I)       # un vrai prélèvement, et non un achat par carte
SMALL = {"sas", "sarl", "sa", "eu", "gmbh", "ltd", "inc", "bv", "srl", "spa", "fr", "com", "www", "carte", "france", "paris"}
LONG = 40                                      # au-delà, un nom d'opération est coupé au mot
GONE = 45                                      # jours sans prélèvement : l'abonnement est arrêté


def _clean(label: str) -> str:
    raw = " ".join(str(label or "").split())
    s = HEAD.sub("", raw)
    for rx in CUT:
        s = rx.sub(" ", s)
    s = " ".join(s.split()).strip(" -*·")
    return s or raw


def party(raw: str) -> tuple[str, str]:
    """Virement : qui est en face, et le motif. Trois écritures : « /MOTIF … /BEN … », « DE: … MOTIF: … », ou le nom à la suite."""
    raw, p = " ".join(str(raw or "").split()), {}
    if "/" in raw:
        for seg in re.split(r"\s/(?=[A-Za-z]{2,7}\b)", raw):
            m = re.match(r"([A-Za-z]{2,7})\s+(.*)", seg.strip())
            if m:
                p.setdefault(m.group(1).lower(), m.group(2).strip())
    if not {"ben", "de", "dest", "motif"} & set(p):
        p = {k.lower(): v for k, v in re.findall(r"\b(de|pour|dest|benef|motif|ref|date|id)\s*:\s*(.+?)(?=\s+(?:de|pour|dest|benef|motif|ref|date|id)\s*:|$)", raw, re.I)}
    who = p.get("ben") or p.get("de") or p.get("dest") or p.get("pour") or p.get("benef") or MOVE_HEAD.sub("", re.split(r"\s/(?=(?:motif|ref|date|id)\b)|\b(?:motif|ref|date|id)\s*:", raw, maxsplit=1, flags=re.I)[0])
    return re.sub(r"\s*-\s*-\s*", "-", who).strip(" -"), re.sub(r"\b[0-9A-F]{16,}\b", "", p.get("motif") or "").strip()


def _move(raw: str) -> str:
    """Virement écrit à la mode des banques : le nom et le motif suffisent."""
    who, why = party(raw)
    who = who.title()
    if re.fullmatch(r"\S{20,}|notprovided|non communiqu[eé]", why, re.I):
        why = ""
    flat = lambda x: re.sub(r"[^a-z]", "", norm(x))  # noqa: E731
    if who and flat(who) in flat(why):
        why = ""
    return " · ".join(x for x in (who, why[:1].upper() + why[1:].lower()) if x)


def nice(label: str) -> str:
    """Nom court d'une opération, pour l'afficher ; le libellé de la banque reste gardé tel quel."""
    raw = " ".join(str(label or "").split())
    if MOVE.match(raw) and "/" in raw:
        return _move(raw) or raw
    s = PROC.sub("", _clean(raw))
    if "*" in s and len(s.split("*")[0].strip()) >= 3:
        s = s.split("*")[0]
    s = re.sub(r"^www\.|\.(?:com|fr|eu|net|de|es|it|nl|pt|be|ch)\b", "", s.strip(), flags=re.I)
    s = re.sub(r"\bmc ?donald'?s?(?: s)?\b", "McDonald's", s, flags=re.I)
    w = [x for x in s.split() if not re.search(r"\d{2,}", x)]
    while len(w) > 1 and w[-1].lower().strip(".") in SMALL:
        w.pop()
    s = " ".join(w).strip(" -*·") or s
    s = " ".join(x if "'" in x or not x.isupper() or len(x) <= 3 and x.isalpha() and len(w) == 1 else x.capitalize() for x in s.split()) or raw
    return s if len(s) <= LONG else s[:LONG].rsplit(" ", 1)[0].rstrip(" -·,") + "…"


def merchant(label: str) -> str:
    """Clé stable d'un commerçant : deux premiers mots parlants, sans date ni numéro."""
    if MOVE.match(label):
        label = MOVE_HEAD.sub("", nice(label))
    w = [x for x in re.findall(r"[^\W\d_][^\W\d_&+.']{2,}", norm(PROC.sub("", _clean(label)))) if x not in SMALL]
    return " ".join(w[:2])


def recurring(txs: list[dict], spending: set, today: Optional[dt.date] = None) -> list[dict]:
    """Même commerçant, une fois par mois, montant stable : deux mois de suite pour un prélèvement, trois pour un paiement par carte
    (deux achats au même endroit ne font pas un abonnement). `spending` : catégories de dépense."""
    today, groups = today or dt.date.today(), {}
    since = (today - dt.timedelta(days=430)).isoformat()
    for t in txs:
        # un virement n'est une charge (loyer…) que s'il est classé en dépense : sinon c'est peut-être de l'épargne
        if t["amount"] < 0 and t["date"] >= since and (t.get("cat") in spending if t.get("cat") or MOVE.match(t["label"]) else True):
            k = merchant(t["label"])
            if k:
                groups.setdefault(k, []).append(t)
    out = []
    for k, rows in groups.items():
        rows.sort(key=lambda t: t["date"])
        by: dict = {}
        for t in rows:
            by.setdefault(t["date"][:7], t)
        ms = list(by.values())
        sure = all(DEBIT.match(t["label"]) or MOVE.match(t["label"]) for t in ms)
        if len(ms) < (2 if sure else 3) or len(rows) > len(ms) * 1.5:          # plusieurs fois par mois : un magasin, pas un abonnement
            continue
        days = [dt.date.fromisoformat(t["date"]) for t in ms]
        gaps = [(b - a).days for a, b in zip(days, days[1:])][-3:]
        if not all(24 <= g <= 38 for g in gaps) or (today - days[-1]).days > GONE:
            continue
        amt = [-t["amount"] for t in ms]
        old = sorted(amt[:-1])
        ref = old[len(old) // 2]
        if ref <= 0 or abs(amt[-2] - ref) / ref > .15 or abs(amt[-1] - ref) / ref > .35:
            continue
        up = round(amt[-1] - amt[-2], 2)
        out.append({"key": k, "name": nice(ms[-1]["label"]), "cat": ms[-1].get("cat"), "amount": round(amt[-1], 2), "last": ms[-1]["date"],
                    "next": (days[-1] + dt.timedelta(days=round(sum(gaps) / len(gaps)))).isoformat(), "since": ms[0]["date"][:7], "months": len(ms),
                    "up": up if up > .5 and up / amt[-2] > .02 else 0.0, "before": round(amt[-2], 2)})
    return sorted(out, key=lambda x: -x["amount"])


class Subs:
    """Les abonnements repérés, moins ceux que l'utilisateur a écartés."""

    def __init__(self, db, budget):
        self.db, self.bud = db, budget

    def rows(self, today: Optional[dt.date] = None) -> list[dict]:
        off = set(self.db.kv_get("subs_off", None) or [])
        return [x for x in recurring(self.bud._tx(), {c["id"] for c in self.bud.categories() if c["kind"] == "depense"}, today) if x["key"] not in off]

    def list(self) -> dict:
        l = self.rows()
        month = round(sum(x["amount"] for x in l), 2)
        return {"items": sorted(l, key=lambda x: x["next"]), "month": month, "year": round(month * 12, 2), "hidden": len(self.db.kv_get("subs_off", None) or [])}

    @atomic
    def hide(self, key: str) -> dict:
        off = self.db.kv_get("subs_off", None) or []
        if key not in {x["key"] for x in self.rows()}:
            raise KeyError(key)
        self.db.kv_set("subs_off", [*off, key][-200:])
        return self.list()

    def restore(self) -> dict:
        with self.db.lock:
            self.db.kv_set("subs_off", [])
        return self.list()
