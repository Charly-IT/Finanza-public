"""Espace de l'utilisateur : ses pages (nom, icône, ordre) et la disposition des cartes de chacune.

Une installation neuve arrive avec des tableaux de bord prêts (DASHBOARDS) : l'utilisateur les renomme, les range,
retire ou ajoute des cartes, ou supprime des pages à sa guise."""
from __future__ import annotations

import re
import secrets
from typing import Optional

from .db import Database, atomic

ICONS = ("home", "wallet", "trend", "pie", "coins", "target", "cal", "list", "globe", "grid", "shield", "book")
MAX_PAGES = 30

# Tableaux de bord par défaut : (id, nom, icône, [(type de carte, largeur sur 12, hauteur)]).
DASHBOARDS = (     # (type, largeur sur 12, hauteur en lignes de la grille) : disposition reprise du Finanza d'origine
    ("accueil", "Accueil", "home", [("vue", 8, 5), ("a-venir", 4, 5), ("d-placements", 6, 4), ("d-epargne", 3, 4),
                                    ("d-crypto", 3, 2), ("d-banque", 3, 2), ("budget-mois", 4, 3), ("objectifs", 8, 3)]),
    ("depenses", "Dépenses", "wallet", [("s-revenus", 3, 2), ("s-depense", 3, 2), ("s-reste", 3, 2), ("s-noncl", 3, 2),
                                        ("budget-categories", 8, 6), ("budget-mois", 4, 6), ("operations", 8, 6), ("budget-evolution", 4, 6),
                                        ("plaisir", 4, 5), ("planifiees", 4, 5), ("abonnements", 4, 5)]),
    ("epargne", "Épargne", "target", [("h-epargne", 8, 5), ("plan", 4, 5), ("s-reserve", 4, 2), ("s-plaisir", 4, 2), ("s-coussin", 4, 2),
                                      ("planifiees", 4, 5), ("objectifs", 4, 5), ("charges", 4, 5), ("mouvements", 6, 5), ("fin-mois", 6, 5), ("rendement", 12, 2), ("projection", 12, 5)]),
    ("placements", "Placements", "trend", [("h-placements", 12, 5), ("lignes", 6, 5), ("marches", 6, 5), ("performance", 6, 4), ("cryptos", 6, 4),
                                           ("repartition", 3, 4), ("sentiment", 3, 4), ("s-plusvalue", 2, 2), ("s-investi", 2, 2), ("s-crypto", 2, 2),
                                           ("d-crypto", 6, 2), ("achats", 6, 4), ("idees", 6, 4), ("suivi", 6, 4), ("veille", 6, 4)]),
    ("patrimoine", "Patrimoine", "pie", [("vue", 12, 5), ("comptes", 8, 6), ("a-jour", 4, 3), ("d-banque", 4, 3), ("mois", 12, 6)]),
)


def _cards_of(spec: list) -> list[dict]:
    return [{"id": "k" + secrets.token_hex(3), "type": t, "w": w, "h": h} for t, w, h in spec]
NAME_MAX = 40


def _clean_name(v) -> str:
    s = re.sub(r"[<>\x00-\x1f]", "", str(v or "")).strip()
    return re.sub(r"\s+", " ", s)[:NAME_MAX]


def _layout_key(page: str) -> str:
    return re.sub(r"[^a-z0-9:_-]", "", str(page).lower())[:40]



LANGS = ("fr", "en", "es", "de", "it", "pt", "nl")
THEMES = ("dark", "oled", "light", "glass")


def _install_lang() -> str:
    """Langue choisie dans l'installateur (fichier langue.txt de son dossier « moteur »), français sinon."""
    from .updater import MOTEUR
    try:
        v = (MOTEUR / "langue.txt").read_text(encoding="utf-8", errors="ignore").strip().lower()
    except OSError:
        return "fr"
    return v if v in LANGS else "fr"

class Workspace:
    def __init__(self, db: Database):
        self.db = db

    # --- pages ---------------------------------------------------------------------------
    @atomic
    def pages(self) -> list[dict]:
        p = self.db.kv_get("pages", None)
        if p is None:                                     # première ouverture : les tableaux de bord par défaut
            p = [{"id": i, "name": n, "icon": ic} for i, n, ic, _ in DASHBOARDS]
            allc = self.db.kv_get("cards", None) or {}
            for i, _n, _ic, spec in DASHBOARDS:
                allc.setdefault(i, _cards_of(spec))
            self.db.kv_set("cards", allc)
            self.db.kv_set("pages", p)
        return p

    @atomic
    def add_defaults(self) -> dict:
        """Ajoute les tableaux de bord par défaut qui manquent (installations d'avant) : une page absente est créée,
        une page du même nom restée vide reçoit ses cartes. Rien de ce que l'utilisateur a fait n'est modifié."""
        pages = self.pages()
        allc = self.db.kv_get("cards", None) or {}
        by = {p["name"].lower(): p for p in pages}
        added = filled = 0
        for _i, name, icon, spec in DASHBOARDS:
            page = by.get(name.lower())
            if page is None:
                if len(pages) >= MAX_PAGES:
                    break
                page = {"id": "p" + secrets.token_hex(4), "name": name, "icon": icon}
                pages.append(page)
                added += 1
            elif allc.get(page["id"]):
                continue
            else:
                filled += 1
            allc[page["id"]] = _cards_of(spec)
        self.db.kv_set("cards", allc)
        self.db.kv_set("pages", pages)
        return {"added": added, "filled": filled, "pages": pages}

    def missing_defaults(self) -> int:
        pages = self.pages()
        allc = self.db.kv_get("cards", None) or {}
        by = {p["name"].lower(): p for p in pages}
        return sum(1 for _i, n, _ic, _s in DASHBOARDS if n.lower() not in by or not allc.get(by[n.lower()]["id"]))

    @atomic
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

    @atomic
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

    @atomic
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

    @atomic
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

    @atomic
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
                    size[key(k)] = {"w": max(1, min(12, int(v["w"]))), "h": max(.5, min(16, round(float(v["h"]) * 2) / 2))}
                except (KeyError, TypeError, ValueError):
                    continue
            L[page] = {"order": order, "size": size}
        self.db.kv_set("layouts", L)
        return L.get(page) or {}

    # --- profil ----------------------------------------------------------------------------
    def profile(self) -> dict:
        pr = self.db.kv_get("profile", None) or {}
        return {"name": str(pr.get("name") or ""), "currency": pr.get("currency") or "EUR", "country": pr.get("country") or "FR",
                "lang": pr.get("lang") or _install_lang(), "theme": pr.get("theme") or ""}

    @atomic
    def profile_save(self, body: dict) -> dict:
        pr = self.db.kv_get("profile", None) or {}
        if "name" in body:
            pr["name"] = _clean_name(body["name"])[:30]
        if "currency" in body:
            cur = str(body["currency"] or "").upper()
            if not re.fullmatch(r"[A-Z]{3}", cur):
                raise ValueError("Devise inconnue (code à 3 lettres, comme EUR).")
            pr["currency"] = cur
        if "country" in body:
            from .pays import COUNTRIES
            c = str(body["country"] or "").upper()
            if c not in COUNTRIES:
                raise ValueError("Pays non pris en charge.")
            pr["country"] = c
            if "currency" not in body:
                pr["currency"] = COUNTRIES[c][1]
        if "lang" in body:
            if body["lang"] not in LANGS:
                raise ValueError("Langue non prise en charge.")
            pr["lang"] = body["lang"]
        if "theme" in body:                                    # celui d'un nouvel appareil ; chacun peut ensuite en choisir un autre
            if body["theme"] not in THEMES:
                raise ValueError("Thème inconnu.")
            pr["theme"] = body["theme"]
        self.db.kv_set("profile", pr)
        return self.profile()

    # --- numéro des données (synchro entre appareils) -------------------------------------
    def data_rev(self) -> int:
        return self.db.rev

    @atomic
    def bump_rev(self) -> int:
        self.db.rev += 1
        return self.db.rev
