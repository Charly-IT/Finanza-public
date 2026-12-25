"""Veille : les titres de l'actualité économique du pays et des sociétés suivies ou détenues.

Source : le flux public de Google Actualités, pour un usage personnel. Finanza n'en garde que le titre, la source, la date
et le lien ; l'article s'ouvre chez son éditeur. Une étiquette signale les mots positifs ou négatifs d'un titre : c'est
une aide au tri, pas une prévision."""
from __future__ import annotations

import datetime as dt
import email.utils
import hashlib
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET

from .sources import SourceError

BASE = "https://news.google.com/rss"
EDITIONS = {("fr", "FR"), ("fr", "BE"), ("fr", "CH"), ("fr", "CA"), ("fr", "MA"), ("fr", "SN"), ("nl", "BE"), ("nl", "NL"), ("de", "DE"), ("de", "AT"), ("de", "CH"),
            ("en", "GB"), ("en", "US"), ("en", "CA"), ("en", "IE"), ("es", "ES"), ("it", "IT"), ("pt", "PT")}
HOME = {"fr": "FR", "en": "GB", "es": "ES", "de": "DE", "it": "IT", "pt": "PT", "nl": "NL"}
STOCK = {"fr": "bourse", "en": "stock", "es": "bolsa", "de": "Aktie", "it": "borsa", "pt": "bolsa", "nl": "aandeel"}
GOOD = ("record", "releve ses previsions", "releve son objectif", "depasse les attentes", "contrat", "rachat d'actions", "bondit", "s'envole", "grimpe", "progresse",
        "beats", "raises guidance", "upgrade", "surges", "jumps", "soars", "buyback", "wins", "rekord", "steigt", "hebt prognose", "sube", "dispara", "supera", "sale", "vola", "sobe", "stijgt")
BAD = ("chute", "plonge", "recule", "avertissement", "abaisse", "enquete", "amende", "proces", "plainte", "licenciements", "faillite", "fraude", "decoit", "droits de douane", "cyberattaque", "crise",
       "falls", "plunges", "slumps", "cuts guidance", "downgrade", "lawsuit", "probe", "layoffs", "bankruptcy", "fraud", "misses", "recall", "tariffs", "sturzt", "fallt", "gewinnwarnung",
       "cae", "cai", "desploma", "crolla", "perde", "multa", "daalt", "keldert", "boete")
GRAVE = ("avertissement sur", "profit warning", "gewinnwarnung", "abaisse ses previsions", "abaisse ses objectifs", "cuts guidance", "lowers guidance", "cuts forecast",
         "faillite", "redressement judiciaire", "bankruptcy", "insolvenz", "quiebra", "fallimento", "falencia", "faillissement", "fraude", "fraud", "betrug", "frode")
NAME_NOISE = re.compile(r"\b(s\.?a\.?|s\.?e\.?|n\.?v\.?|plc|inc\.?|corp(?:oration)?\.?|ltd\.?|ag|se|company|holdings?|group|groupe|co\.?|ucits|etf|acc|dist|cl(?:ass)? [a-c]|com)\b\.?,?", re.I)


DERIV = re.compile(r"\b(?:CALL|PUT|Warrants?|Turbos?|Optionsschein|Knock-?out)\b|\bEuropean Stock O|^.*\bCours Action\b.*\bCotation\b")       # fiches de produits et de cotation, pas des actualités


def _words(title: str) -> set:
    return {w for w in re.findall(r"\w+", _plain(title)) if len(w) > 3}


def _plain(s: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFKD", s.lower().replace("’", "'")) if not unicodedata.combining(c))


def tone(title: str) -> str:
    t = _plain(title)
    hit = lambda ws: sum(1 for w in ws if re.search(r"(?<!\w)" + re.escape(w) + r"s?(?!\w)", t))  # noqa: E731
    g, b = hit(GOOD), hit(BAD)
    return "good" if g > b else "bad" if b > g else ""


def short_name(name: str) -> str:
    s = re.sub(r"\(.*?\)", " ", name or "")
    s = re.sub(r"[^\w&.' -]", " ", NAME_NOISE.sub(" ", s))
    return " ".join(s.split()[:3]).strip(" .-'")


GENERIC = {"societe", "compagnie", "credit", "banque", "banco", "banca", "bank", "deutsche", "general", "american", "united", "first", "national", "royal", "air", "the", "les", "new"}


def search_name(name: str) -> str:
    """Le nom qu'emploie la presse : « LVMH » plutôt que « LVMH Moët Hennessy », mais « Air Liquide » en entier."""
    w = name.split()
    return " ".join(w[:2]) if w and (_plain(w[0]) in GENERIC or len(w[0]) < 4) else w[0] if w else ""


def about(title: str, name: str) -> bool:
    """Le titre parle-t-il vraiment de la société ? Google rapproche aussi des articles qui ne la citent qu'au passage."""
    return re.search(r"(?<!\w)" + re.escape(_plain(search_name(name))) + r"(?!\w)", _plain(title)) is not None


def read_feed(xml: str, now: float) -> list[dict]:
    try:
        root = ET.fromstring(xml)
    except ET.ParseError:
        raise SourceError("Réponse illisible de Google Actualités.")
    out = []
    for it in root.iter("item"):
        title, link, src = (it.findtext("title") or "").strip(), (it.findtext("link") or "").strip(), (it.findtext("source") or "").strip()
        if not title or not link.startswith("https://") or DERIV.search(title):
            continue
        if src and title.endswith(" - " + src):
            title = title[:-len(src) - 3].strip()
        try:
            at = int(email.utils.parsedate_to_datetime(it.findtext("pubDate")).timestamp())
        except (TypeError, ValueError):
            at = int(now)
        out.append({"id": hashlib.sha1(_plain(title).encode()).hexdigest()[:14], "title": title[:240], "link": link, "source": src[:60], "at": min(at, int(now)), "tone": tone(title)})
    return out


def distinct(items: list[dict]) -> list[dict]:
    """La même dépêche reprise par plusieurs journaux n'est gardée qu'une fois."""
    seen: list = []
    kept = []
    for x in items:
        w = _words(x["title"])
        if any(len(w & v) >= 0.7 * max(1, min(len(w), len(v))) and len(w & v) >= 3 for v in seen):
            continue
        seen.append(w)
        kept.append(x)
    return kept


class News:
    def __init__(self, db, sources, ws, accounts, analyse, ai=None):
        self.db, self.src, self.ws, self.acc, self.ana, self.ai = db, sources, ws, accounts, analyse, ai

    def _edition(self) -> str:
        p = self.ws.profile()
        lang = p["lang"]
        c = p["country"] if (lang, p["country"]) in EDITIONS else HOME[lang]
        return urllib.parse.urlencode({"hl": lang, "gl": c, "ceid": f"{c}:{lang}"})

    def companies(self) -> list[dict]:
        """Sociétés détenues puis suivies (les fonds et indices ne donnent pas d'actualité utile)."""
        out, seen = [], set()
        held = [{"ticker": x["symbol"], "name": x.get("name"), "held": True} for a in self.acc.list() for x in a.get("positions") or [] if x["kind"] == "bourse"]
        for w in held + self.ana._watch():
            t = w["ticker"]
            if t in seen or t.startswith("^") or "=" in t or re.search(r"\b(etf|ucits|msci|index|fund)\b", w.get("name") or "", re.I):
                continue
            seen.add(t)
            n = short_name(w.get("name") or "")
            if len(n) > 1 and n.upper() != t:
                out.append({"ticker": t, "name": n, "held": bool(w.get("held"))})
        return out[:12]

    def list(self) -> dict:
        ed, lang, now = self._edition(), self.ws.profile()["lang"], time.time()
        comps = self.companies()
        jobs = [(None, f"{BASE}/headlines/section/topic/BUSINESS?{ed}")]
        for c in comps:
            jobs.append((c, f"{BASE}/search?{urllib.parse.urlencode({'q': chr(34) + search_name(c['name']) + chr(34) + ' ' + STOCK[lang] + ' when:7d'})}&{ed}"))
        items, ids, err = [], set(), None
        for c, url in jobs:
            try:
                got = read_feed(self.src.text("news", url, 3600), now)
            except SourceError as e:
                err = str(e)
                continue
            got = [x for x in got if c is None or about(x["title"], c["name"])]
            for x in sorted(got, key=lambda x: -x["at"])[:12 if c is None else 5]:
                if x["id"] in ids or now - x["at"] > 10 * 86400:
                    continue
                ids.add(x["id"])
                items.append({**x, "ticker": c["ticker"] if c else None, "company": c["name"] if c else None, "held": bool(c and c["held"])})
        if err and not items:
            raise SourceError(err)
        items = distinct(sorted(items, key=lambda x: -x["at"]))
        b = self.db.kv_get("veille_resume", None)
        return {"items": items, "companies": comps, "brief": b if b and b.get("lang") == lang else None, "ai": bool(self.ai and self.ai.usable())}

    def company(self, ticker: str) -> dict:
        """Les titres du mois sur une société, pour sa fiche. Vide pour un fonds ou un indice."""
        a = self.ana._cached(ticker.upper()) or {}
        n, lang = short_name(a.get("name") or ""), self.ws.profile()["lang"]
        if a.get("quote_type") != "EQUITY" or len(n) < 2:
            return {"items": []}
        url = f"{BASE}/search?{urllib.parse.urlencode({'q': chr(34) + search_name(n) + chr(34) + ' ' + STOCK[lang] + ' when:30d'})}&{self._edition()}"
        got = [x for x in read_feed(self.src.text("news", url, 3600), time.time()) if about(x["title"], n)]
        return {"items": distinct(sorted(got, key=lambda x: -x["at"]))[:12]}

    def mood(self, ticker: str, name: str) -> dict:
        """Titres de la semaine sur une société : combien de favorables, et une nouvelle grave s'il y en a une. Vide sans la source d'actualités."""
        lang, n = self.ws.profile()["lang"], short_name(name)
        if not self.src.installed("news") or len(n) < 2:
            return {}
        url = f"{BASE}/search?{urllib.parse.urlencode({'q': chr(34) + search_name(n) + chr(34) + ' ' + STOCK[lang] + ' when:7d'})}&{self._edition()}"
        try:
            got = [x for x in read_feed(self.src.text("news", url, 6 * 3600), time.time()) if about(x["title"], n)]
        except SourceError:
            return {}
        grave = [x["title"] for x in got if any(re.search(r"(?<!\w)" + w + r"(?!\w)", _plain(x["title"])) for w in GRAVE)]
        good = sum({"good": 1, "bad": -1}.get(x["tone"], 0) for x in distinct(got))
        return {"good": max(0, good), "bad": grave[0] if len(grave) > 1 else None}     # un seul titre ne suffit pas : les mots trompent parfois

    def brief(self) -> dict:
        lst = self.list()
        if not lst["items"]:
            raise ValueError("Aucun titre à résumer pour l'instant.")
        lang = self.ws.profile()["lang"]
        b = {**self.ai.brief(lst["items"], lang), "lang": lang, "day": dt.date.today().isoformat()}
        self.db.kv_set("veille_resume", b)
        return b

    def daily(self) -> None:
        """Tâche de fond : un résumé chaque jour, à partir de 7 h, si l'IA locale est prête."""
        if not self.src.installed("news") or not self.ai or dt.datetime.now().hour < 7:
            return
        b = self.db.kv_get("veille_resume", None) or {}
        if b.get("day") != dt.date.today().isoformat() and self.ai.usable():
            self.brief()
