"""Espace de l'utilisateur : ses pages (nom, icône, ordre) et la disposition des cartes de chacune.

Rien n'est imposé : une installation neuve n'a qu'une page « Accueil », vide, que l'utilisateur peut renommer ou supprimer."""
from __future__ import annotations

import re
import secrets
from typing import Optional

from .db import Database

ICONS = ("home", "wallet", "trend", "pie", "coins", "target", "cal", "list", "globe", "grid", "shield", "book")
MAX_PAGES = 30
NAME_MAX = 40


def _clean_name(v) -> str:
    s = re.sub(r"[<>\x00-\x1f]", "", str(v or "")).strip()
    return re.sub(r"\s+", " ", s)[:NAME_MAX]


def _layout_key(page: str) -> str:
    return re.sub(r"[^a-z0-9:_-]", "", str(page).lower())[:40]


class Workspace:
    def __init__(self, db: Database):
        self.db = db

    # --- pages ---------------------------------------------------------------------------
    def pages(self) -> list[dict]:
        p = self.db.kv_get("pages", None)
        if p is None:
            p = [{"id": "accueil", "name": "Accueil", "icon": "home"}]
            self.db.kv_set("pages", p)
        return p

    def page_add(self, body: dict) -> dict:
        pages = self.pages()
        if len(pages) >= MAX_PAGES:
            raise ValueError(f"{MAX_PAGES} pages au plus.")
        name = _clean_name(body.get("name"))
        if not name:
            raise ValueError("Donne un nom à la page.")
        icon = body.get("icon") if body.get("icon") in ICONS else "grid"
        page = {"id": "p" + secrets.token_hex(4), "name": name, "icon": icon}
        pages.append(page)
        self.db.kv_set("pages", pages)
        return page

    def page_update(self, pid: str, body: dict) -> dict:
        pages = self.pages()
        page = next((p for p in pages if p["id"] == pid), None)
        if page is None:
            raise KeyError(pid)
        if "name" in body:
            name = _clean_name(body["name"])
            if not name:
                raise ValueError("Donne un nom à la page.")
            page["name"] = name
        if "icon" in body:
            if body["icon"] not in ICONS:
                raise ValueError("Icône inconnue.")
            page["icon"] = body["icon"]
        self.db.kv_set("pages", pages)
        return page

    def page_delete(self, pid: str) -> list[dict]:
        pages = self.pages()
        if len(pages) <= 1:
            raise ValueError("Garde au moins une page.")
        rest = [p for p in pages if p["id"] != pid]
        if len(rest) == len(pages):
            raise KeyError(pid)
        self.db.kv_set("pages", rest)
        L = self.layouts()
        for k in [k for k in L if k == f"p-{pid}" or k.startswith(f"p-{pid}:")]:
            L.pop(k)
        self.db.kv_set("layouts", L)
        return rest

    def page_order(self, ids: list) -> list[dict]:
        pages = self.pages()
        by = {p["id"]: p for p in pages}
        if sorted(map(str, ids)) != sorted(by):
            raise ValueError("L'ordre doit contenir chaque page une fois.")
        out = [by[i] for i in ids]
        self.db.kv_set("pages", out)
        return out

    # --- dispositions (grille de cartes) -------------------------------------------------
    def layouts(self) -> dict:
        return self.db.kv_get("layouts", None) or {}

    def layout_save(self, page: str, body: Optional[dict]) -> dict:
        """Ordre des cartes d'une page et taille de chacune (colonnes sur 12, rangées). body None : disposition d'origine."""
        L = self.layouts()
        page = _layout_key(page)
        if not page:
            raise ValueError("Page inconnue.")
        if body is None:
            L.pop(page, None)
        else:
            key = lambda k: re.sub(r"[^a-z0-9-]", "", str(k).lower())[:48]  # noqa: E731
            order = [key(k) for k in (body.get("order") or [])][:80]
            size = {}
            for k, v in list((body.get("size") or {}).items())[:80]:
                try:
                    size[key(k)] = {"w": max(1, min(12, int(v["w"]))), "h": max(1, min(16, int(v["h"])))}
                except (KeyError, TypeError, ValueError):
                    continue
            L[page] = {"order": order, "size": size}
        self.db.kv_set("layouts", L)
        return L.get(page) or {}

    # --- profil ----------------------------------------------------------------------------
    def profile(self) -> dict:
        pr = self.db.kv_get("profile", None) or {}
        return {"name": str(pr.get("name") or ""), "currency": pr.get("currency") or "EUR"}

    def profile_save(self, body: dict) -> dict:
        pr = self.db.kv_get("profile", None) or {}
        if "name" in body:
            pr["name"] = _clean_name(body["name"])[:30]
        if "currency" in body:
            cur = str(body["currency"] or "").upper()
            if not re.fullmatch(r"[A-Z]{3}", cur):
                raise ValueError("Devise inconnue (code à 3 lettres, comme EUR).")
            pr["currency"] = cur
        self.db.kv_set("profile", pr)
        return self.profile()

    # --- numéro des données (synchro entre appareils) -------------------------------------
    def data_rev(self) -> int:
        return int(self.db.kv_get("data_rev", 0) or 0)

    def bump_rev(self) -> int:
        r = self.data_rev() + 1
        self.db.kv_set("data_rev", r)
        return r
