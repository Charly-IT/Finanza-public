"""Pays de l'utilisateur : devise, épargne réglementée, fiscalité des gains, enveloppes avantageuses, changements annoncés.

Les règles sont dans regles_pays.json, livré avec Finanza. Pour suivre les lois sans attendre une nouvelle version, Finanza
relit chaque jour la dernière copie publiée sur GitHub (dépôt public de Finanza, gratuit) : elle n'est retenue que si elle
est plus récente et que chaque valeur est plausible. Rien de personnel n'est envoyé. Ce qui se mesure se lit en direct :
inflation du pays (Eurostat), taux de la BCE, rendement passé des actions mondiales (Yahoo Finance)."""
from __future__ import annotations

import datetime as dt
import json
import re
import urllib.request
from pathlib import Path
from typing import Optional

EURO = {"FR", "BE", "LU", "DE", "ES", "IT", "PT", "NL", "AT", "IE", "FI", "GR"}
EUROSTAT = EURO | {"CH", "DK", "SE", "PL", "CZ", "NO"}        # pays dont Eurostat publie l'inflation (IPCH)

COUNTRIES = {
    "FR": ("France", "EUR"), "BE": ("Belgique", "EUR"), "LU": ("Luxembourg", "EUR"), "CH": ("Suisse", "CHF"),
    "DE": ("Allemagne", "EUR"), "ES": ("Espagne", "EUR"), "IT": ("Italie", "EUR"), "PT": ("Portugal", "EUR"),
    "NL": ("Pays-Bas", "EUR"), "AT": ("Autriche", "EUR"), "IE": ("Irlande", "EUR"), "FI": ("Finlande", "EUR"),
    "GR": ("Grèce", "EUR"), "DK": ("Danemark", "DKK"), "SE": ("Suède", "SEK"), "NO": ("Norvège", "NOK"),
    "PL": ("Pologne", "PLN"), "CZ": ("Tchéquie", "CZK"), "GB": ("Royaume-Uni", "GBP"), "US": ("États-Unis", "USD"),
    "CA": ("Canada", "CAD"), "MA": ("Maroc", "MAD"), "SN": ("Sénégal", "XOF"), "CI": ("Côte d'Ivoire", "XOF"),
}
TYPES = ("courant", "livret", "epargne", "bourse", "assurance_vie", "retraite", "crypto", "immobilier", "autre", "emprunt")
REMOTE = "https://raw.githubusercontent.com/Charly-IT/Finanza-public/main/src/finanza/regles_pays.json"
EQUITY_CAP = 7.0              # rendement long terme des actions mondiales retenu au plus (prudence)
MSCI_WORLD = "IWDA.AS"         # ETF MSCI World coté en euros depuis 2009 : sert à estimer le rendement des actions
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")

_BUNDLED = json.loads((Path(__file__).with_name("regles_pays.json")).read_text(encoding="utf-8"))
_LIVE: Optional[dict] = None   # copie plus récente lue sur GitHub


def _txt(v, n=400) -> str:
    if not isinstance(v, str) or len(v) > n:
        raise ValueError("Texte invalide.")
    return v


def validate(doc: dict) -> dict:
    """Vérifie un fichier de règles ; lève une erreur au moindre doute."""
    if not isinstance(doc, dict) or not _DATE.fullmatch(_txt(doc.get("version"), 10)) or not isinstance(doc.get("countries"), dict):
        raise ValueError("Règles illisibles.")
    for code, c in doc["countries"].items():
        if code not in COUNTRIES or not isinstance(c, dict):
            raise ValueError(code)
        for r in c.get("regulated", []):
            _txt(r["name"], 40)
            _txt(r.get("source", ""), 200)
            if not 0 <= float(r["rate"]) <= 20 or not _DATE.fullmatch(r["since"]) or (r.get("next") and not _DATE.fullmatch(r["next"])):
                raise ValueError(code)
        for t, x in (c.get("taxes") or {}).items():
            if t not in TYPES or ("rate" in x and not 0 <= float(x["rate"]) <= 60):
                raise ValueError(code)
            _txt(x.get("note", ""))
        for t, v in (c.get("drag") or {}).items():
            if t not in TYPES or not 0 <= float(v) <= 5:
                raise ValueError(code)
        for e in c.get("envelopes", []):
            _txt(e["name"], 60)
            _txt(e.get("note", ""), 200)
        for u in c.get("upcoming", []):
            if not _DATE.fullmatch(u["date"]):
                raise ValueError(code)
            _txt(u["text"], 300)
        for r in c.get("calendar", []):
            if not re.fullmatch(r"\d{2}-\d{2}", r["md"]):
                raise ValueError(code)
            dt.date(2027, *map(int, r["md"].split("-")))            # refuse aussi le 29 février
            for v, n in ((r["id"], 20), (r["text"], 160), (r.get("note", ""), 200)):
                _txt(v, n)
        for e in c.get("compare", []):
            for v, n in ((e["id"], 12), (e["name"], 40), (e.get("note", ""), 260)):
                _txt(v, n)
            if not e.get("info") and not 0 <= float(e["rate"]) <= 60:
                raise ValueError(code)
        for a in (c.get("aids") or {}).values():
            if not _DATE.fullmatch(a["since"]) or any(not 0 <= float(v) <= 5000 for k, v in a.items() if k != "since") or not a["bonus_from"] < a["smic"] < a["bonus_top"]:
                raise ValueError(code)
        g = c.get("gains") or {}
        if g and (g.get("method") not in ("moyen", "fifo", "lifo", "none") or not re.fullmatch(r"\d{2}-\d{2}", g.get("start", "01-01")) or not 0 <= int(g.get("carry", 0)) <= 99):
            raise ValueError(code)
        _txt(g.get("note", ""), 260)
        _txt(c.get("source", ""), 300)
    return doc


def rules() -> dict:
    return _LIVE if _LIVE and _LIVE["version"] > _BUNDLED["version"] else _BUNDLED


def refresh(db, fetch=None) -> str:
    """Relit les règles publiées (une fois par jour au plus). Renvoie la version retenue."""
    global _LIVE
    hit = db.cache_get("pays:regles", 86400)
    if hit is None:
        try:
            if fetch:
                raw = fetch(REMOTE)
            else:
                req = urllib.request.Request(REMOTE, headers={"User-Agent": "Finanza"})
                with urllib.request.urlopen(req, timeout=8) as r:
                    raw = r.read(300_000).decode("utf-8")
            hit = validate(json.loads(raw))
        except Exception:                                       # noqa: BLE001  hors ligne ou fichier douteux : on garde ce qu'on a
            hit = {}
        db.cache_set("pays:regles", hit)
    _LIVE = None
    if hit:
        try:
            _LIVE = validate(hit)
        except Exception:                                       # noqa: BLE001
            _LIVE = None
    return rules()["version"]


def country(code: Optional[str]) -> dict:
    code = (code or "FR").upper()
    if code not in COUNTRIES:
        code = "FR"
    name, cur = COUNTRIES[code]
    doc = rules()
    c = doc["countries"].get(code, {})
    today = dt.date.today().isoformat()
    reg = [dict(r) for r in c.get("regulated", [])]
    return {"code": code, "name": name, "currency": cur, "euro": code in EURO, "eurostat": code in EUROSTAT,
            "regulated": reg, "review_due": any(r.get("next") and r["next"] <= today for r in reg),
            "taxes": c.get("taxes") or None, "drag": c.get("drag") or {}, "envelopes": c.get("envelopes", []),
            "calendar": c.get("calendar", []), "compare": c.get("compare", []), "gains": c.get("gains") or {"method": "moyen"}, "aids": c.get("aids") or {},
            "upcoming": [u for u in c.get("upcoming", []) if u["date"] >= today],
            "tax_source": c.get("source"), "rules_version": doc["version"], "detailed": bool(c.get("taxes"))}


def countries() -> list[dict]:
    det = rules()["countries"]
    return [{"code": k, "name": v[0], "currency": v[1], "detailed": k in det}
            for k, v in sorted(COUNTRIES.items(), key=lambda x: x[1][0])]


def auto_rates(code: str, src=None, defaults: Optional[dict] = None) -> dict:
    """Taux annuels automatiques par type de compte : {type: {"rate", "source"}}. Un impôt annuel sur la valeur
    (box 3 aux Pays-Bas) est retiré du rendement."""
    c, out = country(code), {k: {"rate": v, "source": "valeur par défaut"} for k, v in (defaults or {}).items()}
    out["courant"] = {"rate": 0.0, "source": "pas d'intérêts"}
    out["autre"] = {"rate": 0.0, "source": "pas de rendement"}
    if c["regulated"]:
        r = c["regulated"][0]
        out["livret"] = {"rate": r["rate"], "source": f"{r['name']}, taux officiel depuis le {_fr(r['since'])}"}
    elif c["euro"] and src is not None and src.installed("bce"):
        try:
            out["livret"] = {"rate": float(src.ecb_rate()["rate"]), "source": "taux de dépôt de la BCE"}
        except Exception:                                   # noqa: BLE001  source en panne : valeur par défaut
            pass
    if src is not None and src.installed("yahoo"):
        try:
            r = src.cagr(MSCI_WORLD, 10)
            k = round(min(r, EQUITY_CAP), 2)               # une décennie faste ne se prolonge pas sur 20 ans : plafond prudent
            seen = f"actions mondiales : {r:.1f} % par an sur 10 ans".replace(".", ",")
            out["bourse"] = {"rate": k, "source": seen + (f", ramené à {EQUITY_CAP:g} % par prudence" if r > EQUITY_CAP else "")}
            out["retraite"] = {"rate": round(max(0.0, k - 1), 2), "source": f"{seen}, moins 1 point de frais"}
        except Exception:                                   # noqa: BLE001
            pass
    for t, d in c["drag"].items():
        if t in out:
            out[t] = {"rate": round(out[t]["rate"] - d, 2), "source": f"{out[t]['source']}, moins {d:g} % d'impôt annuel".replace(".", ",")}
    return out


def tax_rate(code: str, typ: str) -> Optional[float]:
    t = (country(code)["taxes"] or {}).get(typ)
    return float(t["rate"]) if t and "rate" in t else None


def account_rate(code: str, account: Optional[dict]) -> Optional[float]:
    """Impôt sur un gain sorti de ce compte. Un PEA a le sien, celui d'après cinq ans."""
    from .analyse.ligne import PEA
    if account and account["type"] == "bourse" and PEA.search(account["name"]):
        own = next((e for e in country(code).get("compare") or [] if e["id"] == "pea"), None)
        if own:
            return float(own["rate"])
    return tax_rate(code, account["type"] if account else "bourse")


def _fr(d: str) -> str:
    m = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
    y, mo, da = d.split("-")
    return f"{int(da)}{'er' if da == '01' else ''} {m[int(mo) - 1]} {y}"
