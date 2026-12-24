"""Marchés : peur et avidité des actions, taux américains, zone euro et agenda de la semaine.

Tout vient de sources publiques gratuites ; rien de personnel ne part de ce PC, hormis les codes des indices demandés à Yahoo.
L'indice de peur des actions est calculé ici : six mesures connues du marché américain, chacune située par rapport à ses douze derniers
mois. Il dit l'humeur du moment, pas ce que fera le marché."""
from __future__ import annotations

import csv
import datetime as dt
import html
import io
import re
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

from . import pays
from .sources import SourceError

YEAR = 252                                                      # séances dans une année de bourse
SYMBOLS = ("^GSPC", "^VIX", "TLT", "IEF", "HYG", "RSP")         # S&P 500, volatilité, obligations d'État longues et moyennes, obligations risquées, S&P équipondéré
PARTS = (("elan", "Élan du S&P 500"), ("calme", "Calme du marché"), ("refuge", "Actions face aux obligations"),
         ("credit", "Goût du risque sur le crédit"), ("largeur", "Hausse partagée"), ("sommet", "Proximité du plus haut"))
LABELS = ((25, "Peur extrême"), (45, "Peur"), (56, "Neutre"), (76, "Avidité"), (101, "Avidité extrême"))
CURVE = (("1 Mo", "1 m"), ("3 Mo", "3 m"), ("6 Mo", "6 m"), ("1 Yr", "1 a"), ("2 Yr", "2 a"), ("5 Yr", "5 a"), ("10 Yr", "10 a"), ("30 Yr", "30 a"))
ESTR_GAP = 0.07                                                 # l'€STR se tient un peu sous le taux de dépôt de la BCE
GIANT = 100e9                                                   # capitalisation à partir de laquelle des résultats intéressent tout le monde


# ================= Peur et avidité =================
def _label(v: float) -> str:
    return next(name for top, name in LABELS if v < top)


def _place(window: list[float]) -> float:
    """Rang de la dernière valeur dans sa fenêtre, de 0 (la plus basse) à 100 (la plus haute)."""
    v = window[-1]
    return 100 * (sum(x < v for x in window) + 0.5 * sum(x == v for x in window)) / len(window)


def fear_index(x: dict[str, list[float]]) -> dict:
    """`x` : clôtures alignées de SYMBOLS, au moins deux ans, de la plus ancienne à la plus récente."""
    sp, vix, tlt, ief, hyg, rsp = (x[k] for k in SYMBOLS)
    n = len(sp)
    if n < 2 * YEAR:
        raise SourceError("Historique des indices trop court.")
    rows: dict[str, list[float]] = {k: [] for k, _ in PARTS}
    for i in range(YEAR, n):
        def back(a, k=20):
            return a[i] / a[i - k] - 1
        rows["elan"].append(sp[i] / (sum(sp[i - 124:i + 1]) / 125) - 1)
        rows["calme"].append(1 - vix[i] / (sum(vix[i - 49:i + 1]) / 50))
        rows["refuge"].append(back(sp) - back(tlt))
        rows["credit"].append(back(hyg) - back(ief))
        rows["largeur"].append(back(rsp) - back(sp))
        rows["sommet"].append(sp[i] / max(sp[i - YEAR + 1:i + 1]) - 1)
    m = n - YEAR

    def at(ago: int) -> Optional[dict]:
        j = m - ago
        return {k: _place(v[max(0, j - YEAR):j]) for k, v in rows.items()} if j >= YEAR // 2 else None

    def mean(ago: int) -> Optional[int]:
        p = at(ago)
        return round(sum(p.values()) / len(p)) if p else None
    now, parts = mean(0), at(0)
    return {"value": now, "label": _label(now), "day": mean(1), "week": mean(5), "month": mean(21), "year": mean(YEAR - 1),
            "parts": [{"id": k, "name": name, "value": round(parts[k])} for k, name in PARTS]}


# ================= Agenda =================
PLACES = {"United States": "US", "Euro Zone": "EU", "Euro Area": "EU", "France": "FR", "Germany": "DE", "United Kingdom": "GB", "China": "CN", "Japan": "JP",
          "Switzerland": "CH", "Canada": "CA", "Spain": "ES", "Italy": "IT", "Netherlands": "NL", "Belgium": "BE", "Portugal": "PT", "Ireland": "IE", "Austria": "AT"}
SHOWN = {"US", "EU", "FR", "DE", "GB", "CN", "JP"}               # suivies pour tout le monde ; le pays de l'utilisateur s'y ajoute
FF_PLACES = {"USD": "US", "EUR": "EU", "GBP": "GB", "JPY": "JP", "CNY": "CN", "CHF": "CH", "CAD": "CA"}
KEYS = re.compile(r"CPI|Inflation|GDP|Payroll|Unemployment|Interest Rate|Rate Decision|Fed|ECB|PMI|Retail Sales|PCE|Jobless|Consumer Confidence|ISM", re.I)
NOISE = re.compile(r"Philly Fed (?!Manufacturing)|KC Fed (?!Manufacturing)|Fed's Balance Sheet|Reserve Balances|4-Week Avg|n\.s\.a|Business Conditions|CAPEX|"
                   r"Prices Paid|New Orders|Employment$|Capital Expenditure|External Demand|GDP Price Index|Inflation Letter|Marginal Lending|Monetary Policy Statement|Private Consumption|YTD|ex Tobacco|GDPNow|"
                   r"Financial Stability|Vice Chair|^(?!.*(Fed Chair|ECB President)).*Speaks$", re.I)
MAJOR = re.compile(r"\bCPI\b|Nonfarm Payrolls|Non-Farm Employment|Rate Decision|Interest Rate|Federal Funds Rate|Refinancing Rate|\bGDP\b|\bPCE\b|"
                   r"Unemployment Rate|ISM Manufacturing|Retail Sales|Fed Chair|ECB President|FOMC", re.I)
# Noms français des statistiques ; les autres langues gardent le nom anglais, celui de la source
FRENCH = tuple((re.compile(p, re.I), r) for p, r in (
    (r"^Fed Chair (?:\w+ )?(\w+) Speaks$", r"Discours de la présidence de la Fed (\1)"), (r"^ECB President (?:\w+ )?(\w+) Speaks$", r"Discours de la présidence de la BCE (\1)"),
    (r"^BOJ Gov (\w+) Speaks$", r"Discours de la Banque du Japon (\1)"), (r"^BOE Gov (\w+) Speaks$", r"Discours de la Banque d'Angleterre (\1)"),
    (r"^SNB (?:\w+ )*(\w+) Speaks$", r"Discours de la Banque nationale suisse (\1)"), (r"^BOC Gov (\w+) Speaks$", r"Discours de la Banque du Canada (\1)"),
    (r"ECB Press Conference", "Conférence de presse de la BCE"), (r"FOMC Press Conference", "Conférence de presse de la Fed"),
    (r"^(?:.* )?(\w+) Speaks$", r"Discours de \1"), (r"Initial Jobless Claims|^Unemployment Claims$|Claimant Count", "Inscriptions au chômage"),
    (r"Continuing Jobless Claims", "Chômeurs indemnisés"), (r"Nonfarm Payrolls|^Non-Farm Employment", "Créations d'emplois"), (r"Employment Change", "Créations d'emplois"),
    (r"Unemployment Rate", "Taux de chômage"), (r"Core CPI", "Inflation sous-jacente"), (r"CPI", "Inflation"), (r"Core PCE", "Inflation PCE sous-jacente"), (r"PCE", "Inflation PCE"),
    (r"Inflation Expectations", "Anticipations d'inflation"), (r"GDP", "Croissance (PIB)"), (r"Core Retail Sales", "Ventes au détail hors auto"), (r"Retail Sales", "Ventes au détail"),
    (r"Consumer Confidence|Consumer Sentiment", "Confiance des ménages"),
    (r"Rate Decision|Interest Rate|Federal Funds Rate|Refinancing Rate|Official Bank Rate|Policy Rate|Cash Rate", "Décision de taux"), (r"FOMC Meeting Minutes", "Compte rendu de la Fed"),
    (r"ISM Manufacturing", "ISM industrie"), (r"ISM (?:Non-Manufacturing|Services)", "ISM services"), (r"Manufacturing PMI", "PMI industrie"), (r"Services PMI", "PMI services"),
    (r"Composite PMI", "PMI composite"), (r"Phil\w+ Fed Manufacturing", "Industrie à Philadelphie"), (r"KC Fed Manufacturing", "Industrie à Kansas City"), (r"Empire State", "Industrie à New York"),
    (r"Average Hourly Earnings", "Salaire horaire moyen"), (r"Average Earnings Index|Wage Price Index", "Salaires"), (r"Core PPI", "Prix à la production sous-jacents"), (r"PPI", "Prix à la production"),
    (r"Building Permits", "Permis de construire"), (r"Existing Home Sales", "Ventes de logements anciens"), (r"New Home Sales", "Ventes de logements neufs"),
    (r"Pending Home Sales", "Promesses de vente de logements"), (r"Core Durable Goods", "Biens durables hors transport"), (r"Durable Goods", "Commandes de biens durables"),
    (r"Trade Balance", "Balance commerciale"), (r"Industrial Production", "Production industrielle"), (r"Ifo Business Climate", "Climat des affaires Ifo"),
    (r"ZEW Economic Sentiment", "Moral des investisseurs ZEW"), (r"JOLTS", "Offres d'emploi"), (r"Balance of Trade", "Balance commerciale")))
FLASH = {"Prelim": "1re estimation", "Flash": "flash", "Revised": "révisé", "Final": "final"}
NATION = {"French": "France", "German": "Allemagne", "Italian": "Italie", "Spanish": "Espagne"}


def french(title: str) -> str:
    """Nom français d'une statistique, avec sa période et son pays ; le nom d'origine s'il n'est pas connu."""
    name = next((m.expand(rep) if "\\" in rep else rep for rx, rep in FRENCH if (m := rx.search(title))), None)
    if name is None:
        return title
    per = re.search(r"\(?\b(MoM|YoY|QoQ|[mqy]/[mqy])\b\)?", title, re.I)
    if per:
        name += " " + {"mom": "sur un mois", "m/m": "sur un mois", "yoy": "sur un an", "y/y": "sur un an", "qoq": "sur un trimestre", "q/q": "sur un trimestre"}.get(per.group(1).lower(), "")
    first = title.split()[0]
    if first in FLASH:
        name += f" ({FLASH[first]})"
    nation = next((v for k, v in NATION.items() if re.search(rf"\b{k}\b", title)), None)
    return (name + (f" · {nation}" if nation else "")).strip()


def _new_york(d: dt.date) -> dt.timezone:
    """Heure de New York à cette date (heure d'été du 2e dimanche de mars au 1er dimanche de novembre)."""
    mar, nov = dt.date(d.year, 3, 1), dt.date(d.year, 11, 1)
    start = mar + dt.timedelta(days=(6 - mar.weekday()) % 7 + 7)
    end = nov + dt.timedelta(days=(6 - nov.weekday()) % 7)
    return dt.timezone(dt.timedelta(hours=-4 if start <= d < end else -5))


def _clean(v) -> str:
    return html.unescape(str(v or "")).replace("\xa0", " ").strip()


def _num(v) -> Optional[float]:
    try:
        return float(re.sub(r"[^0-9.\-]", "", str(v)))
    except ValueError:
        return None


class Markets:
    def __init__(self, db, sources, analyse, accounts, workspace):
        self.db, self.src, self.ana, self.acc, self.ws = db, sources, analyse, accounts, workspace

    # --- peur et avidité ----------------------------------------------------------------------------
    def fear(self) -> dict:
        hit = self.db.cache_get("marches:peur", 3 * 3600)
        if hit:
            return hit
        with ThreadPoolExecutor(3) as ex:
            got = list(ex.map(lambda s: self.ana.y.prices(s, "3y"), SYMBOLS))
        by = [dict(zip(p.dates, p.close)) for p in got]
        days = sorted(set.intersection(*(set(d) for d in by)))
        out = {**fear_index({s: [d[k] for k in days] for s, d in zip(SYMBOLS, by)}), "at": days[-1]}
        self.db.cache_set("marches:peur", out)
        return out

    # --- taux américains ------------------------------------------------------------------------------
    def rates(self) -> dict:
        year = dt.date.today().year

        def rows(y: int) -> list[dict]:
            url = f"https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rate-archives/par-yield-curve-rates-{y}.csv"
            r = list(csv.DictReader(io.StringIO(self.src.text("tresor", url, 6 * 3600))))
            return r if r and "Date" in r[0] else []
        try:
            all_ = rows(year)
        except SourceError:
            all_ = []                                           # tout début janvier : le fichier de l'année n'existe pas encore
        if len(all_) < 22:
            all_ += rows(year - 1)
        if not all_:
            raise SourceError("Courbe des taux introuvable sur le site du Trésor américain.")
        last, before = all_[0], all_[min(len(all_) - 1, 21)]
        t = {k: _num(last.get(k)) for k, _ in CURVE}
        gap = lambda a, b: round(t[a] - t[b], 2) if t[a] is not None and t[b] is not None else None  # noqa: E731
        return {"date": dt.datetime.strptime(last["Date"], "%m/%d/%Y").date().isoformat(), "curve": [{"name": n, "value": t[k]} for k, n in CURVE if t[k] is not None],
                "ten": t["10 Yr"], "ten_month": _num(before.get("10 Yr")), "gap_2y": gap("10 Yr", "2 Yr"), "gap_3m": gap("10 Yr", "3 Mo")}

    # --- zone euro ---------------------------------------------------------------------------------------
    def _home(self) -> dict:
        return pays.country(self.ws.profile()["country"])

    def _prices(self, c: dict) -> Optional[dict]:
        return self.src.inflation({"GR": "EL"}.get(c["code"], c["code"])) if c["eurostat"] else None

    def zone(self) -> dict:
        """Inflation de la zone euro et du pays. Le taux de la BCE est demandé à part : son service est parfois lent."""
        c = self._home()
        zone, home = self.src.inflation("EA"), self._prices(c)
        return {"country": c["name"], "zone": zone["last"], "home": home["last"] if home else None}

    def savings(self) -> dict:
        """Taux de la BCE et, en France, estimation du prochain taux du Livret A."""
        c, r = self._home(), self.src.ecb_rate()
        reg = next((x for x in c["regulated"] if x["name"] == "Livret A"), None)
        est = None
        if reg:
            try:
                est = self._livret(r["series"], self._prices(c)["series"])
            except SourceError:
                pass
        return {**{k: r[k] for k in ("rate", "since", "next")}, "livret": {"rate": reg["rate"], "next": reg.get("next"), "estimate": est} if reg else None}

    def warm(self) -> None:
        """Tâche de fond : garde le taux de la BCE sous la main."""
        if self.src.installed("bce"):
            try:
                self.src.ecb_rate()
            except SourceError:
                pass

    @staticmethod
    def _livret(rates: list[dict], prices: list[dict], today: Optional[dt.date] = None) -> Optional[float]:
        """Formule officielle : moyenne, sur six mois, du taux interbancaire (€STR) et de l'inflation, arrondie au dixième, 0,5 % au moins."""
        today = today or dt.date.today()
        days = [(today - dt.timedelta(days=i)).isoformat() for i in range(182)]
        level = [max((r for r in rates if r["date"] <= d), key=lambda r: r["date"], default=None) for d in days]
        level = [r["value"] for r in level if r]
        last = [p["value"] for p in prices[-6:]]
        if not level or len(last) < 6:
            return None
        return max(0.5, round((sum(level) / len(level) - ESTR_GAP + sum(last) / 6) / 2 + 1e-9, 1))

    # --- agenda ---------------------------------------------------------------------------------------------
    def _nasdaq(self, what: str, day: dt.date) -> Optional[list[dict]]:
        old = day < dt.date.today()
        try:
            d = (self.src._call("nasdaq", f"https://api.nasdaq.com/api/calendar/{what}?date={day.isoformat()}", 86400 if old else 3 * 3600) or {}).get("data") or {}
        except SourceError:
            if not self.src.installed("nasdaq"):
                raise
            return None                                         # un jour qui manque n'efface pas les autres
        return ((d.get("calendar") or {}).get("rows") if what == "dividends" else d.get("rows")) or []

    @staticmethod
    def _events(day: dt.date, rows: list[dict]) -> list[dict]:
        """Statistiques Nasdaq d'un jour, à l'heure de ce PC (le site donne l'heure de New York)."""
        out: dict = {}
        for r in rows:
            code, title = PLACES.get(r.get("country")), _clean(r.get("eventName"))
            if not code or not KEYS.search(title) or NOISE.search(title):
                continue
            m, when = re.fullmatch(r"(\d{1,2}):(\d{2})", _clean(r.get("gmt"))), None
            if m:
                when = dt.datetime(day.year, day.month, day.day, int(m[1]), int(m[2]), tzinfo=_new_york(day)).astimezone()
            vals = {"actual": _clean(r.get("actual")), "forecast": _clean(r.get("consensus")), "previous": _clean(r.get("previous"))}
            k = (when, code, title)
            if k in out:                                         # la même statistique en deux mesures (mois, an) : une seule ligne
                for n, v in vals.items():
                    if v:
                        out[k][n] = f"{out[k][n]} / {v}" if out[k][n] else v
                continue
            out[k] = {"date": when.date().isoformat() if when else day.isoformat(), "time": when.strftime("%H:%M") if when else None, "code": code,
                      "name": french(title), "en": title, "major": bool(MAJOR.search(title)), **vals}
        return list(out.values())

    def _forex(self) -> list[dict]:
        """Forex Factory : les statistiques importantes de la semaine en cours, bien datées."""
        out = []
        for r in self.src._call("forexfactory", "https://nfs.faireconomy.media/ff_calendar_thisweek.json", 3 * 3600) or []:
            code, title = FF_PLACES.get(r.get("country")), _clean(r.get("title"))
            if not code or r.get("impact") not in ("High", "Medium") or re.search(r"Price Index q/q|Inflation Letter|Monetary Policy Statement|Marginal Lending", title):
                continue
            try:
                when = dt.datetime.fromisoformat(r["date"]).astimezone()
            except (KeyError, TypeError, ValueError):
                continue
            timed = when.strftime("%H:%M") != "00:00"
            out.append({"date": when.date().isoformat(), "time": when.strftime("%H:%M") if timed else None, "code": code, "name": french(title), "en": title,
                        "major": r["impact"] == "High" or bool(MAJOR.search(title)), "actual": "", "forecast": _clean(r.get("forecast")), "previous": _clean(r.get("previous"))})
        return out

    @staticmethod
    def _published(rows: list[dict], known: list[dict]) -> None:
        """Ajoute le chiffre publié, lu chez Nasdaq : même zone, même heure, un mot en commun."""
        words = lambda s: set(re.findall(r"[a-z]{3,}", s.lower())) - {"the", "and", "change", "index"}  # noqa: E731
        for x in rows:
            for e in known:
                zone = "EU" if e["code"] in ("FR", "DE", "ES", "IT") else e["code"]
                if zone == x["code"] and (e["date"], e["time"]) == (x["date"], x["time"]) and words(x["en"]) & words(e["en"]):
                    x.update({k: e[k] or x[k] for k in ("actual", "forecast", "previous")})
                    break

    def agenda(self, week: str = "") -> dict:
        """Du lundi au vendredi : statistiques, résultats et dividendes, à l'heure de ce PC."""
        today = dt.date.today()
        try:
            ref = dt.date.fromisoformat(week) if week else today + dt.timedelta(days=(7 - today.weekday()) if today.weekday() > 4 else 0)
        except ValueError:
            raise ValueError("Semaine invalide.")
        if abs((ref - today).days) > 180:
            raise ValueError("L'agenda couvre six mois autour d'aujourd'hui.")
        monday = ref - dt.timedelta(days=ref.weekday())
        days = [monday + dt.timedelta(days=i) for i in range(5)]
        with ThreadPoolExecutor(5) as ex:
            got = list(ex.map(lambda a: self._nasdaq(*a), [(w, d) for w in ("economicevents", "earnings", "dividends") for d in days]))
        econ, earn, divs = got[:5], got[5:10], got[10:]
        same = [i > 0 and econ[i] and econ[i] == econ[i - 1] for i in range(5)]             # Nasdaq répète parfois la veille : jour inconnu
        events = [e for d, rows, dup in zip(days, econ, same) if rows and not dup for e in self._events(d, rows)]
        home = self.ws.profile()["country"]
        events = [e for e in events if e["code"] in SHOWN | {home}]
        if monday <= today < monday + dt.timedelta(days=7) and self.src.installed("forexfactory"):
            try:
                rows = [e for e in self._forex() if e["code"] in SHOWN | {home}]
            except SourceError:
                rows = []
            if rows:                                             # semaine en cours : mieux datée et sans bruit
                self._published(rows, events)
                events, same = rows, [False] * 5
        mine = {h["ticker"]: h["name"] for h in self.ana.held(self.acc.list())}
        watch = {w["ticker"]: w["name"] for w in self.ana._watch()}
        planned: dict = {}
        for t in {**watch, **mine}:                              # résultats des sociétés détenues ou suivies, d'après leur avis (Europe comprise)
            d = ((((self.ana._cached(t) or {}).get("events") or {}).get("next")) or {}).get("date")
            if d:
                planned.setdefault(d, set()).add(t)
        out = []
        for i, d in enumerate(days):
            iso = d.isoformat()
            res = {t: {"ticker": t, "name": mine.get(t) or watch.get(t), "when": "", "cap": 0} for t in planned.get(iso, ())}
            for r in earn[i] or []:
                t, cap = str(r.get("symbol") or ""), _num(r.get("marketCap")) or 0
                if t in mine or t in watch or cap >= GIANT:
                    res[t] = {"ticker": t, "name": _clean(r.get("name")), "cap": cap,
                              "when": {"time-pre-market": "avant l'ouverture", "time-after-hours": "après la clôture"}.get(r.get("time"), "")}
            rows = [{**r, "mine": t in mine, "watch": t in watch} for t, r in res.items()]
            out.append({"date": iso, "today": d == today, "events": sorted((e for e in events if e["date"] == iso), key=lambda e: (e["time"] or "99", e["code"])),
                        "missing": econ[i] is None or bool(same[i]),
                        "earnings": sorted(rows, key=lambda r: (not r["mine"], not r["watch"], -r["cap"], r["ticker"]))[:8],
                        "dividends": [{"ticker": r["symbol"], "name": mine[r["symbol"]], "amount": _num(r.get("dividend_Rate"))} for r in divs[i] or [] if r.get("symbol") in mine]})
        return {"week": monday.isoformat(), "prev": (monday - dt.timedelta(days=7)).isoformat(), "next": (monday + dt.timedelta(days=7)).isoformat(),
                "current": monday <= today < monday + dt.timedelta(days=7), "days": out, "at": int(time.time())}
