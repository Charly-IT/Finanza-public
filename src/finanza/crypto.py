"""Crypto : le portefeuille, son prix moyen tenu tout seul, et la fiche d'une crypto.

Chaque arrivée et chaque départ lus sur une adresse publique ou une plateforme deviennent un mouvement. Méthode du prix moyen
pondéré : une entrée ajoute sa quantité et son coût ; une sortie retire de la quantité sans changer le prix moyen. Une entrée
repérée toute seule compte au cours du moment et reste « à confirmer » : le prix vraiment payé se corrige à la main. Ce prix moyen
sert à suivre la position ; il ne remplace pas le calcul des impôts, qui part du portefeuille entier."""
from __future__ import annotations

import datetime as dt
import hashlib
import math
from typing import Optional

from .accounts import _amount, _date, _name
from .db import atomic
from .sources import COIN_RE, SourceError

KEY, WATCH = "lots", "crypto_suivi"
WATCH_MAX = 30
DUST = 0.5                                     # écart de quantité ignoré sous cette valeur : arrondis, frais de réseau minuscules
RANGES = ("1j", "7j", "1m", "3m", "1a", "5a")


# --- prix moyen --------------------------------------------------------------------------------------
def summary(lots: list[dict]) -> dict:
    """Quantité suivie, coût restant, prix moyen. Sans le prix d'une seule entrée, le coût reste inconnu."""
    qty, cost, known = 0.0, 0.0, True
    for x in sorted(lots, key=lambda x: (x.get("d") or "", x.get("n", 0))):
        q = float(x.get("q") or 0)
        if abs(q) < 1e-10:
            continue                                         # arrivée entièrement détaillée achat par achat
        if q > 0:
            qty += q
            if x.get("cost") is None:
                known = False
            else:
                cost += float(x["cost"])
        else:
            out = min(-q, qty)
            if qty > 0:
                cost -= cost * out / qty
            qty -= out
    return {"qty": round(qty, 10), "cost": round(cost, 2) if known else None, "pru": cost / qty if known and qty > 1e-12 else None,
            "confirm": sum(1 for x in lots if x.get("auto") and not x.get("ok") and float(x.get("q") or 0) > 0)}


def reconcile(lots: list[dict], qty: float, price: Optional[float], today: str, pru: Optional[float] = None) -> tuple[list[dict], Optional[dict]]:
    """Compare la quantité lue à celle suivie, et ajoute l'entrée ou la sortie qui manque. pru : prix déjà indiqué pour ce qu'il y avait au départ."""
    lots, diff = list(lots), round(float(qty) - summary(lots)["qty"], 10)
    if abs(diff) < 1e-10 or (price and abs(diff) * price < DUST):
        return lots, None
    ev = {"n": max([x.get("n", 0) for x in lots] + [0]) + 1, "d": today, "q": diff, "auto": True}
    if not lots:
        ev.update(kind="depart", cost=round(diff * pru, 2) if pru is not None else None, ok=pru is not None)
    elif diff > 0:
        ev.update(kind="entree", cost=round(diff * price, 2) if price else None, ok=False)
    else:
        ev.update(kind="sortie", ok=True)
    return lots + [ev], ev


def simulate(lots: list[dict], amount: float, price: float, fee_pct: float = 0.0, target: Optional[float] = None) -> dict:
    """Achat envisagé : quantité reçue et nouveau prix moyen ; et ce qu'il faudrait investir pour atteindre un prix moyen visé."""
    s, fee = summary(lots), amount * fee_pct / 100
    got = (amount - fee) / price
    out = {"price": price, "fee": round(fee, 2), "qty": got, "qty_after": s["qty"] + got, "pru": s["pru"], "pru_after": None, "need": None}
    if s["cost"] is not None and out["qty_after"] > 0:
        out["pru_after"] = (s["cost"] + amount) / out["qty_after"]
    if target and s["pru"]:
        real = price / (1 - fee_pct / 100)                                   # ce que coûte vraiment une unité, frais compris
        if s["pru"] <= target:
            out["need"] = 0.0
        elif target > real:                                                  # (C + A) / (Q + A / r) = T, d'où A = (T·Q − C) / (1 − T / r)
            out["need"] = round((target * s["qty"] - s["cost"]) / (1 - target / real), 2)
    return out


# --- tendance ------------------------------------------------------------------------------------------
def trend(closes: list[float]) -> dict:
    """Constats sur des clôtures de chaque jour : moyennes 50 et 200 jours, écart au plus haut d'un an, volatilité annuelle."""
    if len(closes) < 30:
        return {}
    last, mean = closes[-1], lambda n: sum(closes[-n:]) / n if len(closes) >= n else None
    m50, m200, hi = mean(50), mean(200), max(closes[-365:])
    r = [math.log(b / a) for a, b in zip(closes[-91:-1], closes[-90:]) if a > 0 and b > 0]
    mu = sum(r) / len(r) if r else 0.0
    out = {"ma50": m50, "ma200": m200, "from_high": round((last / hi - 1) * 100, 1) if hi else None,
           "vol": round(math.sqrt(sum((x - mu) ** 2 for x in r) / (len(r) - 1)) * math.sqrt(365) * 100, 1) if len(r) > 10 else None}
    if m50 and m200:
        out["state"] = "hausse" if last > m50 > m200 else "baisse" if last < m50 < m200 else "mixte"
    return out


def _origin(a: dict) -> str:
    """Empreinte de l'adresse ou de la plateforme d'un compte : si elle change, ses mouvements repartent de zéro."""
    x = a.get("address") or {}
    return hashlib.sha256(f"{x.get('chain')}:{x.get('addr')}:{'' if x else (a.get('exchange') or {}).get('id')}".encode()).hexdigest()[:8]


def holes(points: list[dict]) -> bool:
    """Plus d'une heure sans cours : Yahoo perd parfois la fin de la veille, le temps de la compléter."""
    at = [dt.datetime.fromisoformat(p["t"][:19]) for p in points]
    return any((b - a).total_seconds() > 3600 for a, b in zip(at, at[1:]))


class Crypto:
    def __init__(self, db, accounts, src, analyse=None):
        self.db, self.acc, self.src, self.ana = db, accounts, src, analyse
        self.tell = None                                    # prévient d'une arrivée (alerts.tell)

    def _book(self) -> dict:
        return self.db.kv_get(KEY, None) or {}

    def _cur(self) -> str:
        return self.src.home()

    # --- mouvements repérés tout seuls ------------------------------------------------------------------
    def record(self) -> None:
        """Après chaque lecture des soldes : range les arrivées et les départs."""
        for title, body in self._record():
            if self.tell:
                self.tell(title, body, "#/crypto")

    @atomic
    def _record(self) -> list[tuple[str, str]]:
        book, today, news = self._book(), dt.date.today().isoformat(), []
        accs, kept, dirty = self.acc.list(archived=True), {}, False
        for a in accs:
            auto = a.get("auto") or {}
            if not (a.get("address") or a.get("exchange")):
                continue                                    # quantités saisies à la main : leur prix de revient l'est aussi
            kept[a["id"]], of = {}, _origin(a)
            for key in [k for k, ls in book.items() if k.startswith(a["id"] + ":") and ls and ls[0].get("s", of) != of]:
                del book[key]
                dirty = True
            seen: dict = {}
            for x in auto.get("lines") or []:
                if x.get("kind") == "crypto":
                    s = seen.setdefault(x["symbol"], {"q": 0.0, "px": x.get("price"), "name": x.get("name") or x["symbol"], "pru": x.get("pru")})
                    s["q"] += float(x.get("qty") or 0)
            fresh = bool(auto.get("at")) and not auto.get("error")
            for key in [k for k in book if k.startswith(a["id"] + ":")]:
                seen.setdefault(key.split(":", 1)[1], {"q": 0.0, "px": None, "name": "", "pru": None})      # tout est parti
            for sym, s in seen.items():
                key = f"{a['id']}:{sym}"
                if fresh and (key in book or s["q"] * (s["px"] or 0) >= 1):
                    lots, ev = reconcile(book.get(key, []), s["q"], s["px"], today, s["pru"])
                    if ev:
                        lots[0].setdefault("s", of)
                        book[key], dirty = lots, True
                        if ev["kind"] == "entree":
                            q = f"{ev['q']:.8f}".rstrip("0").rstrip(".").replace(".", ",")
                            news.append((f"Arrivée sur {a['name']}", f"+{q} {s['name'].split(' (')[0].split(' · ')[0]}. Indique le prix payé pour un prix moyen exact."))
                if key in book:
                    kept[a["id"]][sym] = summary(book[key])["pru"]
        for key in [k for k in book if k.split(":", 1)[0] not in kept]:                     # compte supprimé
            del book[key]
            dirty = True
        if dirty:
            self.db.kv_set(KEY, book)
        self.acc.set_avg({k: v for k, v in kept.items() if v})
        return news

    # --- portefeuille --------------------------------------------------------------------------------------
    def wallet(self) -> dict:
        book, rows, syms = self._book(), [], self.src.coin_symbols()
        for a in self.acc.list():
            for x in (a.get("auto") or {}).get("lines") or []:
                if x.get("kind") != "crypto" or not (x.get("value") or 0) >= 0.01:
                    continue
                key = f"{a['id']}:{x['symbol']}"
                rows.append({"key": key if key in book else None, "id": x["symbol"], "symbol": syms.get(x["symbol"]), "account": a["id"], "where": a["name"], "qty": x["qty"],
                             "name": (x.get("name") or x["symbol"]).split(" (")[0].split(" · ")[0], "price": x.get("price"), "value": x["value"],
                             "change_pct": x.get("change_pct"), "pru": x.get("pru"), "cost": x.get("cost"), "gain": x.get("gain"),
                             "gain_pct": x.get("gain_pct"), "confirm": summary(book[key])["confirm"] if key in book else 0})
        rows.sort(key=lambda r: -r["value"])
        known = [r for r in rows if r["cost"] is not None]
        cost, gain = sum(r["cost"] for r in known), sum(r["gain"] for r in known)
        crypto = [a for a in self.acc.list() if a["type"] == "crypto"]
        linked = [a for a in crypto if a.get("address") or a.get("exchange") or a.get("positions")]
        return {"rows": rows, "reading": not rows and any(not (a.get("auto") or {}).get("at") for a in linked), "total": round(sum(r["value"] for r in rows), 2), "cost": round(cost, 2) if known else None,
                "gain": round(gain, 2) if known else None, "gain_pct": round(gain / cost * 100, 2) if cost else None,
                "accounts": [{"id": a["id"], "name": a["name"], "error": (a.get("auto") or {}).get("error")} for a in crypto],
                "at": max([(a.get("auto") or {}).get("at") or 0 for a in crypto] + [0]) or None}

    def lots(self, key: str) -> dict:
        ls = self._book()[key]
        return {"key": key, "lots": sorted((x for x in ls if abs(x["q"]) >= 1e-10), key=lambda x: (x.get("d") or "", x.get("n", 0)), reverse=True), **summary(ls)}

    def lot_save(self, key: str, body: dict) -> dict:
        self._lot_save(key, body)
        return self.lots(key)

    @atomic
    def _lot_save(self, key: str, body: dict) -> None:
        """Corrige le montant payé d'une entrée, ou détaille un achat compris dans une arrivée lue toute seule.
        La quantité totale reste toujours celle de l'adresse ou de la plateforme."""
        book = self._book()
        ls = book[key]
        cost = None if body.get("cost") in (None, "") else round(_amount(body["cost"]), 2)
        if cost is not None and cost < 0:
            raise ValueError("Le montant payé doit être positif.")
        if body.get("n"):
            x = next((x for x in ls if str(x.get("n")) == str(body["n"]) and x["q"] > 0), None)
            if x is None:
                raise KeyError(key)
            if body.get("delete"):
                if x.get("auto"):
                    raise ValueError("Une arrivée lue toute seule ne se supprime pas : corrige le montant payé.")
                ls.remove(x)
                up = next(y for y in ls if y.get("n") == x["of"])
                up["q"] = round(up["q"] + x["q"], 10)
                if up.get("cost") is not None:
                    up["cost"] = round(up["cost"] + (x.get("was") or 0), 2)
            else:
                if "cost" in body:
                    x["cost"], x["ok"] = cost, cost is not None
                if "note" in body:
                    x["note"] = _name(body["note"])
        else:
            q, d = _amount(body.get("q")), _date(body.get("d") or dt.date.today().isoformat())
            if q <= 0 or cost is None:
                raise ValueError("Indique la quantité achetée et le montant payé.")
            up = next((y for y in sorted(ls, key=lambda y: (y.get("d") or "", y.get("n", 0)))
                       if y.get("auto") and y["q"] >= q - 1e-10 and (y.get("d") or "") >= d), None)
            if up is None:
                raise ValueError("Aucune arrivée assez grande depuis cette date : cet achat doit faire partie d'une entrée déjà lue.")
            was = None if up.get("cost") is None else round(up["cost"] * q / up["q"], 2)
            up["q"] = round(up["q"] - q, 10)
            if was is not None:
                up["cost"] = round(up["cost"] - was, 2)
            ls.append({"n": max(x.get("n", 0) for x in ls) + 1, "d": d, "q": q, "cost": cost, "auto": False, "ok": True, "kind": "entree",
                       "of": up["n"], "was": was, "note": _name(body.get("note"))})
        self.db.kv_set(KEY, book)
        aid, sym = key.split(":", 1)
        self.acc.set_avg({aid: {sym: summary(ls)["pru"]}}, only=True)

    def lot_simulate(self, key: str, amount, fee=0, target=None) -> dict:
        ls = self._book()[key]
        row = next((r for r in self.wallet()["rows"] if r["key"] == key), None)
        if not row or not row["price"]:
            raise SourceError("Cours indisponible pour le moment.")
        a, f = _amount(amount), _amount(fee or 0)
        if a <= 0:
            raise ValueError("Indique un montant.")
        if not 0 <= f <= 20:
            raise ValueError("Des frais entre 0 et 20 %.")
        return simulate(ls, a, row["price"], f, None if target in (None, "") else _amount(target))

    # --- liste de suivi --------------------------------------------------------------------------------------
    def watched(self) -> list[str]:
        """Cryptos suivies : celles détenues, puis celles ajoutées à la main."""
        mine = [r["id"] for r in self.wallet()["rows"]]
        return list(dict.fromkeys(mine + (self.db.kv_get(WATCH, None) or [])))

    @atomic
    def watch(self, cid: str, on: bool) -> list[str]:
        if not COIN_RE.fullmatch(cid or ""):
            raise ValueError("Crypto inconnue.")
        w = [x for x in self.db.kv_get(WATCH, None) or [] if x != cid]
        if on:
            if len(w) >= WATCH_MAX:
                raise ValueError(f"{WATCH_MAX} cryptos suivies au plus.")
            w.append(cid)
        self.db.kv_set(WATCH, w)
        return w

    def market(self) -> dict:
        w = self.watched()
        m = self.src.crypto_market(self._cur(), tuple(w))
        for c in m["coins"]:
            c["on"] = c["id"] in w
        return m

    # --- fiche ---------------------------------------------------------------------------------------------------
    def coin(self, cid: str) -> dict:
        if not COIN_RE.fullmatch(cid or ""):
            raise ValueError("Crypto inconnue.")
        d = self.src.coin(cid, self._cur())
        days = self._days(cid, d["symbol"], d["price"])
        mine = [r for r in self.wallet()["rows"] if r["id"] == cid]
        return {**d, "currency": self._cur(), "trend": trend(days), "mine": mine, "on": cid in (self.db.kv_get(WATCH, None) or [])}

    def _yahoo(self, sym: str, price: Optional[float]) -> Optional[str]:
        """Code Yahoo de cette crypto, si c'est bien elle : plusieurs portent le même sigle, le cours les départage."""
        if self.ana is None or not price or not self.src.installed("yahoo"):
            return None
        cur = self._cur()
        t = f"{sym}-{cur if cur in ('EUR', 'USD', 'GBP', 'CAD', 'JPY') else 'EUR'}"
        try:
            q = self.src.quote(t)
            p = self.src.convert(q["price"], q["currency"], cur)
        except (SourceError, ValueError, KeyError, TypeError):
            return None
        return t if p and abs(p / price - 1) < 0.05 else None

    def _days(self, cid: str, sym: str, price: Optional[float]) -> list[float]:
        """Clôtures de chaque jour sur un an."""
        t = self._yahoo(sym, price)
        try:
            if t:
                p = self.ana.y.prices(t, "2y").close
                if len(p) > 200:
                    return [x for x in p if x]
            return [p for _, p in self.src.coin_history(cid, self._cur(), 365)]
        except SourceError:
            return []

    def chart(self, cid: str, rng: str) -> dict:
        """Cours à tracer : bougies de Yahoo quand il connaît la crypto, sinon la courbe de CoinGecko (un an au plus)."""
        if rng not in RANGES or not COIN_RE.fullmatch(cid or ""):
            raise ValueError("Période inconnue.")
        cur = self._cur()
        d = self.src.coin(cid, cur)
        t, out = self._yahoo(d["symbol"], d["price"]), None
        if t:
            try:
                got = self.ana.chart(t, "24h" if rng == "1j" else rng)
                if len(got["points"]) > 5:
                    k = self.src.convert(1.0, got["currency"], cur) if got["currency"] != cur else 1.0
                    out = {"currency": cur, "source": "Yahoo Finance", "long": True,
                           "points": [{"t": p["t"], **{c: p[c] * k for c in "ohlc"}} for p in got["points"]]}
                    if rng != "1j" or not holes(got["points"]):
                        return out
            except SourceError:
                pass
        try:
            pts = self.src.coin_history(cid, cur, {"1j": 1, "7j": 7, "1m": 30, "3m": 90}.get(rng, 365))
        except SourceError:
            if out:
                return out
            raise
        return {"currency": cur, "source": "CoinGecko", "long": False, "points": [{"t": x, "c": p} for x, p in pts]}
