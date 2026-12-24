"""Dépenses planifiées : anniversaires, vacances, assurance… Chaque paye met de côté ce qu'il faut pour que l'argent soit là le jour venu.

Rien n'est à tenir à jour. Ce qui est déjà de côté se recalcule à partir du dernier montant connu et des payes tombées depuis ;
une dépense dont la date est passée compte comme payée : si elle revient chaque année elle repart pour la suivante, sinon elle
quitte la liste. Sans jour de paye connu, la mise de côté se fait le premier du mois."""
from __future__ import annotations

import calendar
import datetime as dt
import math
import re
import secrets
from typing import Optional

from .accounts import _amount, _name
from .db import atomic
from .releves import norm

KEY, MAX = "prevues", 80
ICONS = (                                      # d'après le nom, dans les sept langues : rien à choisir
    ("gift", r"anniv|birthday|cumple|geburtstag|complean|aniversar|verjaardag|noel|christmas|navidad|weihnacht|natal|kerst|cadeau|gift|regalo|geschenk|presente|prenda|fete"),
    ("heart", r"valentin|mariage|wedding|boda|hochzeit|matrimonio|casamento|bruiloft|rencontre"),
    ("car", r"voiture|pneu|vidange|controle technique|\bcar\b|coche|\bauto\b|reifen|gomme|carro|banden|permis"),
    ("plane", r"vacance|voyage|holiday|\btrip\b|travel|vacacion|viaje|urlaub|reise|vacanz|viaggi|ferias|viage|vakantie|\breis\b|week.?end|\bski\b|sejour"),
    ("shield", r"assurance|mutuelle|insurance|seguro|versicherung|assicurazion|verzekering|sante|dentiste|lunettes"),
    ("receipt", r"impot|taxe|\btax|impuesto|steuer|tasse|imposto|belasting"),
    ("brief", r"ecole|etude|school|formation|escuela|schule|scuola|escola|rentree|inscription"),
    ("home", r"loyer|maison|demenag|meuble|travaux|\bhome\b|\bcasa\b|\bhaus\b|\bhuis\b"),
)


def idx(k: str) -> int:
    return int(k[:4]) * 12 + int(k[5:7]) - 1


def key(i: int) -> str:
    return f"{i // 12:04d}-{i % 12 + 1:02d}"


def pay_date(k: str, day: int) -> dt.date:
    y, m = int(k[:4]), int(k[5:7])
    return dt.date(y, m, min(day, calendar.monthrange(y, m)[1]))


def last_pay(on: dt.date, day: int) -> str:
    """Mois de la dernière paye tombée à cette date, ce jour compris."""
    k = on.strftime("%Y-%m")
    return k if pay_date(k, day) <= on else key(idx(k) - 1)


def shift(d: str, n: int = 1) -> str:
    y, m, j = int(d[:4]) + n, int(d[5:7]), int(d[8:10])
    return dt.date(y, m, min(j, calendar.monthrange(y, m)[1])).isoformat()


def upcoming(d: str, on: str) -> str:
    """Prochaine date anniversaire : une date saisie avec une année passée va droit à la bonne."""
    if d < on:
        n = max(1, int(on[:4]) - int(d[:4]))
        d = shift(d, n) if shift(d, n) >= on else shift(d, n + 1)
    return d


def part(o: dict, k: str, day: int) -> int:
    """Ce que la paye du mois k met de côté pour cette dépense."""
    rest = max(0.0, o["amount"] - o["saved"])
    n = idx(last_pay(dt.date.fromisoformat(o["date"]), day)) - idx(k) + 1
    return math.ceil(round(rest, 2) / max(1, n))


def share(o: dict, k: str, day: int) -> float:
    """La part de la paye du mois k, qu'elle soit à venir ou déjà comptée dans ce qui est de côté."""
    return o.get("put", 0.0) if o["since"] >= k else part(o, k, day)


def roll(o: dict, upto: str, day: int, on: str) -> Optional[dict]:
    """La dépense telle qu'elle est le jour `on`, payes jusqu'au mois `upto` comprises. None : elle est passée, il n'y a plus rien à prévoir."""
    o = dict(o)

    def passed(before: str) -> bool:
        while o["date"] < before:
            if not o.get("yearly"):
                return True
            o["saved"], o["date"] = round(max(0.0, o["saved"] - o["amount"]), 2), shift(o["date"])
        return False

    for i in range(idx(o["since"]) + 1, idx(upto) + 1):
        if passed(pay_date(key(i), day).isoformat()):
            return None
        o["put"] = min(part(o, key(i), day), round(max(0.0, o["amount"] - o["saved"]), 2))
        o["saved"], o["since"] = round(o["saved"] + o["put"], 2), key(i)
    return None if passed(on) else o


def icon_of(name: str) -> str:
    n = norm(name)
    return next((i for i, rx in ICONS if re.search(rx, n)), "cal")


class Planned:
    def __init__(self, db):
        self.db = db
        self.day = lambda: 1                    # jour de paye, donné par le plan du mois

    def _all(self) -> list[dict]:
        return self.db.kv_get(KEY, None) or []

    def rows(self, upto: Optional[str] = None, on: Optional[dt.date] = None, day: Optional[int] = None) -> list[dict]:
        """Les dépenses encore à venir au jour `on`, avec les payes jusqu'à `upto`."""
        day, on = day or self.day(), on or dt.date.today()
        l = (roll(o, upto or last_pay(on, day), day, on.isoformat()) for o in self._all())
        return sorted((o for o in l if o), key=lambda o: (o["date"], o["name"]))

    def list(self) -> dict:
        day, today = self.day(), dt.date.today()
        nxt, out = key(idx(last_pay(today, day)) + 1), []
        for o in self.rows(day=day):
            due = dt.date.fromisoformat(o["date"])
            out.append({**{k: o[k] for k in ("id", "name", "amount", "date", "yearly", "saved")}, "icon": icon_of(o["name"]),
                        "left": round(max(0.0, o["amount"] - o["saved"]), 2), "pct": round(min(100.0, o["saved"] / o["amount"] * 100), 1),
                        "days": (due - today).days, "part": part(o, nxt, day) if due >= pay_date(nxt, day) else 0})
        return {"items": out, "saved": round(sum(min(o["saved"], o["amount"]) for o in out), 2), "total": round(sum(o["amount"] for o in out), 2),
                "part": sum(o["part"] for o in out), "next": pay_date(nxt, day).isoformat()}

    def _body(self, body: dict, cur: Optional[dict] = None) -> dict:
        o = dict(cur or {})
        if "name" in body or not cur:
            o["name"] = _name(body.get("name"))
            if not o["name"]:
                raise ValueError("Donne un nom à la dépense.")
        if "amount" in body or not cur:
            o["amount"] = round(_amount(body.get("amount")), 2)
            if o["amount"] <= 0:
                raise ValueError("Le montant doit être positif.")
        if "yearly" in body or not cur:
            o["yearly"] = bool(body.get("yearly"))
        if "saved" in body or not cur:
            o["saved"] = round(_amount(body.get("saved") or 0), 2)
            if o["saved"] < 0:
                raise ValueError("Le montant doit être positif.")
            o["put"] = min(o.get("put", 0.0), o["saved"])
        if "date" in body or not cur:
            try:
                o["date"] = dt.date.fromisoformat(str(body.get("date") or "")).isoformat()
            except ValueError:
                raise ValueError("Date invalide.") from None
        today = dt.date.today().isoformat()
        if o["date"] < today:
            if not o["yearly"]:
                raise ValueError("Cette date est passée.")
            o["date"] = upcoming(o["date"], today)
        return o

    @atomic
    def freeze(self) -> None:
        """Pose les montants du jour : à faire avant de changer le jour de paye, sinon les payes passées seraient recomptées."""
        if self._all():
            self.db.kv_set(KEY, self.rows())

    @atomic
    def add(self, body: dict) -> dict:
        l = self.rows()
        if len(l) >= MAX:
            raise ValueError(f"{MAX} dépenses au plus.")
        l.append({"id": "p" + secrets.token_hex(4), **self._body(body), "since": last_pay(dt.date.today(), self.day())})
        self.db.kv_set(KEY, l)
        return self.list()

    @atomic
    def update(self, pid: str, body: dict) -> dict:
        l = self.rows()
        i = next((i for i, o in enumerate(l) if o["id"] == pid), None)
        if i is None:
            raise KeyError(pid)
        l[i] = self._body(body, l[i])
        self.db.kv_set(KEY, l)
        return self.list()

    @atomic
    def paid(self, pid: str, body: dict) -> dict:
        """C'est payé : une dépense annuelle repart pour l'an prochain avec ce qui reste de côté, une autre quitte la liste."""
        l = self.rows()
        o = next((o for o in l if o["id"] == pid), None)
        if o is None:
            raise KeyError(pid)
        v = o["amount"] if body.get("amount") in (None, "") else round(_amount(body["amount"]), 2)
        if v < 0:
            raise ValueError("Le montant doit être positif.")
        over = round(o["saved"] - v, 2)
        if o["yearly"]:
            o["date"], o["saved"] = shift(o["date"]), max(0.0, over)
        else:
            l.remove(o)
        self.db.kv_set(KEY, l)
        return {**self.list(), "over": over, "again": o["date"] if o["yearly"] else None}

    @atomic
    def delete(self, pid: str) -> dict:
        l = self.rows()
        if not any(o["id"] == pid for o in l):
            raise KeyError(pid)
        self.db.kv_set(KEY, [o for o in l if o["id"] != pid])
        return self.list()
