"""Plan du mois : ce que la paye devient, dans l'ordre, et où virer ce qui n'est pas dépensé.

Tout se calcule seul : jour de paye et salaire repérés dans les revenus (sinon la dernière fiche de paye), dépenses moyennes des
derniers mois complets, soldes, dépenses planifiées, objectifs, plafonds des livrets du pays. Chacun peut fixer ses propres montants :
salaire, budget de vie, charges, coussin. Une ligne se coche d'elle-même quand le virement apparaît (solde, opération, versement ou
achat). Finanza ne fait aucun virement ni aucun ordre : c'est toi qui agis.

L'ordre : dépenses planifiées, coussin de sécurité, emprunts chers, objectifs datés, placements."""
from __future__ import annotations

import datetime as dt
import re
from itertools import islice
from typing import Iterator, Optional

from . import pays
from .accounts import _amount, _name
from .db import atomic
from .prevues import Planned, idx, key, last_pay, pay_date, roll, share
from .recurrents import Subs, nice

KEY, BASE = "plan", "plan_base"
CUSHION = 3                    # mois de dépenses à garder disponibles
COSTLY = 6.0                   # au-delà de ce taux (%), rembourser un emprunt rapporte plus que placer
OK_SHARE = 0.8                 # part du montant qui suffit pour considérer la ligne faite
STAY = 6                       # jours où la page reste sur la paye qui vient de tomber
BEFORE, AFTER = 3, 25          # jours autour de la paye où l'on cherche les virements
AHEAD = 12                     # payes à venir montrées
FUN = re.compile(r"plaisir|loisir|leisure|\bfun\b|ocio|freizeit|svago|tempo libero|lazer|vrije tijd|ontspanning", re.I)


def _prev(month: str, n: int) -> str:
    return key(idx(month) - n)


def _dec(v: float, n: int = 1) -> str:
    return f"{v:.{n}f}".replace(".", ",")


def _money(v: float) -> str:
    return f"§{v:.0f}§"                        # mis en forme par l'interface, dans la devise affichée


def _pos(v, empty=None):
    if v in (None, ""):
        return empty
    a = _amount(v)
    if a < 0:
        raise ValueError("Le montant doit être positif.")
    return round(a, 2)


def _month_of(v) -> str:
    m = str(v or "")[:7]
    if not re.fullmatch(r"20\d{2}-(0[1-9]|1[0-2])", m):
        raise ValueError("Mois invalide.")
    return m


def tried(body: dict) -> dict:
    """« Et si… » : les montants du plan essayés dans la projection, relus comme ceux qu'on enregistre."""
    out = {k: _pos(body[k]) for k in ("net", "living", "cushion", "amount") if body.get(k) not in (None, "")}
    if body.get("raises") is not None:
        out["raises"] = _raises(body["raises"])
    return out


def _raises(rows) -> list[dict]:
    return sorted([{"from": _month_of(r.get("from")), "net": _pos(r.get("net"), 0.0)} for r in rows or []][:12], key=lambda r: r["from"])


class Plan:
    def __init__(self, db, accounts, budget, goals, projection, payroll=None, planned: Optional[Planned] = None):
        self.db, self.acc, self.bud, self.goals, self.proj, self.pay = db, accounts, budget, goals, projection, payroll
        self.planned = planned or Planned(db)
        self.planned.day = self.day
        self.subs = Subs(db, budget)
        self.buys = None                       # plan d'achat, branché par api.py

    # --- réglages ----------------------------------------------------------------------------------
    def settings(self) -> dict:
        s = self.db.kv_get(KEY, None) or {}
        return {"cushion_months": int(s.get("cushion_months", CUSHION)), "cushion": s.get("cushion"), "first": bool(s.get("first")), "amount": s.get("amount"),
                "day": s.get("day"), "net": s.get("net"), "raises": s.get("raises") or [], "bonus": s.get("bonus"), "living": s.get("living"),
                "charges": s.get("charges") or [], "helper": s.get("helper") or "", "save": s.get("save"), "extra": s.get("extra") or [],
                "fun": s.get("fun") or "", "done": s.get("done") or {}}

    def save(self, body: dict) -> dict:
        self._store(body)
        return self.compute()

    @atomic
    def _store(self, body: dict) -> None:
        s = self.settings()
        if "cushion_months" in body:
            n = int(_amount(body["cushion_months"]))
            if not 0 <= n <= 24:
                raise ValueError("Entre 0 et 24 mois.")
            s["cushion_months"] = n
        for k in ("amount", "cushion", "net", "living", "save"):
            if k in body:
                s[k] = _pos(body[k])
        if "first" in body:
            s["first"] = bool(body["first"])
        if "helper" in body:
            s["helper"] = _name(body["helper"])
        if "fun" in body:
            s["fun"] = body["fun"] if any(c["id"] == body["fun"] for c in self.bud.categories()) else ""
        if "bonus" in body:
            b = body["bonus"] or {}
            a, m = _pos(b.get("amount"), 0.0), int(b.get("month") or 12)
            if not 1 <= m <= 12:
                raise ValueError("Mois invalide.")
            s["bonus"] = {"month": m, "amount": a} if a else None
        if "raises" in body:
            s["raises"] = _raises(body["raises"])
        if "charges" in body:
            l = [{"name": _name(c.get("name")), "amount": _pos(c.get("amount"), 0.0), "helped": bool(c.get("helped"))} for c in body["charges"] or []][:40]
            s["charges"] = [c for c in l if c["name"] and c["amount"]]
        if "extra" in body:
            l = [{"month": _month_of(x.get("month")), "name": _name(x.get("name")), "amount": _pos(x.get("amount"), 0.0)} for x in body["extra"] or []][-40:]
            s["extra"] = [x for x in l if x["name"] and x["amount"]]
        if "day" in body:
            d = None if body["day"] in (None, "") else int(_amount(body["day"]))
            if d is not None and not 1 <= d <= 31:
                raise ValueError("Un jour va de 1 à 31.")
            if d != s["day"]:
                self.planned.freeze()          # ce qui est déjà de côté ne se recompte pas avec un autre jour
            s["day"] = d
        self.db.kv_set(KEY, s)

    def tick(self, sid: str, on: bool) -> dict:
        with self.db.lock:
            s = self.settings()
            k = self._when(dt.date.today(), s, *self._ops())[0]
            cur = dict(s["done"].get(k) or {})
            cur[str(sid)[:60]] = bool(on)
            s["done"] = {m: v for m, v in s["done"].items() if m >= _prev(k, 12)}
            s["done"][k] = cur
            self.db.kv_set(KEY, s)
        return self.compute()

    # --- la paye -------------------------------------------------------------------------------------
    def _ops(self) -> tuple[list[dict], dict]:
        return self.bud._tx(), {c["id"]: c["kind"] for c in self.bud.categories()}

    @staticmethod
    def _incomes(txs: list[dict], kinds: dict) -> list[dict]:
        return [t for t in txs if t["amount"] > 0 and kinds.get(t.get("cat"), "revenu") == "revenu"]

    def _best(self, txs: list[dict], kinds: dict, today: dt.date) -> tuple[list[tuple], float]:
        """Le plus gros revenu de chacun des derniers mois (montant, jour), et le montant habituel : le milieu, une prime n'y change rien."""
        since, best = key(idx(today.strftime("%Y-%m")) - 6), {}
        for t in self._incomes(txs, kinds):
            m = t["date"][:7]
            if m >= since and t["amount"] > best.get(m, (0, 0))[0]:
                best[m] = (t["amount"], int(t["date"][8:10]))
        l = sorted(best.values())
        return l, l[len(l) // 2][0] if l else 0.0

    def pay_day(self, txs: list[dict], kinds: dict, today: Optional[dt.date] = None) -> Optional[int]:
        """Jour de paye : celui du plus gros revenu de chaque mois, s'il tombe toujours vers la même date."""
        best, usual = self._best(txs, kinds, today or dt.date.today())
        if len(best) < 3:
            return None
        days = [d for a, d in best if a >= usual * .5]
        if max(days) >= 25:
            days = [d + 31 if d <= 5 else d for d in days]           # versée le 30, ou le 2 quand le 30 tombe un dimanche
        days.sort()
        if len(days) < 3 or days[-1] - days[0] > 6:
            return None
        d = days[len(days) // 2]
        return d - 31 if d > 31 else d

    def day(self) -> int:
        s = self.settings()
        return s["day"] or self.pay_day(*self._ops()) or 1

    def _when(self, today: dt.date, s: dict, txs: list[dict], kinds: dict) -> tuple:
        """(mois de la paye montrée, jour de paye, sa date, arrivée ?, jour repéré). Sans jour connu : le mois en cours."""
        auto = self.pay_day(txs, kinds, today)
        day = s["day"] or auto
        if not day:
            return today.strftime("%Y-%m"), 1, today.replace(day=1), True, None
        lk, floor = last_pay(today, day), (s["net"] or self._best(txs, kinds, today)[1]) * .6
        for k in (key(idx(lk) + 1), lk):
            due = pay_date(k, day)
            a, b = (due - dt.timedelta(days=STAY)).isoformat(), (due + dt.timedelta(days=STAY)).isoformat()
            seen = [t["date"] for t in self._incomes(txs, kinds) if a <= t["date"] <= b and t["amount"] >= floor] if floor else []
            d = dt.date.fromisoformat(min(seen)) if seen else due
            if d <= today and (today - d).days <= STAY:
                return k, day, d, True, auto
        k = key(idx(lk) + 1)
        return k, day, pay_date(k, day), False, auto

    def averages(self, month: str) -> dict:
        """Revenus et dépenses moyens des 3 derniers mois complets qui ont des opérations."""
        rows = []
        for i in range(1, 7):
            h = self.bud.summary(_prev(month, i))
            if h["count"]:
                rows.append((h["income"], h["spent"]))
            if len(rows) == 3:
                break
        inc = [a for a, _ in rows if a > 0]
        out = [b for _, b in rows if b > 0]
        income = round(sum(inc) / len(inc), 2) if inc else None
        src = f"moyenne de {len(inc)} mois de budget" if inc else None
        if income is None and self.pay is not None:
            net = self.pay.last_net()
            if net:
                income, src = net, "dernière fiche de paye"
        return {"income": income, "income_source": src, "spent": round(sum(out) / len(out), 2) if out else None, "months": len(rows)}

    @staticmethod
    def _share(k: str, s: dict, av: dict, prov: float) -> Optional[dict]:
        """Le partage de la paye d'un mois : ce qui se garde pour vivre, ce qui part de côté. None si l'on ne sait pas encore."""
        net = s["net"] if s["net"] is not None else av["income"]
        for r in s["raises"]:
            if r["from"] <= k:
                net = r["net"]
        living = s["living"] if s["living"] is not None else av["spent"]
        if net is None or living is None:
            return None
        bonus = s["bonus"]["amount"] if s["bonus"] and s["bonus"]["month"] == int(k[5:7]) else 0.0
        helped = sum(c["amount"] for c in s["charges"] if c["helped"])                   # payé par un proche : part à l'épargne
        extra = sum(x["amount"] for x in s["extra"] if x["month"] == k)
        want = max(0.0, living - helped)
        keep = min(want, max(0.0, net + bonus - (s["save"] or 0) - helped - prov))
        return {"net": net, "bonus": bonus, "helped": helped, "extra": extra, "keep": round(keep, 2), "tight": keep < want - .5,
                "base": round(max(0.0, net + bonus - keep - prov - extra), 2)}

    @staticmethod
    def _to_cushion(left: float, missing: float, cushion: float, spent: float, first: bool) -> float:
        if missing <= 0 or left <= 0:
            return 0.0
        return min(left, missing if first or cushion < spent else min(missing, left * .5))         # moins d'un mois devant soi : priorité totale

    def _base(self, aid: str, before: Optional[str]) -> Optional[float]:
        """Solde avant la paye : le plan ne bouge pas au fil des virements qui la suivent."""
        pts = self.acc._bal().get(aid, [])
        old = [v for d, v in pts if before is None or d < before]
        return old[-1] if old else (pts[0][1] if pts else None)

    @staticmethod
    def _livrets(accs: list[dict], ps: dict) -> list[dict]:
        """Les livrets, le mieux payé d'abord, avec la place qu'il leur reste."""
        out = []
        for a in accs:
            if a["type"] != "livret":
                continue
            reg = next((r for r in ps["country"]["regulated"] if r["name"].lower() in a["name"].lower()), {})
            cap = reg.get("cap")
            out.append({**a, "rate": reg.get("rate", ps["rates"]["livret"]), "cap": cap, "room": max(0.0, cap - (a["base"] or 0)) if cap else None})
        return sorted(out, key=lambda x: -x["rate"])

    @staticmethod
    def _where(accs: list[dict], ps: dict) -> tuple[dict, bool]:
        """Où part ce qui reste à placer : la part de chaque compte, et si elle a été choisie (Projection) ou prise d'office."""
        inv = [a for a in accs if a["group"] == "placements"]
        for k in ("share", "monthly"):
            w = {a["id"]: (ps["accounts"].get(a["id"]) or {}).get(k) or 0 for a in inv}
            tot = sum(v for v in w.values() if v > 0)
            if tot > 0:
                return {i: v / tot for i, v in w.items() if v > 0}, True
        order = {"bourse": 0, "assurance_vie": 1, "retraite": 2}
        pick = sorted((a for a in inv if a["type"] in order), key=lambda a: (order[a["type"]], not re.search(r"\bpea\b", a["name"], re.I)))
        return ({pick[0]["id"]: 1.0} if pick else {}), False

    @staticmethod
    def _promised(before: list[dict], k: str, held: float) -> float:
        """Ce qui attend déjà les dépenses planifiées avant la paye k : ce n'est pas du coussin."""
        return min(held, sum(max(0.0, min(o["saved"], o["amount"]) - (o.get("put", 0.0) if o["since"] >= k else 0.0)) for o in before))

    # --- le plan -----------------------------------------------------------------------------------
    def compute(self, today: Optional[dt.date] = None) -> dict:
        today, s = today or dt.date.today(), self.settings()
        txs, kinds = self._ops()
        k, day, start, arrived, auto_day = self._when(today, s, txs, kinds)
        known = bool(s["day"] or auto_day)
        av = self.averages(today.strftime("%Y-%m"))
        spent = (s["living"] if s["living"] is not None else av["spent"]) or 0.0
        before = self.planned.rows(_prev(k, 1), min(start, today), day)                     # avant cette paye
        prov = float(sum(share(o, k, day) for o in self.planned.rows(_prev(k, 1), start, day)))
        m = self._share(k, s, av, prov)
        auto = round(m["base"] + prov, 2) if m else None
        capacity = s["amount"] if s["amount"] is not None else auto
        prov = min(prov, capacity or 0.0)
        accs = [{**a, "base": self._base(a["id"], start.isoformat() if arrived else None)} for a in self.acc.list()]
        ps = self.proj.settings()
        steps, warn = [], []
        left = capacity or 0.0

        def add(kind, sid, title, amount, why, account=None, link=""):
            nonlocal left
            amount = round(min(amount, left), 2)
            if amount < 1:
                return
            left = round(left - amount, 2)
            steps.append({"id": sid, "kind": kind, "title": title, "amount": amount, "why": why, "account": account, "link": link})

        # 1. dépenses planifiées et coussin de sécurité, ensemble sur le livret le mieux payé qui a encore de la place
        livrets = self._livrets(accs, ps)
        held = sum((a["base"] or 0) for a in livrets)
        reserve = self._promised(before, k, held)
        cushion = held - reserve
        target = s["cushion"] if s["cushion"] is not None else round(spent * s["cushion_months"], 2)
        todo = self._to_cushion(left - prov, target - cushion, cushion, spent, s["first"])
        if prov + todo >= 1:
            why = []
            if prov:
                why.append(f"{_money(prov)} pour tes dépenses planifiées." if todo else "Pour tes dépenses planifiées.")
            if todo:
                why.append(f"Ton coussin : {_money(cushion)} sur {_money(target)}." if s["cushion"] is not None else
                           f"Ton coussin couvre {_dec(cushion / spent)} mois de dépenses sur {s['cushion_months']} visés.")
            pot = prov + todo
            for a in livrets:
                put = pot if a["room"] is None else min(pot, a["room"])
                if put >= 1:
                    add("coussin", f"coussin-{a['id']}", f"Virer vers {a['name']}", put, " ".join(why), a["id"], "#/plan/planifiees" if prov and not todo else "")
                    pot -= put
            if not livrets:
                add("coussin", "coussin", "Mettre de côté sur un livret", pot, "Aucun livret dans tes comptes : il sert d'épargne de précaution.", None, "#/reglages/comptes")
        for a in livrets:
            if a["cap"] and (a["base"] or 0) >= a["cap"]:
                warn.append(f"{a['name']} est au plafond ({_money(a['cap'])}) : l'épargne va ailleurs.")
        # 2. emprunts chers (taux noté dans Projection)
        for a in accs:
            rate = (ps["accounts"].get(a["id"]) or {}).get("rate")
            if a["group"] == "dettes" and a["base"] and rate is not None and rate >= COSTLY:
                add("dette", f"dette-{a['id']}", f"Rembourser {a['name']} en avance", min(a["base"], left),
                    f"Son taux de {_dec(rate)} % dépasse ce qu'un placement rapporte en moyenne.", a["id"])
        # 3. objectifs datés, le plus proche d'abord
        dated = [g for g in self.goals.list() if not g["reached"] and g.get("date") and g.get("monthly_needed")]
        for g in sorted(dated, key=lambda g: g["date"]):
            aid = next(iter(g.get("accounts") or []), None)
            add("objectif", f"objectif-{g['id']}", g["name"], g["monthly_needed"], f"{_money(g['left'])} à réunir d'ici le {pays._fr(g['date'])}.", aid, "#/objectifs")
        # 4. le reste, investi : selon la répartition réglée dans Projection, sinon le premier placement
        parts, chosen = self._where(accs, ps)
        pot = left
        for a in accs:
            if parts.get(a["id"]):
                add("placement", f"placement-{a['id']}", f"Verser sur {a['name']}", pot * parts[a["id"]],
                    "Réparti comme tes versements réglés dans Projection." if chosen else "Le coussin et les objectifs sont servis : le reste travaille à long terme.", a["id"],
                    "#/analyse/plan" if a["type"] == "bourse" else "")
        if left >= 1:
            add("libre", "libre", "Reste à placer", left, "Compare les enveloppes de ton pays pour choisir où l'investir.", None, "#/impots")
        # les dépenses planifiées qui tombent avant la paye suivante
        due = []
        for o in self.planned.rows(k, start, day):
            if o["date"] <= (start + dt.timedelta(days=31)).isoformat():
                miss = round(max(0.0, o["amount"] - o["saved"]), 2)
                due.append({"id": f"prevue-{o['id']}", "kind": "prevue", "title": o["name"], "amount": o["amount"], "date": o["date"], "missing": miss if miss >= .5 else 0.0})
        # suivi automatique
        ticks, self._moves = s["done"].get(k) or {}, {None, ""} | {i for i, kind in kinds.items() if kind == "interne"}
        win = ((start - dt.timedelta(days=BEFORE if known else 0)).isoformat(), min(today, start + dt.timedelta(days=AFTER if known else 31)).isoformat())
        flows = self.db.kv_get("versements", None) or {}
        for x in steps + due:
            found = arrived and self._found(x, win, start.isoformat(), txs, flows)
            x["auto"] = found and x["id"] not in ticks
            x["done"] = ticks.get(x["id"], found)
        if m and m["tight"] and s["amount"] is None and prov:
            warn.append(f"Tes dépenses planifiées ramènent ton budget de vie à {_money(m['keep'])} ce mois-ci.")
        ahead, full = self._ahead(k, day, s, av, cushion, target, spent) if m and s["amount"] is None else ([], None)
        need = [n for n, v in (("revenus", s["net"] if s["net"] is not None else av["income"]), ("dépenses", s["living"] if s["living"] is not None else av["spent"])) if v is None] \
            if capacity is None else []
        fixed = [{"name": c["name"], "amount": c["amount"], "helped": c["helped"]} for c in s["charges"]] or \
            [{"name": x["name"], "amount": x["amount"], "helped": False} for x in self.subs.rows(today)]
        fun = self._fun(s, txs, today)
        return {"month": k, **av, "auto": auto, "amount": s["amount"], "capacity": capacity, "cushion": round(cushion, 2), "reserve": round(reserve, 2),
                "cushion_target": target, "cushion_months": s["cushion_months"], "steps": steps, "due": due, "ahead": ahead, "full": full, "fun": fun,
                "pay": {"known": known, "day": day if known else None, "auto_day": auto_day, "date": start.isoformat(), "days": (start - today).days, "arrived": arrived,
                        "net": m["net"] if m else None, "bonus": m["bonus"] if m else 0.0, "keep": m["keep"] if m and s["amount"] is None else None,
                        "extra": m["extra"] if m else 0.0, "helped": m["helped"] if m else 0.0},
                "split": self._split(m, s, prov, steps, fixed, fun, capacity) if m else [], "fixed": fixed, "settings": {a: b for a, b in s.items() if a != "done"},
                "done": round(sum(x["amount"] for x in steps if x["done"]), 2), "need": need, "warnings": warn}

    def _pays(self, k: str, day: int, s: dict, av: dict, cushion: float, target: float, spent: float, growth: float = 0.0) -> Iterator[dict]:
        """Les payes à venir, l'une après l'autre : ce qui se garde, ce qui part sur les livrets, ce qui reste à placer.
        `growth` : hausse de l'épargne, en % par an. `level` et `held` : le coussin et l'argent des dépenses planifiées, juste après la paye."""
        rows, i = self.planned._all(), 0
        while True:
            m = key(idx(k) + i)
            rows = [o for o in (roll(o, _prev(m, 1), day, pay_date(m, day).isoformat()) for o in rows) if o]
            prov = float(sum(share(o, m, day) for o in rows))
            x = self._share(m, s, av, prov)
            base = (x["base"] if s["amount"] is None else max(0.0, s["amount"] - prov)) * (1 + growth / 100) ** (i // 12)
            put = self._to_cushion(base, target - cushion, cushion, spent, s["first"])
            cushion += put
            yield {"month": m, "pay": round(x["net"] + x["bonus"], 2), "bonus": x["bonus"], "keep": x["keep"], "planned": prov, "cushion": round(put, 2),
                   "rest": round(base - put, 2), "tight": x["tight"], "level": cushion,
                   "held": sum(max(0.0, min(o["saved"], o["amount"]) - (o.get("put", 0.0) if o["since"] >= m else 0.0)) for o in rows) + prov}
            i += 1

    def _ahead(self, k: str, day: int, s: dict, av: dict, cushion: float, target: float, spent: float) -> tuple[list[dict], Optional[str]]:
        """Les prochaines payes, et le mois où le coussin est plein."""
        out = list(islice(self._pays(k, day, s, av, cushion, target, spent), AHEAD))
        full = next((x["month"] for x in out if target and x["level"] >= target - .5), None)
        return [{a: x[a] for a in ("month", "pay", "bonus", "keep", "planned", "cushion", "rest", "tight")} for x in out], full

    def flows(self, n: int, growth: float = 0.0, what: Optional[dict] = None, today: Optional[dt.date] = None) -> Optional[dict]:
        """Pour la projection : ce que les n prochaines payes versent sur les livrets et sur les placements. None tant que la paye
        ou les dépenses sont inconnues. `what` : des montants essayés à la place de ceux du plan (« Et si… »)."""
        today, s = today or dt.date.today(), {**self.settings(), **(what or {})}
        month = today.strftime("%Y-%m")
        if what and "net" in what:                                    # la paye essayée remplace celle d'aujourd'hui
            s["raises"] = [r for r in s["raises"] if r["from"] > month]
        k, day, start, arrived, _auto = self._when(today, s, *self._ops())
        av = self.averages(month)
        if self._share(k, s, av, 0.0) is None:
            return None
        k = key(idx(k) + 1) if arrived else k
        ps, accs = self.proj.settings(), [{**a, "base": a["balance"]} for a in self.acc.list()]
        spent = (s["living"] if s["living"] is not None else av["spent"]) or 0.0
        target = s["cushion"] if s["cushion"] is not None else round(spent * s["cushion_months"], 2)
        livrets = self._livrets(accs, ps)
        cash = sum((a["base"] or 0) for a in livrets)
        held = self._promised(self.planned.rows(_prev(k, 1), today, day), k, cash)
        rows, before, full = [], held, None
        for x in islice(self._pays(k, day, s, av, cash - held, target, spent, growth), max(0, n)):
            rows.append({"month": x["month"], "livrets": x["cushion"] + x["held"] - before, "rest": x["rest"]})      # la dépense payée quitte le livret
            before = x["held"]
            if full is None and target and cash - held < target - .5 <= x["level"]:
                full = x["month"]
        return {"rows": rows, "livrets": {a["id"]: a["cap"] for a in livrets}, "parts": self._where(accs, ps)[0], "target": target, "full": full,
                "net": self._share(month, s, av, 0.0)["net"], "living": spent, "amount": s["amount"], "raises": [r for r in s["raises"] if r["from"] > month]}

    def _fun(self, s: dict, txs: list[dict], today: dt.date) -> Optional[dict]:
        """Budget plaisir : la catégorie choisie, sinon celle des loisirs, si elle a un budget."""
        cats = [c for c in self.bud.categories() if c["kind"] == "depense" and c.get("budget")]
        c = next((c for c in cats if c["id"] == s["fun"]), None) or next((c for c in cats if FUN.search(c["name"])), None)
        if not c:
            return None
        fam = self.bud.family(c["id"])
        l = [t for t in txs if t.get("cat") in fam and t["date"].startswith(today.strftime("%Y-%m"))]
        spent = round(-sum(t["amount"] for t in l), 2)
        days = (pay_date(today.strftime("%Y-%m"), 31) - today).days + 1
        rest = round(c["budget"] - spent, 2)
        return {"id": c["id"], "name": c["name"], "budget": c["budget"], "spent": spent, "left": rest, "days": days, "per_day": round(max(0.0, rest) / days, 2),
                "items": [{"name": nice(t["label"]), "date": t["date"], "amount": t["amount"]} for t in l[:6]]}

    @staticmethod
    def _split(m: dict, s: dict, prov: float, steps: list[dict], fixed: list[dict], fun: Optional[dict], capacity: Optional[float]) -> list[dict]:
        """La paye, part par part, pour la barre de répartition."""
        keep = m["keep"] if s["amount"] is None else max(0.0, m["net"] + m["bonus"] - m["extra"] - (capacity or 0.0))
        due = min(keep, sum(c["amount"] for c in fixed if not c["helped"]))
        play = min(keep - due, fun["budget"]) if fun else 0.0
        by = {g: sum(x["amount"] for x in steps if x["kind"] == g) for g in ("coussin", "dette", "objectif", "placement", "libre")}
        rows = [("charges", due), ("quotidien", keep - due - play), ("plaisir", play), ("paye", m["extra"]), ("planifiees", prov), ("coussin", by["coussin"] - prov),
                ("dettes", by["dette"]), ("objectifs", by["objectif"]), ("placements", by["placement"]), ("reste", by["libre"])]
        return [{"id": i, "amount": round(v, 2)} for i, v in rows if v >= .5]

    # --- preuves ------------------------------------------------------------------------------------------
    def _found(self, x: dict, win: tuple, start: str, txs: list, flows: dict) -> bool:
        a, aid = x["amount"], x.get("account")
        near = lambda d: win[0] <= d <= win[1]                                              # noqa: E731
        if x["kind"] == "prevue":
            since = (dt.date.fromisoformat(x["date"]) - dt.timedelta(days=20)).isoformat()
            return any(since <= t["date"] and t["amount"] < 0 and abs(-t["amount"] - a) <= max(2.0, a * .05) for t in txs)
        if x["kind"] in ("coussin", "objectif") and aid:
            now, base = (self.acc._bal().get(aid) or [[None, None]])[-1][1], self._base(aid, start)
            if now is not None and base is not None and now - base >= a * OK_SHARE:
                return True
        if aid and sum(v for d, v in flows.get(aid, []) if near(d)) >= a * OK_SHARE:
            return True
        return any(near(t["date"]) and t["amount"] < 0 and t.get("account") != aid and t.get("cat") in self._moves and abs(-t["amount"] - a) <= max(1.0, a * 0.02) for t in txs)

    def _qty(self) -> dict:
        out: dict = {}
        for a in self.acc._list():
            for x in (a.get("auto") or {}).get("lines") or []:
                if x.get("kind") == "bourse" and x.get("qty"):
                    t = str(x.get("symbol") or "").upper()
                    out[t] = round(out.get(t, 0.0) + x["qty"], 8)
        return out

    @atomic
    def note(self, *_a) -> None:
        """Retient ce que l'on détient avant la prochaine paye : un achat se repère ensuite à la quantité qui augmente."""
        have = self._qty()
        if not have:
            return
        k, _d, _s, arrived, _auto = self._when(dt.date.today(), self.settings(), *self._ops())
        nxt, old = key(idx(k) + 1) if arrived else k, self.db.kv_get(BASE, None) or {}
        if old.get(nxt) != have:
            self.db.kv_set(BASE, {**{m: v for m, v in old.items() if m == k}, nxt: have})

    def orders(self) -> dict:
        """Les achats à passer avec la part du mois qui part en bourse, d'après le plan d'achat."""
        p = self.compute()
        accs = {a["id"]: a for a in self.acc.list() if a["type"] == "bourse"}
        amount = round(sum(x["amount"] for x in p["steps"] if x["kind"] == "placement" and x["account"] in accs), 2)
        if amount < 1 or self.buys is None:
            return {"orders": [], "note": None, "amount": amount}
        b = self.buys.state(amount)
        ticks, base, have = self.settings()["done"].get(p["month"]) or {}, (self.db.kv_get(BASE, None) or {}).get(p["month"]) or {}, self._qty()
        since = (dt.date.fromisoformat(p["pay"]["date"]) - dt.timedelta(days=BEFORE)).isoformat()
        trades = ((self.db.kv_get("ibkr_ops", None) or {}).get("trades") or {}).values()
        rows = []
        for o in b["orders"]:
            t, sid = o["ticker"].upper(), f"achat-{o['ticker']}"[:60]
            found = p["pay"]["arrived"] and (any(x.get("side") == "achat" and str(x.get("symbol") or "").upper() == t and str(x.get("date")) >= since for x in trades)
                                             or bool(base) and have.get(t, 0.0) > base.get(t, 0.0) + 1e-9)
            rows.append({"id": sid, "ticker": o["ticker"], "name": o["name"], "kind": o["kind"], "qty": o["qty"], "amount": o["amount"], "fee": o["fee"], "where": b["names"][o["where"]],
                         "why": o["why"][:2], "auto": found and sid not in ticks, "done": ticks.get(sid, found)})
        cto = b["transfers"]["cto"]
        return {"orders": rows, "note": b["note"], "amount": amount, "moves": [{"name": b["names"]["pea"], "amount": b["transfers"]["main"]}, {"name": b["names"]["cto"], "amount": cto}] if cto >= 1 else []}
