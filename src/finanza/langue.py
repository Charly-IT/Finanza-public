"""Textes qui partent du serveur sans passer par l'interface (notifications Windows et téléphone), dans la langue choisie.

Les traductions restent à un seul endroit, web/i18n.js : ses tables sont lues ici, avec les mêmes règles, réduites à ce dont
une notification a besoin (texte exact, nombres à leur place, phrases à trous, débuts de phrase, puis phrase par phrase)."""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Optional

SRC = Path(__file__).parent / "web" / "i18n.js"
LANGS = ("en", "es", "de", "it", "pt", "nl")
NUM = re.compile(r"\d+(?:[ .,/:]\d+)*")
SENT = re.compile(r"(?<=[.?]) (?=\S)")
DATE = re.compile(r"(\d+)(?:er)? (janvier|février|mars|avril|mai|juin|juillet|août|septembre|octobre|novembre|décembre)( \d{4})?")
MONTHS = {"fr": "janvier février mars avril mai juin juillet août septembre octobre novembre décembre",
          "en": "January February March April May June July August September October November December",
          "es": "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre",
          "de": "Januar Februar März April Mai Juni Juli August September Oktober November Dezember",
          "it": "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre",
          "pt": "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro",
          "nl": "januari februari maart april mei juni juli augustus september oktober november december"}
OPEN = re.compile(r'^(?:const (I18N\w*) = \{|"(\w\w)": \{|([TMPHS]): \{)(.*)$')


@lru_cache(maxsize=1)
def _tables() -> dict:
    """{(table, langue, partie): {français: traduction}} : une paire par ligne dans le fichier, ou toute la partie sur une ligne."""
    out: dict = {}
    name = lang = part = ""
    for line in SRC.read_text(encoding="utf-8").splitlines():
        m = OPEN.match(line)
        if m:
            if m[1]:
                name, lang, part = m[1], "", ""
            elif m[2]:
                lang, part = m[2], ""
            else:
                part = m[3]
            if m[4].strip():                                     # partie écrite sur une seule ligne
                try:
                    v, _ = json.JSONDecoder().raw_decode("{" + m[4])
                except ValueError:
                    continue
                for k, x in v.items():
                    out.setdefault((name, k, "") if isinstance(x, dict) else (name, lang, part), {}).update(x if isinstance(x, dict) else {k: x})
        elif line.startswith('"') and name:
            try:
                out.setdefault((name, lang, part), {}).update(json.loads("{" + line.rstrip().rstrip(",") + "}"))
            except ValueError:
                pass
    return out


@lru_cache(maxsize=len(LANGS))
def _lang(lang: str) -> dict:
    t = _tables()
    get = lambda *k: t.get(k, {})  # noqa: E731
    holes = []
    for fr, tr in get("I18N_Y", lang, "M").items():
        parts = re.split(r"\{(\d)\}", fr)
        rx = "".join("(.+?)" if i % 2 else re.escape(p) for i, p in enumerate(parts))
        holes.append((sum(map(len, parts[::2])), re.compile(rx), parts[1::2], tr))
    x, y = get("I18N_X", lang, "T"), get("I18N_Y", lang, "T")
    return {"exact": {**(get("I18N", "en", "") if lang != "en" else {}), **y, **x, **get("I18N", lang, "")},
            "num": {**y, **get("I18N_T", "", ""), **x},
            "start": {**get("I18N_Y", lang, "P"), **get("I18N_P", "", ""), **get("I18N_X", lang, "P")},
            "holes": sorted(holes, key=lambda h: -h[0]), "words": get("I18N_W", lang, ""),
            "guess": (get("I18N_X", lang, "S") or get("I18N_S", "", ""))["estime"], "lang": lang}


def _date(m: re.Match, lang: str) -> str:
    """« 5 janvier » ou « 5 janvier 2027 », comme l'interface l'écrit dans cette langue."""
    month, year = MONTHS[lang].split()[MONTHS["fr"].split().index(m[2])], (m[3] or "").strip()
    de = " de " if lang in ("es", "pt") else " "
    return m[1] + ("." if lang == "de" else "") + de + month + (de + year if year else "")


def tr(text: str, lang: str) -> str:
    """Le texte dans la langue demandée ; ce qui n'a pas de traduction (nom d'un compte, montant) reste tel quel."""
    if lang not in LANGS or not text.strip():
        return text
    k = re.sub(r"\s+", " ", text.replace("\u00a0", " ").replace("\u202f", " ")).strip()
    return _tr(k, _lang(lang)) or text


def _tr(k: str, t: dict) -> Optional[str]:
    if k in t["exact"]:
        return t["exact"][k]
    m = DATE.fullmatch(k)
    if m:
        return _date(m, t["lang"])
    m = re.fullmatch(r"dans (\d+) jours", k)
    if m:
        return t["words"]["days"].replace("{n}", m[1])
    v = t["num"].get(NUM.sub("#", k))
    if v is not None:
        nums = iter(NUM.findall(k))
        return re.sub("#", lambda _: next(nums, ""), v)
    whole = lambda sep, cut: sep.join(_tr(p, t) or p for p in cut)  # noqa: E731
    for _, rx, ids, v in t["holes"]:
        m = rx.fullmatch(k)
        if m:
            if any(SENT.search(g) for g in m.groups()):
                return whole(" ", SENT.split(k))
            return re.sub(r"\{(\d)\}", lambda h: _tr(m[ids.index(h[1]) + 1], t) or m[ids.index(h[1]) + 1], v)
    cut = SENT.split(k)
    if len(cut) > 1 and all(_tr(p, t) for p in cut):
        return whole(" ", cut)
    for p, v in t["start"].items():
        if k.startswith(p) and len(k) > len(p):
            return v + (_tr(k[len(p):], t) or k[len(p):])
    m = re.fullmatch(r"(.+) \(date estimée\)(\.?)", k)
    if m:
        return (_tr(m[1], t) or m[1]) + t["guess"] + m[2]
    if len(cut) > 1:
        return whole(" ", cut)
    if " · " in k:
        return whole(" · ", k.split(" · "))
    if re.search(r"[^.\s]\.$", k):
        v = _tr(k[:-1], t)
        return v and v + "."
    return None
