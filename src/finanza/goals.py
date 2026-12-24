"""Objectifs d'épargne : un montant à atteindre, une date facultative, des comptes reliés (ou un montant suivi à la main).

Pour chaque objectif, Finanza calcule ce qui est déjà là, ce qu'il reste, l'effort mensuel nécessaire pour tenir la
date, l'avance ou le retard par rapport à une progression régulière, et, d'après le rythme des 3 derniers mois,
la date probable d'arrivée."""
from __future__ import annotations

import datetime as dt
import secrets
from typing import Optional

from .accounts import Accounts, _amount, _name
from .db import Database, atomic

ICONS = ("target", "home", "compass", "sun", "shield", "wallet", "coins", "brief", "book", "pie")
MAX_GOALS = 40


def _months(a: dt.date, b: dt.date) -> float:
    return max(0.0, (b - a).days / 30.4375)


def _value_at(pts: list, day: str) -> Optional[float]:
    older = [v for d, v in pts if d <= day]
    return older[-1] if older else None


class Goals:
    def __init__(self, db: Database, accounts: Accounts):
        self.db, self.acc = db, accounts

    def _all(self) -> list[dict]:
        return self.db.kv_get("goals", None) or []

    def _current(self, g: dict, day: Optional[str] = None) -> Optional[float]:
        """Valeur des comptes reliés au jour donné (aujourd'hui par défaut), ou le montant noté à la main."""
        if not g.get("accounts"):
            return None if day is not None else float(g.get("saved") or 0.0)
        bal = self.acc._bal()
        accs = {a["id"]: a for a in self.acc._list()}
        total, seen = 0.0, False
        for aid in g["accounts"]:
            a = accs.get(aid)
            if not a:
                continue
            pts = bal.get(aid, [])
            v = pts[-1][1] if pts and day is None else _value_at(pts, day) if pts else None
            if v is not None:
                total += self.acc._sign(a) * v
                seen = True
        return round(total, 2) if seen else (0.0 if day is None else None)

    def _view(self, g: dict) -> dict:
        today = dt.date.today()
        cur = self._current(g)
        target = g["target"]
        left = round(max(0.0, target - cur), 2)
        pct = round(min(100.0, cur / target * 100), 1) if target > 0 else 0.0
        out = {**g, "current": cur, "left": left, "pct": pct, "reached": cur >= target,
               "monthly_needed": None, "months_left": None, "expected": None, "ahead": None, "pace": None, "eta": None}
        if g.get("date") and not out["reached"]:
            end = dt.date.fromisoformat(g["date"])
            ml = _months(today, end)
            out["months_left"] = round(ml, 1)
            out["monthly_needed"] = round(left / ml, 2) if ml >= 0.5 else left
            start_d = dt.date.fromisoformat(g["created"])
            total_m = _months(start_d, end)
            if total_m > 0:
                done = min(1.0, _months(start_d, today) / total_m)
                exp = g.get("start", 0.0) + (target - g.get("start", 0.0)) * done
                out["expected"] = round(exp, 2)
                out["ahead"] = round(cur - exp, 2)
        past = self._current(g, (today - dt.timedelta(days=91)).isoformat())     # rythme des 3 derniers mois
        if past is not None and g.get("accounts"):
            pace = round((cur - past) / 3, 2)
            out["pace"] = pace
            if not out["reached"] and pace > 0:
                out["eta"] = (today + dt.timedelta(days=int(left / pace * 30.4375))).isoformat()
        return out

    def list(self) -> list[dict]:
        return [self._view(g) for g in self._all()]

    def _body(self, body: dict, cur: Optional[dict] = None) -> dict:
        g = dict(cur or {})
        if "name" in body or not cur:
            n = _name(body.get("name"))
            if not n:
                raise ValueError("Donne un nom à l'objectif.")
            g["name"] = n
        if "target" in body or not cur:
            t = _amount(body.get("target"))
            if t <= 0:
                raise ValueError("Le montant à atteindre doit être positif.")
            g["target"] = round(t, 2)
        if "date" in body:
            d = str(body.get("date") or "")
            if d:
                try:
                    if dt.date.fromisoformat(d) <= dt.date.today():
                        raise ValueError("La date doit être dans le futur.")
                except ValueError as e:
                    raise ValueError(str(e) if "futur" in str(e) else "Date invalide.")
            g["date"] = d or None
        if "accounts" in body:
            ids = {a["id"] for a in self.acc._list()}
            g["accounts"] = [a for a in (body.get("accounts") or []) if a in ids][:20]
        if "saved" in body:
            g["saved"] = round(_amount(body.get("saved") or 0), 2)
        if "icon" in body:
            g["icon"] = body["icon"] if body["icon"] in ICONS else "target"
        return g

    @atomic
    def add(self, body: dict) -> list[dict]:
        goals = self._all()
        if len(goals) >= MAX_GOALS:
            raise ValueError(f"{MAX_GOALS} objectifs au plus.")
        g = {"id": "g" + secrets.token_hex(4), "icon": "target", "date": None, "accounts": [], "saved": 0.0,
             "created": dt.date.today().isoformat(), **self._body(body)}
        g["start"] = self._current(g)                       # point de départ de la progression régulière
        goals.append(g)
        self.db.kv_set("goals", goals)
        return self.list()

    @atomic
    def update(self, gid: str, body: dict) -> list[dict]:
        goals = self._all()
        for i, g in enumerate(goals):
            if g["id"] == gid:
                goals[i] = self._body(body, g)
                self.db.kv_set("goals", goals)
                return self.list()
        raise KeyError(gid)

    @atomic
    def delete(self, gid: str) -> list[dict]:
        goals = [g for g in self._all() if g["id"] != gid]
        if len(goals) == len(self._all()):
            raise KeyError(gid)
        self.db.kv_set("goals", goals)
        return self.list()

    @atomic
    def order(self, ids: list[str]) -> list[dict]:
        goals = self._all()
        pos = {g: i for i, g in enumerate(ids)}
        goals.sort(key=lambda g: pos.get(g["id"], 999))
        self.db.kv_set("goals", goals)
        return self.list()


class Todo:
    """À faire : une liste libre, cochée à la main."""
    MAX = 60

    def __init__(self, db: Database):
        self.db = db

    def list(self) -> dict:
        l = self.db.kv_get("afaire", None) or []
        return {"items": sorted(l, key=lambda x: bool(x.get("done"))), "done": sum(1 for x in l if x.get("done"))}

    @staticmethod
    def _text(v) -> str:
        s = " ".join(str(v or "").split())[:160]
        if not s:
            raise ValueError("Écris ce qu'il y a à faire.")
        return s

    @atomic
    def add(self, body: dict) -> dict:
        l = self.db.kv_get("afaire", None) or []
        if len(l) >= self.MAX:
            raise ValueError(f"{self.MAX} lignes au plus : supprime celles qui sont faites.")
        l.append({"id": "a" + secrets.token_hex(4), "text": self._text(body.get("text")), "note": " ".join(str(body.get("note") or "").split())[:200],
                  "done": dt.date.today().isoformat() if body.get("done") else None})
        self.db.kv_set("afaire", l)
        return self.list()

    @atomic
    def update(self, tid: str, body: dict) -> dict:
        l = self.db.kv_get("afaire", None) or []
        x = next((x for x in l if x["id"] == tid), None)
        if x is None:
            raise KeyError(tid)
        if "text" in body:
            x["text"] = self._text(body["text"])
        if "done" in body:
            x["done"] = dt.date.today().isoformat() if body["done"] else None
        self.db.kv_set("afaire", l)
        return self.list()

    @atomic
    def delete(self, tid: str) -> dict:
        l = self.db.kv_get("afaire", None) or []
        if all(x["id"] != tid for x in l):
            raise KeyError(tid)
        self.db.kv_set("afaire", [x for x in l if x["id"] != tid])
        return self.list()
