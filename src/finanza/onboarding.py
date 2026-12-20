"""Mise en route : les étapes pour configurer Finanza, avec leur suivi.

Une étape est faite quand l'utilisateur la valide, ou d'elle-même quand l'état réel le montre (un prénom enregistré,
un code créé…). Chaque action est notée avec sa date : l'utilisateur voit où il en est et reprend là où il s'est arrêté.
Pour ajouter une étape plus tard (comptes, cartes…), il suffit de l'ajouter à STEPS et, au besoin, à _auto()."""
from __future__ import annotations

import time
from typing import Callable

from .db import Database
from .workspace import Workspace

KEY = "onboarding"
STEPS = (
    {"id": "profil", "title": "Ton profil", "desc": "Ton prénom et ta devise."},
    {"id": "securite", "title": "Sécurité", "desc": "Le code qui protège tes données."},
    {"id": "apparence", "title": "Apparence", "desc": "Le thème de l'application."},
    {"id": "pages", "title": "Tes pages", "desc": "Les pages de ton menu."},
    {"id": "sources", "title": "Tes sources", "desc": "Les données à brancher : cours, crypto, économie."},
    {"id": "comptes", "title": "Tes comptes", "desc": "Tes comptes et leurs soldes."},
    {"id": "accueil", "title": "Ton accueil", "desc": "Les cartes de ta première page."},
)
IDS = tuple(s["id"] for s in STEPS)
JOURNAL_MAX = 60

# Pages proposées à l'étape « Tes pages » (l'utilisateur coche celles qu'il veut ; rien n'est ajouté sans son choix)
PAGE_IDEAS = (
    {"name": "Budget", "icon": "wallet", "desc": "Revenus, dépenses, reste à vivre"},
    {"name": "Épargne", "icon": "target", "desc": "Livrets et objectifs"},
    {"name": "Patrimoine", "icon": "pie", "desc": "Tous tes comptes en un coup d'œil"},
    {"name": "Bourse", "icon": "trend", "desc": "PEA, compte-titres, assurance vie"},
    {"name": "Crypto", "icon": "coins", "desc": "Portefeuilles et prix moyen"},
    {"name": "Échéances", "icon": "cal", "desc": "Prélèvements et dates à venir"},
)


class Onboarding:
    def __init__(self, db: Database, ws: Workspace, pin_set: Callable[[], bool], accounts=None, cards=None, sources=None):
        self.db, self.ws, self.pin_set, self.accounts, self.cards, self.sources = db, ws, pin_set, accounts, cards, sources

    def _load(self) -> dict:
        st = self.db.kv_get(KEY, None) or {}
        st.setdefault("steps", {})
        st.setdefault("journal", [])
        return st

    def _save(self, st: dict) -> None:
        st["journal"] = st["journal"][-JOURNAL_MAX:]
        self.db.kv_set(KEY, st)

    def _note(self, st: dict, step: str, action: str) -> None:
        st["journal"].append({"t": int(time.time()), "step": step, "action": action})

    def _auto(self, sid: str) -> bool:
        """Étapes reconnues comme faites d'après l'état réel de Finanza."""
        if sid == "profil":
            return bool(self.ws.profile()["name"])
        if sid == "securite":
            return bool(self.pin_set())
        if sid == "pages":
            return len(self.ws.pages()) > 1
        if sid == "sources" and self.sources is not None:
            return any(s["installed"] for s in self.sources.list())
        if sid == "comptes" and self.accounts is not None:
            return bool(self.accounts.list())
        if sid == "accueil" and self.cards is not None:
            return bool(self.cards.list(self.ws.pages()[0]["id"]))
        return False

    def status(self) -> dict:
        st = self._load()
        changed = False
        steps = []
        for s in STEPS:
            rec = st["steps"].get(s["id"]) or {}
            if not rec.get("done_at") and self._auto(s["id"]):          # fait ailleurs (Réglages…) : on le note une fois
                rec = {"done_at": int(time.time()), "auto": True}
                st["steps"][s["id"]] = rec
                self._note(st, s["id"], "auto")
                changed = True
            state = "done" if rec.get("done_at") else "skipped" if rec.get("skipped_at") else "todo"
            steps.append({**s, "state": state, "at": rec.get("done_at") or rec.get("skipped_at"), "auto": bool(rec.get("auto"))})
        done = sum(1 for s in steps if s["state"] == "done")
        nxt = next((s["id"] for s in steps if s["state"] == "todo"), None) \
            or next((s["id"] for s in steps if s["state"] == "skipped"), None)
        finished = nxt is None
        if finished and not st.get("finished_at"):
            st["finished_at"] = int(time.time())
            self._note(st, "", "finished")
            changed = True
        elif not finished and st.get("finished_at"):                # de nouvelles étapes sont arrivées avec une mise à jour
            st.pop("finished_at")
            self._note(st, "", "new_steps")
            changed = True
        if changed:
            self._save(st)
        return {
            "steps": steps, "next": nxt, "done": done, "total": len(steps), "finished": finished,
            "started": bool(st.get("started_at")), "hidden": bool(st.get("hidden")),
            "finished_at": st.get("finished_at"), "journal": list(reversed(st["journal"]))[:20],
            "page_ideas": list(PAGE_IDEAS),
        }

    def act(self, sid: str, action: str) -> dict:
        if sid not in IDS:
            raise KeyError(sid)
        if action not in ("done", "skip", "undo"):
            raise ValueError("Action inconnue.")
        st = self._load()
        st.setdefault("started_at", int(time.time()))
        now = int(time.time())
        if action == "done":
            st["steps"][sid] = {"done_at": now}
        elif action == "skip":
            if (st["steps"].get(sid) or {}).get("done_at"):
                raise ValueError("Cette étape est déjà faite.")
            st["steps"][sid] = {"skipped_at": now}
        else:
            st["steps"].pop(sid, None)
            st.pop("finished_at", None)
        self._note(st, sid, action)
        self._save(st)
        return self.status()

    def start(self) -> dict:
        st = self._load()
        if not st.get("started_at"):
            st["started_at"] = int(time.time())
            self._note(st, "", "started")
        st["hidden"] = False
        self._save(st)
        return self.status()

    def hide(self, hidden: bool) -> dict:
        st = self._load()
        st.setdefault("started_at", int(time.time()))
        st["hidden"] = bool(hidden)
        self._note(st, "", "hidden" if hidden else "shown")
        self._save(st)
        return self.status()
