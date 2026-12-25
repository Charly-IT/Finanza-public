"""Alertes : Finanza surveille quelques règles choisies par l'utilisateur et prévient par une notification Windows
(et dans l'app, Réglages › Alertes).

Règles possibles :
- soldes : un compte dont le solde n'a pas été mis à jour depuis N jours (rappel au plus une fois par semaine), ou une
  banque dont l'accord arrive à sa fin (une fois dix jours avant, une fois terminé) ;
- cours : un titre ou une crypto passe au-dessus ou en dessous d'un prix (une fois, puis la règle se réarme quand
  le cours repasse de l'autre côté) ;
- budget : une catégorie atteint un pourcentage de son budget du mois (une fois par mois et par catégorie), ou un
  abonnement augmente ;
- paye : la paye est arrivée et des virements restent à faire (une fois), ou une dépense planifiée approche ;
- semaine : le bilan du dimanche soir (semaine.py) ;
- objectif : un objectif d'épargne est atteint (une fois) ;
- fiscal : une échéance du calendrier fiscal approche (une fois par échéance) ;
- dca : un achat régulier est prévu aujourd'hui ou demain ;
- avis : l'avis de Finanza change sur une action suivie.

Chaque alerte part aussi sur le téléphone si l'utilisateur l'a choisi (mobile.py)."""
from __future__ import annotations

import datetime as dt
import os
import secrets
import subprocess
import threading
import time
from typing import Callable, Optional

from . import semaine
from .accounts import _amount
from .db import Database, atomic
from .langue import tr
from .vault import session

KINDS = {"paye": "Paye du mois", "semaine": "Bilan de la semaine", "soldes": "Comptes", "cours": "Cours", "budget": "Budget",
         "objectif": "Objectif atteint", "fiscal": "Impôts", "dca": "Achat régulier", "avis": "Changement d'avis"}
SINGLE = ("paye", "semaine", "soldes", "budget", "objectif", "fiscal", "dca", "avis")          # une seule règle de ce genre
LOG_MAX = 60
BROKEN_S = 6 * 3600                    # une liaison en panne plus longtemps que cela est signalée
MOVED = 2.0                            # valeur, au moins, d'une entrée ou d'une sortie de portefeuille
TOAST_PS = r"""
$ErrorActionPreference = 'Stop'
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null
$t = [Security.SecurityElement]::Escape($env:FZ_T); $b = [Security.SecurityElement]::Escape($env:FZ_B)
$x = New-Object Windows.Data.Xml.Dom.XmlDocument
$x.LoadXml("<toast><visual><binding template='ToastGeneric'><text>$t</text><text>$b</text></binding></visual></toast>")
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($env:FZ_APP).Show([Windows.UI.Notifications.ToastNotification]::new($x))
"""
PS_APP = r"{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe"


def windows_toast(title: str, body: str) -> bool:
    """Notification Windows, sans bibliothèque : PowerShell et l'API de notifications de Windows."""
    if not session():
        return False
    app = "Finanza.Finanza" if os.environ.get("FINANZA_INSTALLED") == "1" else PS_APP
    env = {**os.environ, "FZ_T": title[:120], "FZ_B": body[:300], "FZ_APP": app}
    try:
        r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", TOAST_PS],
                           env=env, capture_output=True, timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return r.returncode == 0
    except Exception:                                    # noqa: BLE001
        return False


class Alerts:
    def __init__(self, db: Database, accounts, sources, budget, goals, ws, notify: Optional[Callable[[str, str], bool]] = None):
        self.db, self.acc, self.src, self.bud, self.goals, self.ws = db, accounts, sources, budget, goals, ws
        self.notify = notify or windows_toast
        self.taxes = self.dca = self.ana = self.mobile = self.bank = self.plan = None          # branchés par api.py
        self.links: tuple = ()                               # (nom, état) des liaisons qui se relisent seules
        self._busy = threading.Lock()

    # --- réglages et journal ------------------------------------------------------------------------
    def _st(self) -> dict:
        return self.db.kv_get("alerts", None) or {"windows": True, "rules": [], "log": [], "seen": 0}

    def _save(self, st: dict) -> None:
        self.db.kv_set("alerts", st)

    def state(self) -> dict:
        st = self._st()
        return {"windows": st.get("windows", True), "desk": session(), "rules": st["rules"], "log": st["log"], "kinds": KINDS,
                "unread": sum(1 for n in st["log"] if n["at"] > st.get("seen", 0))}

    @atomic
    def settings(self, body: dict) -> dict:
        st = self._st()
        if "windows" in body:
            st["windows"] = bool(body["windows"])
        if body.get("seen"):
            st["seen"] = int(time.time())
        self._save(st)
        return self.state()

    @staticmethod
    def _limit(kind: str, body: dict) -> dict:
        """Le seuil d'une alerte : nombre de jours, ou part du budget."""
        if kind == "soldes":
            days = int(_amount(body.get("days") or 31))
            if not 1 <= days <= 365:
                raise ValueError("Entre 1 et 365 jours.")
            return {"days": days}
        if kind in ("fiscal", "paye"):
            days = int(_amount(body.get("days") or 7))
            if not 1 <= days <= 60:
                raise ValueError("Entre 1 et 60 jours.")
            return {"days": days}
        if kind == "budget":
            pct = int(_amount(body.get("pct") or 100))
            if not 10 <= pct <= 300:
                raise ValueError("Entre 10 % et 300 %.")
            return {"pct": pct}
        return {}

    @atomic
    def add(self, body: dict) -> dict:
        kind = body.get("kind")
        if kind not in KINDS:
            raise ValueError("Type d'alerte inconnu.")
        r = {"id": "l" + secrets.token_hex(4), "kind": kind, "on": True}
        r.update(self._limit(kind, body))
        if kind == "cours":
            from .sources import COIN_RE, SYMBOL_RE
            src_kind = body.get("source") if body.get("source") in ("bourse", "crypto") else "bourse"
            sym = str(body.get("symbol") or "").strip()
            sym = sym.lower() if src_kind == "crypto" else sym.upper() if not sym.startswith("^") else sym
            if not (COIN_RE if src_kind == "crypto" else SYMBOL_RE).fullmatch(sym):
                raise ValueError("Code du titre ou de la crypto invalide.")
            if body.get("dir") not in ("above", "below"):
                raise ValueError("Choisis au-dessus ou en dessous.")
            price = _amount(body.get("price"))
            if price <= 0:
                raise ValueError("Le prix doit être positif.")
            r.update({"source": src_kind, "symbol": sym, "dir": body["dir"], "price": price, "armed": True})
        elif kind == "objectif":
            r["done"] = [g["id"] for g in self.goals.list() if g["reached"]]        # déjà atteints : pas d'alerte
        elif kind == "semaine":
            r["last"] = semaine.week_of(dt.datetime.now()) or ""                       # le premier bilan arrive au prochain dimanche
        st = self._st()
        if len(st["rules"]) >= 50:
            raise ValueError("50 alertes au plus.")
        if kind in SINGLE:
            st["rules"] = [x for x in st["rules"] if x["kind"] != kind]
        st["rules"].append(r)
        self._save(st)
        return self.state()

    @atomic
    def update(self, rid: str, body: dict) -> dict:
        st = self._st()
        for r in st["rules"]:
            if r["id"] == rid:
                if "on" in body:
                    r["on"] = bool(body["on"])
                if "days" in body or "pct" in body:
                    r.update(self._limit(r["kind"], body))
                self._save(st)
                return self.state()
        raise KeyError(rid)

    @atomic
    def delete(self, rid: str) -> dict:
        st = self._st()
        n = len(st["rules"])
        st["rules"] = [r for r in st["rules"] if r["id"] != rid]
        if len(st["rules"]) == n:
            raise KeyError(rid)
        self._save(st)
        return self.state()

    @atomic
    def _note(self, title: str, body: str, link: str) -> bool:
        st = self._st()
        st["log"] = [{"at": int(time.time()), "title": title, "body": body, "link": link}, *st["log"]][:LOG_MAX]
        self._save(st)
        return st.get("windows", True)

    def tell(self, title: str, body: str, link: str = "") -> None:
        """Une notification : journal de Finanza (traduit à l'affichage), Windows et téléphone (dans la langue choisie)."""
        lang = self.ws.profile()["lang"]
        t, b = tr(title, lang), tr(body, lang)
        if self._note(title, body, link):
            self.notify(t, b)
        if self.mobile is not None:
            self.mobile.send(t, b, link)

    @atomic
    def _keep(self, r: dict) -> None:
        """Range ce que la surveillance a retenu d'une règle (dernier cours, déjà signalé…), sauf si elle a été retirée entre-temps."""
        st = self._st()
        for x in st["rules"]:
            if x["id"] == r["id"]:
                for k in ("last", "armed", "last_price", "done", "error", "down", "qty", "under"):
                    if k in r:
                        x[k] = r[k]
                    else:
                        x.pop(k, None)
                self._save(st)
                return

    def test(self) -> dict:
        ok = self.notify("Finanza", tr("Les notifications fonctionnent.", self.ws.profile()["lang"]))
        return {"ok": ok}

    # --- comptes reliés -------------------------------------------------------------------------------
    def _broken(self, r: dict, now: int, fire) -> None:
        """Les liaisons en panne depuis plusieurs heures : une alerte par panne, jusqu'à ce qu'elle soit rétablie."""
        bad = {n: (st["error"], "#/reglages/banque") for n, st in ((n, state()) for n, state in self.links) if st["on"] and st["error"]}
        bad.update({a["name"]: (a["auto"]["error"], "#/reglages/comptes") for a in self.acc.list() if (a.get("auto") or {}).get("error")})
        down = {n: d for n, d in (r.get("down") or {}).items() if n in bad}
        for n, (why, link) in bad.items():
            d = down.setdefault(n, {"at": now})
            if now - d["at"] >= BROKEN_S and not d.get("told"):
                d["told"] = True
                fire(f"Liaison à vérifier : {n}", why, link)
        r["down"] = down

    def _moved(self, r: dict, money, fire) -> None:
        """Ce qui entre ou sort d'un portefeuille suivi par son adresse. Les récompenses de quelques centimes ne comptent pas."""
        was, now = r.get("qty") or {}, {}
        for a in self.acc.list():
            auto = a.get("auto") or {}
            if not a.get("address") or auto.get("error") or not auto.get("at"):
                if a["id"] in was:
                    now[a["id"]] = was[a["id"]]
                continue
            cur = {x["symbol"]: [x["qty"], (x["value"] or 0) / x["qty"], x.get("name") or x["symbol"]] for x in auto.get("lines") or [] if x.get("qty")}
            old = was.get(a["id"])
            for k in {**(old or {}), **cur} if old is not None else ():
                q0, p0, name = old.get(k) or [0.0, 0.0, cur.get(k, [0, 0, k])[2]]
                q1, p1, name = cur.get(k) or [0.0, p0, name]
                diff = q1 - q0
                if abs(diff) * (p1 or p0) >= MOVED and abs(diff) >= max(q0, q1) / 1000:
                    fire("Cryptos reçues" if diff > 0 else "Cryptos sorties", f"{a['name']} : {name}, {money(abs(diff) * (p1 or p0))}.", f"#/crypto/{k}")
            now[a["id"]] = cur
        r["qty"] = now

    # --- surveillance (toutes les 15 minutes, en tâche de fond) -----------------------------------------
    def check(self) -> int:
        """Passe les règles en revue. Renvoie le nombre de notifications."""
        if not self._busy.acquire(blocking=False):           # déjà en cours : jamais deux fois la même notification
            return 0
        try:
            return self._check()
        finally:
            self._busy.release()

    def _check(self) -> int:
        fired, now = 0, int(time.time())
        cur = self.ws.profile().get("currency", "EUR")
        unit_ = " €" if cur == "EUR" else f" {cur}"
        money = lambda v: f"{v:,.2f}".replace(",", " ").replace(".", ",") + unit_  # noqa: E731
        round_ = lambda v: f"{v:,.0f}".replace(",", " ") + unit_                    # noqa: E731

        def fire(title: str, body: str, link: str = "") -> None:
            nonlocal fired
            fired += 1
            self.tell(title, body, link)

        for rid in [x["id"] for x in self._st()["rules"]]:
            r = next((x for x in self._st()["rules"] if x["id"] == rid), None)      # relue : elle a pu être coupée ou retirée entre-temps
            if r is None or not r.get("on"):
                continue
            try:
                if r["kind"] == "soldes":
                    done = r.setdefault("done", [])
                    for s in (self.bank.state()["sessions"] if self.bank is not None else []):
                        left = (dt.date.fromisoformat(s["until"]) - dt.date.today()).days if s["until"] else 99
                        k = f"{s['id']}:{'fin' if s['ended'] else 'bientôt'}"
                        if (s["ended"] or left <= 10) and k not in done:
                            when = "aujourd'hui" if left == 0 else "demain" if left == 1 else f"dans {left} jours"
                            fire(f"Accord de {s['bank']} à renouveler", "Il a pris fin : tes comptes ne se mettent plus à jour." if s["ended"]
                                 else f"Il prend fin {when}. Renouvelle-le pour que tes comptes restent à jour.", "#/reglages/banque")
                            done.append(k)
                    r["done"] = done[-50:]
                    old = [a for a in self.acc.list() if not a.get("linked") and a["age_days"] is not None and a["age_days"] > r["days"]]
                    if old and now - r.get("last", 0) >= 7 * 86400:
                        names = ", ".join(a["name"] for a in old[:3]) + (f" et {len(old) - 3} autre(s)" if len(old) > 3 else "")
                        fire("Soldes à mettre à jour", f"{names} : pas de nouveau solde depuis plus de {r['days']} jours.", "#/reglages/comptes")
                        r["last"] = now
                    self._broken(r, now, fire)
                    self._moved(r, money, fire)
                elif r["kind"] == "cours":
                    if r["source"] == "crypto":
                        p = self.src.coins([r["symbol"]], cur).get(r["symbol"], {}).get("price")
                        unit = cur
                    else:
                        q = self.src.quote(r["symbol"])
                        p, unit = q["price"], q["currency"]
                    if p is None:
                        continue
                    hit = p >= r["price"] if r["dir"] == "above" else p <= r["price"]
                    if hit and r.get("armed", True):
                        word = "au-dessus de" if r["dir"] == "above" else "en dessous de"
                        fr = lambda v: f"{v:,.2f}".replace(",", " ").replace(".", ",")
                        fire(f"{r['symbol']} : {fr(p)} {unit}", f"Le cours est passé {word} {fr(r['price'])} {unit}.", "")
                        r["armed"] = False
                    elif not hit:
                        r["armed"] = True                    # repassé de l'autre côté : l'alerte se réarme
                    r["last_price"] = p
                elif r["kind"] == "budget":
                    month = dt.date.today().strftime("%Y-%m")
                    done = r.setdefault("done", {})
                    s = self.bud.summary(month)
                    for c in (x for g in s["by_cat"] for x in (g, *g["subs"])):
                        if c.get("budget") and c["spent"] >= c["budget"] * r["pct"] / 100 and done.get(c["id"]) != month:
                            fire(f"Budget {'' if c['spent'] >= c['budget'] else 'bientôt '}atteint : {c['name']}", f"{money(c['spent'])} dépensés ce mois-ci, pour un budget de {money(c['budget'])}.", "#/budget/operations")
                            done[c["id"]] = month
                    for x in self.plan.subs.rows() if self.plan is not None else []:
                        if x["up"] and done.get(f"abo:{x['key']}") != x["last"]:
                            fire("Abonnement plus cher", f"{x['name']} : {money(x['amount'])} au lieu de {money(x['before'])}.", "#/budget/abonnements")
                            done[f"abo:{x['key']}"] = x["last"]
                elif r["kind"] == "paye" and self.plan is not None:
                    done, p, today = r.setdefault("done", []), self.plan.compute(), dt.date.today()
                    todo = [x for x in p["steps"] if not x["done"]]
                    if p["pay"]["known"] and p["pay"]["arrived"] and todo and p["month"] not in done:
                        where = {a["id"]: a["name"] for a in self.acc.list()}
                        fire("Paye du mois", "À virer : " + ", ".join(f"{where.get(x['account']) or x['title']} {round_(x['amount'])}" for x in todo[:4]) + ".", "#/plan")
                        done.append(p["month"])
                    for o in self.plan.planned.rows():
                        k = f"{o['id']}:{o['date']}"
                        if (dt.date.fromisoformat(o["date"]) - today).days <= r.get("days", 7) and k not in done:
                            fire("Dépense planifiée", semaine.due(o, today, round_), "#/plan/planifiees")
                            done.append(k)
                    r["done"] = done[-120:]
                elif r["kind"] == "semaine" and self.plan is not None:
                    wk = semaine.week_of(dt.datetime.now())
                    if wk and wk != r.get("last"):
                        body = semaine.text(self.acc, self.plan, round_, self.ana.watch_list(False) if self.ana is not None else ())
                        if body:
                            fire("Bilan de la semaine", body, "#/")
                        r["last"] = wk
                elif r["kind"] == "objectif":
                    done = r.setdefault("done", [])
                    for g in self.goals.list():
                        if g["reached"] and g["id"] not in done:
                            fire("Objectif atteint", f"{g['name']} : {money(g['current'])} réunis sur {money(g['target'])}.", "#/objectifs")
                            done.append(g["id"])
                elif r["kind"] == "fiscal" and self.taxes is not None:
                    done = r.setdefault("done", [])
                    for x in self.taxes.calendar()["items"]:
                        if x["mine"] and 0 <= x["days"] <= r["days"] and not x["done"] and x["key"] not in done:
                            when = "aujourd'hui" if x["days"] == 0 else "demain" if x["days"] == 1 else f"dans {x['days']} jours"
                            fire(f"Impôts : {when}", x["text"] + (" (date estimée)" if x["estimated"] else "") + ".", "#/impots")
                            done.append(x["key"])
                    r["done"] = done[-200:]
                elif r["kind"] == "dca" and self.dca is not None:
                    done = r.setdefault("done", [])
                    for p in self.dca.due(1):
                        k = f"{p['id']}:{p['date']}"
                        if k not in done:
                            when = "aujourd'hui" if p["date"] == dt.date.today().isoformat() else "demain"
                            fire(f"Achat régulier {when}", f"{p['name']} : {p['amount']:g} {p['currency']}.", "#/dca")
                            done.append(k)
                    r["done"] = done[-200:]
                elif r["kind"] == "avis" and self.ana is not None:
                    last = r.setdefault("last", {})
                    for w in {x["ticker"]: x for x in [*self.ana.held(self.acc.list()), *self.ana._watch()]}.values():          # détenus ou suivis
                        a = self.ana.brief(w["ticker"])
                        if not a or a["decision"] == "Pas assez de données":
                            continue
                        old = last.get(w["ticker"])
                        if old and old != a["decision"]:
                            fire(f"{w['name']} : {a['decision']}", f"L'avis passe de « {old} » à « {a['decision']} ».", f"#/analyse/{w['ticker']}")
                        last[w["ticker"]] = a["decision"]
                    under = r.setdefault("under", [])
                    for t, x in self.ana.rules(self.acc.list()).items():                                # une fois par passage sous le seuil
                        if x["why"] == "seuil" and t not in under:
                            fr = lambda v: f"{v:,.2f}".replace(",", " ").replace(".", ",")              # noqa: E731
                            fire(f"{x['name']} : seuil de sortie atteint", f"Le cours est passé en dessous de {fr(x['stop'])} {x['currency']}.", f"#/analyse/{t}")
                            under.append(t)
                        elif t in under and x["stop"] and x["price"] and x["price"] > x["stop"] * 1.02:
                            under.remove(t)
                r.pop("error", None)
            except Exception as e:                           # noqa: BLE001  une source en panne n'arrête pas les autres règles
                r["error"] = str(e)[:140]
            self._keep(r)
        return fired
