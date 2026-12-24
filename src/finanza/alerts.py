"""Alertes : Finanza surveille quelques règles choisies par l'utilisateur et prévient par une notification Windows
(et dans l'app, Réglages › Alertes).

Règles possibles :
- soldes : un compte dont le solde n'a pas été mis à jour depuis N jours (rappel au plus une fois par semaine), ou une
  banque dont l'accord arrive à sa fin (une fois dix jours avant, une fois terminé) ;
- cours : un titre ou une crypto passe au-dessus ou en dessous d'un prix (une fois, puis la règle se réarme quand
  le cours repasse de l'autre côté) ;
- budget : une catégorie atteint un pourcentage de son budget du mois (une fois par mois et par catégorie) ;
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
import sys
import threading
import time
from typing import Callable, Optional

from .accounts import _amount
from .db import Database, atomic
from .langue import tr

KINDS = {"soldes": "Soldes à mettre à jour", "cours": "Cours", "budget": "Budget", "objectif": "Objectif atteint",
         "fiscal": "Impôts", "dca": "Achat régulier", "avis": "Changement d'avis"}
SINGLE = ("soldes", "budget", "objectif", "fiscal", "dca", "avis")          # une seule règle de ce genre
LOG_MAX = 60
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
    if sys.platform != "win32":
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
        self.taxes = self.dca = self.ana = self.mobile = self.bank = None          # branchés par api.py
        self._busy = threading.Lock()

    # --- réglages et journal ------------------------------------------------------------------------
    def _st(self) -> dict:
        return self.db.kv_get("alerts", None) or {"windows": True, "rules": [], "log": [], "seen": 0}

    def _save(self, st: dict) -> None:
        self.db.kv_set("alerts", st)

    def state(self) -> dict:
        st = self._st()
        return {"windows": st.get("windows", True), "rules": st["rules"], "log": st["log"], "kinds": KINDS,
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
        if kind == "fiscal":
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
                for k in ("last", "armed", "last_price", "done", "error"):
                    if k in r:
                        x[k] = r[k]
                    else:
                        x.pop(k, None)
                self._save(st)
                return

    def test(self) -> dict:
        ok = self.notify("Finanza", tr("Les notifications fonctionnent.", self.ws.profile()["lang"]))
        return {"ok": ok}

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
        money = lambda v: f"{v:,.2f}".replace(",", " ").replace(".", ",") + (" €" if cur == "EUR" else f" {cur}")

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
                    for c in s["by_cat"]:
                        if c.get("budget") and c["spent"] >= c["budget"] * r["pct"] / 100 and done.get(c["id"]) != month:
                            fire(f"Budget {'' if c['spent'] >= c['budget'] else 'bientôt '}atteint : {c['name']}", f"{money(c['spent'])} dépensés ce mois-ci, pour un budget de {money(c['budget'])}.", "#/budget/operations")
                            done[c["id"]] = month
                elif r["kind"] == "objectif":
                    done = r.setdefault("done", [])
                    for g in self.goals.list():
                        if g["reached"] and g["id"] not in done:
                            fire("Objectif atteint", f"{g['name']} : {money(g['current'])} réunis sur {money(g['target'])}.", "#/objectifs")
                            done.append(g["id"])
                elif r["kind"] == "fiscal" and self.taxes is not None:
                    done = r.setdefault("done", [])
                    for x in self.taxes.calendar()["items"]:
                        if 0 <= x["days"] <= r["days"] and not x["done"] and x["key"] not in done:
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
                    for w in self.ana._watch():
                        a = self.ana.brief(w["ticker"])
                        if not a or a["decision"] == "Pas assez de données":
                            continue
                        old = last.get(w["ticker"])
                        if old and old != a["decision"]:
                            fire(f"{w['name']} : {a['decision']}", f"L'avis passe de « {old} » à « {a['decision']} ».", f"#/analyse/{w['ticker']}")
                        last[w["ticker"]] = a["decision"]
                r.pop("error", None)
            except Exception as e:                           # noqa: BLE001  une source en panne n'arrête pas les autres règles
                r["error"] = str(e)[:140]
            self._keep(r)
        return fired
