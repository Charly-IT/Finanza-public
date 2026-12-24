"""Plan du mois : combien mettre de côté ce mois-ci et où, d'après tes vrais chiffres.

Tout se calcule seul : revenus et dépenses moyens des derniers mois complets (budget, sinon dernière fiche de paye),
soldes du début du mois, objectifs, plafonds des livrets du pays. Une ligne se coche d'elle-même quand le virement
apparaît (solde, opération ou versement noté). Finanza ne fait aucun virement : c'est toi qui agis."""
from __future__ import annotations

import datetime as dt
from typing import Optional

from . import pays
from .accounts import _amount
from .db import atomic

KEY = "plan"
CUSHION = 3                    # mois de dépenses à garder disponibles
COSTLY = 6.0                   # au-delà de ce taux (%), rembourser un emprunt rapporte plus que placer
OK_SHARE = 0.8                 # part du montant qui suffit pour considérer la ligne faite


def _prev(month: str, n: int) -> str:
    y, m = map(int, month.split("-"))
    k = y * 12 + m - 1 - n
    return f"{k // 12:04d}-{k % 12 + 1:02d}"


def _dec(v: float, n: int = 1) -> str:
    return f"{v:.{n}f}".replace(".", ",")


class Plan:
    def __init__(self, db, accounts, budget, goals, projection, payroll=None):
        self.db, self.acc, self.bud, self.goals, self.proj, self.pay = db, accounts, budget, goals, projection, payroll

    def settings(self) -> dict:
        s = self.db.kv_get(KEY, None) or {}
        return {"cushion_months": int(s.get("cushion_months", CUSHION)), "amount": s.get("amount"), "done": s.get("done") or {}}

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
        if "amount" in body:
            a = body["amount"]
            s["amount"] = None if a in (None, "") else _amount(a)
            if s["amount"] is not None and s["amount"] < 0:
                raise ValueError("Le montant doit être positif.")
        self.db.kv_set(KEY, s)

    def tick(self, sid: str, on: bool) -> dict:
        month = dt.date.today().strftime("%Y-%m")
        with self.db.lock:
            s = self.settings()
            cur = dict(s["done"].get(month) or {})
            cur[str(sid)[:60]] = bool(on)
            s["done"] = {k: v for k, v in s["done"].items() if k >= _prev(month, 12)}
            s["done"][month] = cur
            self.db.kv_set(KEY, s)
        return self.compute()

    # --- chiffres de départ ---------------------------------------------------------------------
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

    def _base(self, aid: str, first: str) -> Optional[float]:
        """Solde au début du mois : le plan ne bouge pas au fil des virements du mois."""
        pts = self.acc._bal().get(aid, [])
        before = [v for d, v in pts if d < first]
        return before[-1] if before else (pts[0][1] if pts else None)

    def _found(self, step: dict, month: str, txs: list, flows: dict) -> bool:
        a, aid = step["amount"], step.get("account")
        if step["kind"] in ("coussin", "objectif") and aid:
            now = (self.acc._bal().get(aid) or [[None, None]])[-1][1]
            base = self._base(aid, month + "-01")
            if now is not None and base is not None and now - base >= a * OK_SHARE:
                return True
        if aid and sum(v for d, v in flows.get(aid, []) if d.startswith(month)) >= a * OK_SHARE:
            return True
        return any(t["date"].startswith(month) and t["amount"] < 0 and t.get("cat") in self._moves
                   and abs(-t["amount"] - a) <= max(1.0, a * 0.02) for t in txs)

    # --- le plan -----------------------------------------------------------------------------------
    def compute(self) -> dict:
        s = self.settings()
        month = dt.date.today().strftime("%Y-%m")
        first = month + "-01"
        av = self.averages(month)
        spent = av["spent"] or 0.0
        auto = round(max(0.0, av["income"] - spent), 2) if av["income"] is not None and av["spent"] is not None else None
        capacity = s["amount"] if s["amount"] is not None else auto
        accs = [{**a, "base": self._base(a["id"], first)} for a in self.acc.list()]
        ps = self.proj.settings()
        money = lambda v: f"§{v:.0f}§"  # noqa: E731  mis en forme par l'interface, dans la devise affichée
        steps, warn = [], []
        left = capacity or 0.0

        def add(kind, sid, title, amount, why, account=None, link=""):
            nonlocal left
            amount = round(min(amount, left), 2)
            if amount < 1:
                return
            left = round(left - amount, 2)
            steps.append({"id": sid, "kind": kind, "title": title, "amount": amount, "why": why, "account": account, "link": link})

        # 1. coussin de sécurité, sur le livret le mieux payé qui a encore de la place
        regs = ps["country"]["regulated"]
        livrets = []
        for a in accs:
            if a["type"] != "livret":
                continue
            reg = next((r for r in regs if r["name"].lower() in a["name"].lower()), {})
            cap = reg.get("cap")
            livrets.append({**a, "rate": reg.get("rate", ps["rates"]["livret"]), "cap": cap,
                            "room": max(0.0, cap - (a["base"] or 0)) if cap else None})
        cushion = sum((a["base"] or 0) for a in livrets)
        target = round(spent * s["cushion_months"], 2)
        missing = max(0.0, target - cushion)
        if missing > 0 and left > 0:
            todo = min(left, missing if cushion < spent else min(missing, left * 0.5))       # moins d'un mois devant soi : priorité totale
            why = f"Ton coussin couvre {_dec(cushion / spent)} mois de dépenses sur {s['cushion_months']} visés."
            for a in sorted(livrets, key=lambda x: -x["rate"]):
                part = todo if a["room"] is None else min(todo, a["room"])
                if part >= 1:
                    add("coussin", f"coussin-{a['id']}", f"Virer vers {a['name']}", part, why, a["id"])
                    todo -= part
            if not livrets:
                add("coussin", "coussin", "Mettre de côté sur un livret", todo, "Aucun livret dans tes comptes : il sert d'épargne de précaution.", None, "#/reglages/comptes")
        for a in livrets:
            if a["cap"] and (a["base"] or 0) >= a["cap"]:
                warn.append(f"{a['name']} est au plafond ({money(a['cap'])}) : l'épargne va ailleurs.")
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
            add("objectif", f"objectif-{g['id']}", g["name"], g["monthly_needed"], f"{money(g['left'])} à réunir d'ici le {pays._fr(g['date'])}.", aid, "#/objectifs")
        # 4. le reste, investi : selon les versements réglés dans Projection, sinon le premier placement
        inv = [a for a in accs if a["group"] == "placements"]
        w = {a["id"]: (ps["accounts"].get(a["id"]) or {}).get("monthly") or 0 for a in inv}
        if left >= 1 and sum(w.values()) > 0:
            pot, tot = left, sum(w.values())
            for a in inv:
                if w[a["id"]] > 0:
                    add("placement", f"placement-{a['id']}", f"Verser sur {a['name']}", pot * w[a["id"]] / tot, "Réparti comme tes versements réglés dans Projection.", a["id"],
                        "#/analyse/plan" if a["type"] == "bourse" else "")
        else:
            order = {"bourse": 0, "assurance_vie": 1, "retraite": 2}
            pick = sorted((a for a in inv if a["type"] in order), key=lambda a: order[a["type"]])
            if left >= 1 and pick:
                add("placement", f"placement-{pick[0]['id']}", f"Verser sur {pick[0]['name']}", left, "Le coussin et les objectifs sont servis : le reste travaille à long terme.", pick[0]["id"],
                    "#/analyse/plan" if pick[0]["type"] == "bourse" else "")
        if left >= 1:
            add("libre", "libre", "Reste à placer", left, "Compare les enveloppes de ton pays pour choisir où l'investir.", None, "#/impots")
        # suivi automatique
        ticks = s["done"].get(month) or {}
        self._moves = {None, ""} | {c["id"] for c in self.bud.categories() if c["kind"] not in ("depense", "revenu")}
        txs, flows = self.bud._tx(), self.db.kv_get("versements", None) or {}
        for st in steps:
            found = self._found(st, month, txs, flows)
            st["auto"] = found and st["id"] not in ticks
            st["done"] = ticks.get(st["id"], found)
        need = [n for n, k in (("revenus", "income"), ("dépenses", "spent")) if av[k] is None] if capacity is None else []
        return {"month": month, **av, "auto": auto, "amount": s["amount"], "capacity": capacity, "cushion": round(cushion, 2),
                "cushion_target": target, "cushion_months": s["cushion_months"], "steps": steps,
                "done": round(sum(x["amount"] for x in steps if x["done"]), 2), "need": need, "warnings": warn}
