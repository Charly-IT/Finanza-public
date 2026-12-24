"""Mise en route : les étapes pour configurer Finanza, avec leur suivi.

Une étape est faite quand l'utilisateur la valide, ou d'elle-même quand l'état réel le montre (un prénom enregistré,
un code créé…). Chaque action est notée avec sa date : l'utilisateur voit où il en est et reprend là où il s'est arrêté.
Pour ajouter une étape plus tard (comptes, cartes…), il suffit de l'ajouter à STEPS et, au besoin, à _auto()."""
from __future__ import annotations

import time
from typing import Callable

from .db import Database, atomic
from .workspace import Workspace

KEY = "onboarding"
STEPS = (
    {"id": "profil", "title": "Ton profil", "desc": "Ton prénom et ta devise."},
    {"id": "securite", "title": "Sécurité", "desc": "Le code qui protège tes données."},
    {"id": "finanza", "title": "Compte Finanza", "desc": "Retrouve tout sur un autre appareil.", "option": True},
    {"id": "comptes", "title": "Tes comptes", "desc": "Relie ta banque ou saisis tes soldes."},
    {"id": "auto", "title": "Automatisations", "desc": "Fiches de paye, mises à jour, IA locale."},
)
# Pages, cartes, sources, catégories et alertes sont réglées d'office (defaults.py) : elles se changent dans Réglages.
IDS = tuple(s["id"] for s in STEPS)
JOURNAL_MAX = 60


class Onboarding:
    def __init__(self, db: Database, ws: Workspace, pin_set: Callable[[], bool], accounts=None, cards=None, sources=None, finanza=lambda: None):
        self.db, self.ws, self.pin_set, self.accounts, self.cards, self.sources = db, ws, pin_set, accounts, cards, sources
        self.finanza = finanza                 # compte Finanza : True ouvert, False non, None quand les comptes n'existent pas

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
        if sid == "finanza":
            return bool(self.finanza())
        if sid == "pages":
            return len(self.ws.pages()) > 1
        if sid == "sources" and self.sources is not None:
            return any(s["installed"] for s in self.sources.list())
        if sid == "comptes" and self.accounts is not None:
            return bool(self.accounts.list())
        if sid == "accueil" and self.cards is not None:
            return bool(self.cards.list(self.ws.pages()[0]["id"]))
        return False

    @atomic
    def status(self) -> dict:
        st = self._load()
        changed = False
        steps = []
        for s in STEPS:
            if s["id"] == "finanza" and self.finanza() is None:
                continue
            rec = st["steps"].get(s["id"]) or {}
            if not rec.get("done_at") and self._auto(s["id"]):          # fait ailleurs (Réglages…) : on le note une fois
                rec = {"done_at": int(time.time()), "auto": True}
                st["steps"][s["id"]] = rec
                self._note(st, s["id"], "auto")
                changed = True
            state = "done" if rec.get("done_at") else "skipped" if rec.get("skipped_at") else "todo"
            steps.append({**s, "state": state, "at": rec.get("done_at") or rec.get("skipped_at"), "auto": bool(rec.get("auto"))})
        # une étape facultative passée est réglée ; arrivée après coup, elle ne rouvre pas une mise en route terminée
        regle = lambda s: s["state"] == "done" or bool(s.get("option")) and (s["state"] == "skipped" or bool(st.get("finished_at")))      # noqa: E731
        done = sum(1 for s in steps if regle(s))
        nxt = next((s["id"] for s in steps if s["state"] == "todo" and not regle(s)), None) \
            or next((s["id"] for s in steps if s["state"] == "skipped" and not regle(s)), None)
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
            "finished_at": st.get("finished_at"), "journal": [j for j in reversed(st["journal"]) if not j.get("step") or j["step"] in IDS][:20],      # sans les étapes retirées depuis
        }

    @atomic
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

    @atomic
    def start(self) -> dict:
        st = self._load()
        if not st.get("started_at"):
            st["started_at"] = int(time.time())
            self._note(st, "", "started")
        st["hidden"] = False
        self._save(st)
        return self.status()

    @atomic
    def hide(self, hidden: bool) -> dict:
        st = self._load()
        st.setdefault("started_at", int(time.time()))
        st["hidden"] = bool(hidden)
        self._note(st, "", "hidden" if hidden else "shown")
        self._save(st)
        return self.status()
