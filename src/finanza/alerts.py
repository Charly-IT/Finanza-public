"""Alertes : Finanza surveille quelques règles choisies par l'utilisateur et prévient par une notification Windows
(et dans l'app, Réglages › Alertes).

Règles possibles :
- soldes : un compte dont le solde n'a pas été mis à jour depuis N jours (rappel au plus une fois par semaine) ;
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
import time
from typing import Callable, Optional

from .accounts import _amount
from .db import Database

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
        self.taxes = self.dca = self.ana = self.mobile = None          # branchés par api.py

    # --- réglages et journal ------------------------------------------------------------------------
    def _st(self) -> dict:
        return self.db.kv_get("alerts", None) or {"windows": True, "rules": [], "log": [], "seen": 0}

    def _save(self, st: dict) -> None:
        self.db.kv_set("alerts", st)

    def state(self) -> dict:
        st = self._st()
        return {"windows": st.get("windows", True), "rules": st["rules"], "log": st["log"], "kinds": KINDS,
                "unread": sum(1 for n in st["log"] if n["at"] > st.get("seen", 0))}

    def settings(self, body: dict) -> dict:
        st = self._st()
        if "windows" in body:
            st["windows"] = bool(body["windows"])
        if body.get("seen"):
            st["seen"] = int(time.time())
        self._save(st)
        return self.state()

    def add(self, body: dict) -> dict:
        kind = body.get("kind")
        if kind not in KINDS:
            raise ValueError("Type d'alerte inconnu.")
        r = {"id": "l" + secrets.token_hex(4), "kind": kind, "on": True}
        if kind == "soldes":
            days = int(_amount(body.get("days") or 31))
            if not 1 <= days <= 365:
                raise ValueError("Entre 1 et 365 jours.")
            r["days"] = days
        elif kind == "cours":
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
        elif kind == "budget":
            pct = int(_amount(body.get("pct") or 100))
            if not 10 <= pct <= 300:
                raise ValueError("Entre 10 % et 300 %.")
            r["pct"] = pct
        elif kind == "fiscal":
            days = int(_amount(body.get("days") or 7))
            if not 1 <= days <= 60:
                raise ValueError("Entre 1 et 60 jours.")
            r["days"] = days
        st = self._st()
        if len(st["rules"]) >= 50:
            raise ValueError("50 alertes au plus.")
        if kind in SINGLE:
            st["rules"] = [x for x in st["rules"] if x["kind"] != kind]
        st["rules"].append(r)
        self._save(st)
        return self.state()

    def update(self, rid: str, body: dict) -> dict:
        st = self._st()
        for r in st["rules"]:
            if r["id"] == rid:
                if "on" in body:
                    r["on"] = bool(body["on"])
                self._save(st)
                return self.state()
        raise KeyError(rid)

    def delete(self, rid: str) -> dict:
        st = self._st()
        n = len(st["rules"])
        st["rules"] = [r for r in st["rules"] if r["id"] != rid]
        if len(st["rules"]) == n:
            raise KeyError(rid)
        self._save(st)
        return self.state()

    def _fire(self, st: dict, title: str, body: str, link: str = "") -> None:
        st["log"].insert(0, {"at": int(time.time()), "title": title, "body": body, "link": link})
        st["log"] = st["log"][:LOG_MAX]
        if st.get("windows", True):
            self.notify(title, body)
        if self.mobile is not None:
            self.mobile.send(title, body, link)

    def tell(self, title: str, body: str, link: str = "") -> None:
        """Notification venue d'une tâche automatique (fiche de paye lue…)."""
        st = self._st()
        self._fire(st, title, body, link)
        self._save(st)

    def test(self) -> dict:
        ok = self.notify("Finanza", "Les notifications fonctionnent.")
        return {"ok": ok}

    # --- surveillance (toutes les 15 minutes, en tâche de fond) -----------------------------------------
    def check(self) -> int:
        st = self._st()
        fired_before = len(st["log"])
        now = int(time.time())
        cur = self.ws.profile().get("currency", "EUR")
        money = lambda v: f"{v:,.2f}".replace(",", " ").replace(".", ",") + (" €" if cur == "EUR" else f" {cur}")
        for r in st["rules"]:
            if not r.get("on"):
                continue
            try:
                if r["kind"] == "soldes":
                    if now - r.get("last", 0) < 7 * 86400:
                        continue
                    old = [a for a in self.acc.list() if not a.get("linked") and a["age_days"] is not None and a["age_days"] > r["days"]]
                    if old:
                        names = ", ".join(a["name"] for a in old[:3]) + (f" et {len(old) - 3} autre(s)" if len(old) > 3 else "")
                        self._fire(st, "Soldes à mettre à jour", f"{names} : pas de nouveau solde depuis plus de {r['days']} jours.", "#/reglages/comptes")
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
                        self._fire(st, f"{r['symbol']} : {fr(p)} {unit}", f"Le cours est passé {word} {fr(r['price'])} {unit}.", "")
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
                            self._fire(st, f"Budget {c['name']}", f"{money(c['spent'])} dépensés ce mois-ci, pour un budget de {money(c['budget'])}.", "#/budget/operations")
                            done[c["id"]] = month
                elif r["kind"] == "objectif":
                    done = r.setdefault("done", [])
                    for g in self.goals.list():
                        if g["reached"] and g["id"] not in done:
                            self._fire(st, "Objectif atteint", f"{g['name']} : {money(g['current'])} sur {money(g['target'])}.", "#/objectifs")
                            done.append(g["id"])
                elif r["kind"] == "fiscal" and self.taxes is not None:
                    done = r.setdefault("done", [])
                    for x in self.taxes.calendar()["items"]:
                        if 0 <= x["days"] <= r["days"] and not x["done"] and x["key"] not in done:
                            when = "aujourd'hui" if x["days"] == 0 else "demain" if x["days"] == 1 else f"dans {x['days']} jours"
                            self._fire(st, f"Impôts : {when}", x["text"] + (" (date estimée)" if x["estimated"] else "") + ".", "#/impots")
                            done.append(x["key"])
                    r["done"] = done[-200:]
                elif r["kind"] == "dca" and self.dca is not None:
                    done = r.setdefault("done", [])
                    for p in self.dca.due(1):
                        k = f"{p['id']}:{p['date']}"
                        if k not in done:
                            when = "aujourd'hui" if p["date"] == dt.date.today().isoformat() else "demain"
                            self._fire(st, f"Achat régulier {when}", f"{p['name']} : {p['amount']:g} {p['currency']}.", "#/dca")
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
                            self._fire(st, f"{w['name']} : {a['decision']}", f"L'avis passe de « {old} » à « {a['decision']} ».", f"#/analyse/{w['ticker']}")
                        last[w["ticker"]] = a["decision"]
                r.pop("error", None)
            except Exception as e:                           # noqa: BLE001  une source en panne n'arrête pas les autres règles
                r["error"] = str(e)[:140]
        self._save(st)
        return len(st["log"]) - fired_before
