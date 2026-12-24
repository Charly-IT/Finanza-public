"""Idées d'investissement : les grandes sociétés cotées passées au crible, puis l'avis complet de Finanza sur les meilleures.

1. Un an de cours pour 1 700 sociétés (États-Unis au-dessus de 10 milliards de dollars, grands indices européens).
2. Premier tri sur les cours, région par région, de trois façons : solidité, élan sur un an, mouvement récent. Comparer un titre à son
   propre marché évite que les États-Unis évincent l'Europe.
3. Avis complet sur les meilleures, les plus grosses, et ce que l'utilisateur détient ou suit.
La recherche se fait seule, une fois par jour, par petits paquets. Une idée n'est pas un ordre, et aucune règle ne garantit un gain."""
from __future__ import annotations

import json
import math
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Optional

from ..sources import SourceError
from .avis import BUY, NO, UNKNOWN, WAIT

KEY = "idees"                       # résultat propre à ce PC : un autre appareil fait sa propre recherche
LIST = Path(__file__).with_name("societes.json")
EVERY_S = 20 * 3600                 # une recherche par jour
START_S = 240                       # jamais dans les premières minutes : l'ouverture de l'app passe d'abord
RETRY_S = 1800
KEEP, BIG = 18, 25                  # retenues par façon de chercher ; plus grosses sociétés toujours regardées
SHARE = {"US": 0.7, "EU": 0.3}
BENCH = {"US": "^GSPC", "EU": "^STOXX"}
PACK, PAUSE_S = 3, 2.0              # avis demandés à la fois, puis une pause : Yahoo reste servi normalement
# Poids de chaque signal selon la façon de chercher ; « trend » : seulement au-dessus de la moyenne de 40 semaines
MODES = {
    "solide": {"mom": 0.3, "rs": 0.0, "hi": 0.2, "m1": 0.0, "calm": 0.5, "trend": False},
    "elan": {"mom": 0.5, "rs": 0.3, "hi": 0.2, "m1": 0.0, "calm": 0.0, "trend": True},
    "recent": {"mom": 0.2, "rs": 0.3, "hi": 0.2, "m1": 0.3, "calm": 0.0, "trend": True},
}
RANK = {BUY: 0, WAIT: 1, UNKNOWN: 2, NO: 3}
FIELDS = ("name", "decision", "score", "headline", "points", "pepite", "potentiel", "sector", "country", "price", "currency", "change_pct")


def companies() -> dict[str, tuple[str, str]]:
    """Code du titre → (nom, région)."""
    d = json.loads(LIST.read_text(encoding="utf-8"))
    return {t: (n, r) for r in ("US", "EU") for t, n in d[r]}


def signals(close: list[float], bench: Optional[list[float]] = None) -> Optional[dict]:
    """Signaux tirés d'un an de clôtures hebdomadaires, de la plus ancienne à la plus récente."""
    c = [x for x in close if x and x > 0]
    if len(c) < 50:
        return None
    ma = sum(c[-40:]) / 40
    half = c[-1] / c[-27] - 1
    rs = (1 + half) / (bench[-1] / bench[-27]) - 1 if bench and len(bench) >= 27 and bench[-27] > 0 else half
    rets = [math.log(b / a) for a, b in zip(c[-14:], c[-13:])]
    m = sum(rets) / len(rets)
    return {"trend": c[-1] > ma, "mom": c[-5] / c[0] - 1, "rs": rs, "m1": c[-1] / c[-5] - 1, "hi": c[-1] / max(c) - 1,
            "calm": -math.sqrt(sum((r - m) ** 2 for r in rets) / (len(rets) - 1))}


def _ranks(values: dict[str, float]) -> dict[str, float]:
    order = sorted(values, key=lambda k: (values[k], k))
    n = len(order)
    return {k: 100.0 * i / (n - 1) if n > 1 else 50.0 for i, k in enumerate(order)}


def sift(sigs: dict[str, dict], region: dict[str, str], keep: int = KEEP) -> list[str]:
    """Premier tri : les meilleures de chaque région pour chaque façon de chercher."""
    out: list[str] = []
    for cfg in MODES.values():
        for reg, share in SHARE.items():
            ok = {t: s for t, s in sigs.items() if region.get(t) == reg and (s["trend"] if cfg["trend"] else s["hi"] > -0.35)}
            r = {k: _ranks({t: s[k] for t, s in ok.items()}) for k in ("mom", "rs", "hi", "m1", "calm") if cfg[k]}
            score = {t: sum(cfg[k] * r[k][t] for k in r) for t in ok}
            out += sorted(ok, key=lambda t: (-score[t], t))[:round(keep * share)]
    return list(dict.fromkeys(out))


class Ideas:
    def __init__(self, db, analyse, accounts, pause: float = PAUSE_S):
        self.db, self.ana, self.acc, self.pause = db, analyse, accounts, pause
        self.job: Optional[dict] = None                       # recherche en cours : {step, done, total}
        self.error: Optional[str] = None
        self._born, self._tried = time.monotonic(), 0.0
        self._gate = threading.Lock()

    # --- quand chercher -----------------------------------------------------------------------------
    def _saved(self) -> dict:
        return self.db.kv_get(KEY, None) or {}

    def tick(self) -> None:
        """Tâche de fond : une recherche par jour, seulement pour qui s'en sert (page ouverte une fois, placement ou action suivie)."""
        s, now = self._saved(), time.time()
        if time.monotonic() - self._born < START_S or now - (s.get("at") or 0) < EVERY_S or now - self._tried < RETRY_S:
            return
        used = s.get("on") or self.ana._watch() or any(a["type"] == "bourse" for a in self.acc.list())
        if used and self.ana.src.installed("yahoo"):
            self.start()

    def start(self) -> dict:
        """Lance la recherche à part : la page montre où elle en est."""
        if self.job is None:
            self.job, self._tried = {"step": "cours", "done": 0, "total": 0}, time.time()
            threading.Thread(target=self._safe, name="finanza-idees", daemon=True).start()
        return self.state()

    def _safe(self) -> None:
        try:
            self.run()
            self.error = None
        except (SourceError, ValueError) as e:
            self.error = str(e)
        except Exception as e:                                # noqa: BLE001  une recherche en panne ne gêne pas le reste
            from .. import support
            support.note("recherche d'idées", e)
            self.error = "La recherche s'est arrêtée. Elle reprendra toute seule."
        finally:
            self.job = None

    # --- la recherche -------------------------------------------------------------------------------
    def _closes(self, tickers: list[str]) -> dict[str, list[float]]:
        packs = [tickers[i:i + 20] for i in range(0, len(tickers), 20)]
        out, err = {}, None
        self.job = {"step": "cours", "done": 0, "total": len(tickers)}
        with ThreadPoolExecutor(4) as ex:
            for part, got in zip(packs, ex.map(self._pack, packs)):
                if isinstance(got, SourceError):
                    err = got
                else:
                    out.update(got)
                self.job["done"] += len(part)
        if len(out) < len(tickers) * 0.5:                     # la moitié manque : mieux vaut garder la liste d'hier
            raise err or SourceError("Yahoo n'a pas donné assez de cours. Réessaie plus tard.")
        return out

    def _pack(self, part: list[str]):
        try:
            return self.ana.y.weekly(part)
        except SourceError as e:
            return e

    def _judge(self, ticker: str) -> Optional[dict]:
        try:
            a = self.ana.avis(ticker)
        except (SourceError, ValueError, KeyError, ZeroDivisionError):
            return None
        return {"ticker": ticker, **{k: a.get(k) for k in FIELDS}} if a.get("quote_type") == "EQUITY" else None

    def run(self) -> dict:
        if not self._gate.acquire(blocking=False):
            return self.state()
        try:
            known = companies()
            closes = self._closes(list(known) + sorted(BENCH.values()))
            region = {t: r for t, (_, r) in known.items()}
            sigs = {t: s for t in known if (s := signals(closes.get(t) or [], closes.get(BENCH[region[t]])))}
            mine = [h["ticker"] for h in self.ana.held(self.acc.list())] + [w["ticker"] for w in self.ana._watch()]
            todo = list(dict.fromkeys(sift(sigs, region) + list(known)[:BIG] + mine))
            rows: list[dict] = []
            self.job = {"step": "avis", "done": 0, "total": len(todo)}
            with ThreadPoolExecutor(PACK) as ex:
                for i in range(0, len(todo), PACK):
                    part = todo[i:i + PACK]
                    rows += [r for r in ex.map(self._judge, part) if r]
                    self.job["done"] += len(part)
                    time.sleep(self.pause)
            if not rows:
                raise SourceError("Yahoo ne répond pas pour le moment. Réessaie plus tard.")
            for r in rows:
                r["name"] = known.get(r["ticker"], (r["name"],))[0] or r["name"]
            with self.db.lock:
                self.db.kv_set(KEY, {"on": True, "at": int(time.time()), "read": len(sigs), "items": rows})
            return self.state()
        finally:
            self._gate.release()

    # --- pour l'interface -----------------------------------------------------------------------------
    def rows(self) -> list[dict]:
        """Résultat de la dernière recherche, avec l'avis le plus récent de chaque titre encore à investir."""
        out = []
        for r in self._saved().get("items") or []:
            a = self.ana._cached(r["ticker"]) if r["decision"] == BUY else None
            out.append({**r, **{k: a.get(k) for k in FIELDS if k != "name"}} if a else r)
        return sorted(out, key=lambda r: (not r["pepite"], RANK.get(r["decision"], 9), -(r["score"] or 0), r["ticker"]))

    def state(self, opened: bool = False) -> dict:
        s = self._saved()
        if opened and not s.get("on"):
            with self.db.lock:
                self.db.kv_set(KEY, {**self._saved(), "on": True})
        rows = self.rows()
        return {"at": s.get("at"), "read": s.get("read") or 0, "count": len(rows), "counts": {d: sum(1 for r in rows if r["decision"] == d) for d in RANK},
                "pepites": [r for r in rows if r["pepite"]], "investir": [r for r in rows if r["decision"] == BUY and not r["pepite"]],
                "job": self.job, "error": self.error}
