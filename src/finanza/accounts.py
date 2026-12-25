"""Comptes saisis à la main : nom, type, et l'historique de leurs soldes (une valeur par jour).

Le patrimoine net est la somme des derniers soldes connus ; son historique se reconstruit à chaque date où un solde
a été noté (le solde d'un compte reste valable jusqu'au suivant). Un emprunt se saisit en montant positif : il est
compté en moins."""
from __future__ import annotations

import datetime as dt
import re
import secrets
import time
from typing import Optional

from .db import Database, atomic
from .sources import Unreachable

# type -> (libellé, groupe)
TYPES = {
    "courant": ("Compte courant", "liquidites"),
    "livret": ("Livret d'épargne", "epargne"),
    "epargne": ("Épargne bloquée (PEL, CAT…)", "epargne"),
    "bourse": ("PEA / compte-titres", "placements"),
    "assurance_vie": ("Assurance vie", "placements"),
    "retraite": ("Épargne retraite (PER…)", "placements"),
    "crypto": ("Crypto", "placements"),
    "immobilier": ("Immobilier", "biens"),
    "autre": ("Autre bien", "biens"),
    "emprunt": ("Emprunt", "dettes"),
}
GROUPS = {"liquidites": "Liquidités", "epargne": "Épargne", "placements": "Placements", "biens": "Biens", "dettes": "Dettes"}
MAX_ACCOUNTS = 100
MAX_POINTS = 5000
NAME_MAX = 40
AMOUNT_MAX = 1e11
STALE_DAYS = 31


def _today() -> str:
    return dt.date.today().isoformat()


def _ago(days: int) -> str:
    return (dt.date.today() - dt.timedelta(days=days)).isoformat()


def domain(a: dict) -> str:
    """Banque, épargne, placements, crypto, biens ou dettes."""
    g = TYPES.get(a["type"], TYPES["autre"])[1]
    return "crypto" if a["type"] == "crypto" else "banque" if g == "liquidites" else g


def _name(v) -> str:
    s = re.sub(r"[<>\x00-\x1f]", "", str(v or "")).strip()
    return re.sub(r"\s+", " ", s)[:NAME_MAX]


def _opened(v) -> str:
    try:
        d = dt.date.fromisoformat(str(v))
    except ValueError:
        raise ValueError("Date invalide.")
    if not dt.date(1970, 1, 1) <= d <= dt.date.today():
        raise ValueError("La date d'ouverture est dans le futur." if d > dt.date.today() else "Date invalide.")
    return d.isoformat()


def _date(v) -> str:
    s = str(v or "") or _today()
    try:
        d = dt.date.fromisoformat(s)
    except ValueError:
        raise ValueError("Date invalide (AAAA-MM-JJ).")
    if d > dt.date.today():
        raise ValueError("La date ne peut pas être dans le futur.")
    if d.year < 1970:
        raise ValueError("Date trop ancienne.")
    return d.isoformat()


def _amount(v) -> float:
    try:
        a = float(str(v).replace(" ", "").replace("\u202f", "").replace(",", "."))
    except (TypeError, ValueError):
        raise ValueError("Montant invalide.")
    if a != a or abs(a) > AMOUNT_MAX:
        raise ValueError("Montant invalide.")
    return round(a, 2)


SECRET_RE = re.compile(r"(0x)?[0-9a-fA-F]{64}|[5KL][1-9A-HJ-NP-Za-km-z]{50,51}|(xprv|yprv|zprv)[1-9A-HJ-NP-Za-km-z]{100,}"
                       r"|[1-9A-HJ-NP-Za-km-z]{80,90}|\[\s*\d+(\s*,\s*\d+){31,}\s*\]")
POS_MAX = 50
FEED_MAX = 300                       # un service peut en donner bien plus qu'on n'en saisit
AUTO_EVERY_S = 1800
RETRY_S = 300                        # nouvel essai plus tôt quand un service n'a pas répondu (PC sorti de veille, coupure…)


def _no_secret(v: str) -> None:
    """Finanza refuse les phrases de récupération et les clés privées, quel que soit le champ."""
    words = re.findall(r"[a-zA-Z]+", v or "")
    if len(words) >= 12 or SECRET_RE.fullmatch((v or "").strip()):
        raise ValueError("Ceci ressemble à une phrase de récupération ou à une clé privée : Finanza ne les accepte jamais. "
                         "Indique seulement l'adresse publique.")


def _positions(v) -> list[dict]:
    from .sources import COIN_RE, SYMBOL_RE
    if not isinstance(v, list):
        raise ValueError("Positions invalides.")
    if len(v) > POS_MAX:
        raise ValueError(f"{POS_MAX} positions au plus.")
    out = []
    for p in v:
        kind = (p or {}).get("kind")
        sym = str((p or {}).get("symbol") or "").strip()
        if kind == "bourse" and SYMBOL_RE.fullmatch(sym):
            sym = sym.upper() if not sym.startswith("^") else sym
        elif kind == "crypto" and COIN_RE.fullmatch(sym.lower()):
            sym = sym.lower()
        elif kind == "fixe" and _name(sym):                   # titre sans cotation publique, repris d'un service : sa valeur est celle qu'il donnait
            sym = _name(sym)
        else:
            raise ValueError(f"Position invalide : {sym or '?'}.")
        qty = _amount(p.get("qty"))
        if qty <= 0:
            raise ValueError("La quantité doit être positive.")
        q = {"kind": kind, "symbol": sym, "qty": qty, "name": _name(p.get("name"))}
        if kind == "fixe":
            q["worth"] = _amount(p.get("worth") or 0)
        pru = _pru(p.get("pru"))
        if pru is not None:
            q["pru"] = pru
        out.append(q)
    return out


def _pru(v) -> Optional[float]:
    """Prix de revient unitaire (facultatif) : prix moyen d'achat, frais compris."""
    if v in (None, ""):
        return None
    x = _amount(v)
    if x < 0:
        raise ValueError("Le prix de revient doit être positif.")
    return round(x, 6)


def _address(v) -> Optional[dict]:
    from .sources import ADA_RE, BTC_RE, CHAINS, ETH_RE, EVM, LTC_RE, SOL_RE
    if not v:
        return None
    addr = str((v or {}).get("addr") or "").strip()
    chain = (v or {}).get("chain")
    _no_secret(addr)
    checks = {"btc": BTC_RE, "eth": ETH_RE, "sol": SOL_RE, "ltc": LTC_RE, "ada": ADA_RE, **{k: ETH_RE for k in EVM}}
    if chain in checks:
        if checks[chain].fullmatch(addr):
            out = {"chain": chain, "addr": addr}
            if _pru(v.get("pru")) is not None:
                out["pru"] = _pru(v.get("pru"))
            return out
        raise ValueError(f"Adresse {CHAINS[chain][0]} invalide.")
    for c in ("eth", "ada", "btc", "ltc", "sol"):       # sans réseau précisé : on devine (ordre : du plus reconnaissable au moins)
        if checks[c].fullmatch(addr):
            return {"chain": c, "addr": addr}
    raise ValueError("Adresse non reconnue (Bitcoin, Ethereum, Solana, Litecoin, Cardano ou réseau compatible Ethereum).")


class Accounts:
    def __init__(self, db: Database):
        self.db = db
        self.after: list = []                                                # à faire une fois les soldes relus (portefeuille crypto)

    # --- stockage -------------------------------------------------------------------------
    def _list(self) -> list[dict]:
        return self.db.kv_get("accounts", None) or []

    def _bal(self) -> dict:
        return self.db.kv_get("balances", None) or {}

    def _find(self, aid: str) -> dict:
        for a in self._list():
            if a["id"] == aid:
                return a
        raise KeyError(aid)

    @staticmethod
    def _sign(a: dict) -> int:
        return -1 if TYPES.get(a["type"], ("", ""))[1] == "dettes" else 1

    def _view(self, a: dict, pts: list) -> dict:
        last = pts[-1] if pts else None
        prev30 = None
        if last:
            lim = (dt.date.fromisoformat(last[0]) - dt.timedelta(days=30)).isoformat()
            older = [p for p in pts if p[0] <= lim]
            prev30 = older[-1][1] if older else None
        age = (dt.date.today() - dt.date.fromisoformat(last[0])).days if last else None
        label, group = TYPES.get(a["type"], TYPES["autre"])
        linked = bool(a.get("positions") or a.get("address") or a.get("exchange") or a.get("bank") or a.get("feed"))
        return {**a, "linked": linked, "type_label": label, "group": group, "group_label": GROUPS[group],
                "balance": last[1] if last else None, "date": last[0] if last else None,
                "change_30d": round(last[1] - prev30, 2) if last and prev30 is not None else None,
                "age_days": age, "stale": age is None or age > STALE_DAYS, "points": len(pts)}

    # --- lecture ----------------------------------------------------------------------------
    def list(self, archived: bool = False) -> list[dict]:
        bal = self._bal()
        return [self._view(a, bal.get(a["id"], [])) for a in self._list() if archived or not a.get("archived")]

    def history(self, aid: str) -> dict:
        a = self._find(aid)
        pts = self._bal().get(aid, [])
        return {**self._view(a, pts), "history": [{"date": d, "amount": v} for d, v in reversed(pts)]}

    def types(self) -> dict:
        return {"types": [{"id": k, "label": v[0], "group": v[1]} for k, v in TYPES.items()], "groups": GROUPS}

    def wealth(self) -> dict:
        """Patrimoine net aujourd'hui, par groupe, et son historique."""
        accs = [a for a in self._list() if not a.get("archived")]
        bal = self._bal()
        groups = {g: 0.0 for g in GROUPS}
        total, assets, debts = 0.0, 0.0, 0.0
        for a in accs:
            pts = bal.get(a["id"], [])
            if not pts:
                continue
            v = pts[-1][1]
            g = TYPES.get(a["type"], TYPES["autre"])[1]
            groups[g] += v
            if g == "dettes":
                debts += v
            else:
                assets += v
            total += self._sign(a) * v
        dates = sorted({d for a in accs for d, _ in bal.get(a["id"], [])})
        series, cur = [], {}
        by_date = {}
        for a in accs:
            for d, v in bal.get(a["id"], []):
                by_date.setdefault(d, []).append((a, v))
        for d in dates:
            for a, v in by_date[d]:
                cur[a["id"]] = self._sign(a) * v
            series.append({"date": d, "value": round(sum(cur.values()), 2)})
        series = self._with_past(series, accs, bal)
        series_by, cur_d = {}, {}            # même courbe, domaine par domaine (banque, épargne, placements, crypto, biens, dettes)
        for d in dates:
            for a, v in by_date[d]:
                cur_d.setdefault(domain(a), {})[a["id"]] = v
            for k, vals in cur_d.items():
                series_by.setdefault(k, []).append({"date": d, "value": round(sum(vals.values()), 2)})
        past = self.db.kv_get("past", None) or {}
        return {"total": round(total, 2), "assets": round(assets, 2), "debts": round(debts, 2),
                "groups": [{"id": g, "label": GROUPS[g], "value": round(v, 2)} for g, v in groups.items() if v],
                "change_30d": self._move(accs, bal, _ago(30), "", past),
                "moves": self._moves(accs, bal, series, past),
                "moves_by": {k: self._moves([a for a in accs if domain(a) == k], bal, s, {}) for k, s in series_by.items()},
                "series": series, "series_by": series_by, "accounts": len(accs), "with_balance": sum(1 for a in accs if bal.get(a["id"]))}

    def since(self, day: str) -> Optional[float]:
        """Ce que le patrimoine a gagné ou perdu depuis ce jour."""
        return self._move([a for a in self._list() if not a.get("archived")], self._bal(), day, "", self.db.kv_get("past", None) or {})

    def _move(self, accs: list[dict], bal: dict, day: str, least: str, past: dict) -> Optional[float]:
        """L'écart de ces comptes depuis `day`. Un compte ajouté entre-temps n'est pas un gain : il compte à partir de son premier solde connu.
        Rien si aucun point ne se trouve entre `least` et `day`, ni quand un placement suivi tous les jours y a un trou : son écart ne se date pas."""
        pts, ids = past.get("points") or {}, set(past.get("ids") or []) if day < (past.get("until") or "") else set()
        tot, seen, held = 0.0, False, None
        for a in accs:
            h = bal.get(a["id"], [])
            if not h:
                continue
            if a["id"] in ids:                                   # le passé de ces comptes n'est connu que tous ensemble
                held = (held or 0.0) + self._sign(a) * h[-1][1]
                continue
            ref = next((p for p in reversed(h) if p[0] <= day), None)
            if ref and ref[0] >= least:
                seen = True
            elif ref and ref[0] != h[-1][0] and domain(a) in ("placements", "crypto") and self._view(a, h)["linked"]:
                return None
            tot += self._sign(a) * (h[-1][1] - (ref or h[0])[1])
        if held is not None:
            d = max((d for d in pts if d <= day), default="")
            if not d or d < least:
                return None
            tot, seen = tot + held - pts[d], True
        return round(tot, 2) if seen else None

    def _moves(self, accs: list[dict], bal: dict, series: list[dict], past: dict) -> list[dict]:
        """Depuis hier, en 30 jours et en un an ; à défaut, depuis le solde précédent."""
        out: list[dict] = []
        for n, late in ((1, 0), (30, 15), (365, 90)):
            v = self._move(accs, bal, _ago(n), _ago(n + late), past)
            if v is not None and abs(v) >= 0.5 and all(x["value"] != v for x in out):
                out.append({"days": n, "value": v})
        if not out and len(series) > 1:
            d = series[-2]["date"]
            v = self._move(accs, bal, d, d, past)
            if v is not None and abs(v) >= 0.5:
                out.append({"since": d, "value": v})
        return out

    def _with_past(self, series: list[dict], accs: list[dict], bal: dict) -> list[dict]:
        """La courbe d'avant Finanza, telle qu'un service (Finary) l'a gardée pour ses comptes. Les autres comptes s'y ajoutent."""
        p = self.db.kv_get("past", None) or {}
        pts, until, ids = p.get("points") or {}, p.get("until") or "", set(p.get("ids") or [])
        old = sorted(d for d in pts if d < until)
        if not old:
            return series
        others = [(self._sign(a), bal.get(a["id"], [])) for a in accs if a["id"] not in ids]
        days = sorted(set(old) | {d for _, h in others for d, _ in h if old[0] <= d < until})
        out, base, at = [], 0.0, [0] * len(others)
        for d in days:
            base = pts.get(d, base)
            tot = base
            for i, (sign, h) in enumerate(others):
                while at[i] < len(h) and h[at[i]][0] <= d:
                    at[i] += 1
                tot += sign * h[at[i] - 1][1] if at[i] else 0.0
            out.append({"date": d, "value": round(tot, 2)})
        return [x for x in series if x["date"] < old[0]] + out + [x for x in series if x["date"] >= until]

    # --- écriture ---------------------------------------------------------------------------
    @atomic
    def add(self, body: dict) -> dict:
        accs = self._list()
        if len(accs) >= MAX_ACCOUNTS:
            raise ValueError(f"{MAX_ACCOUNTS} comptes au plus.")
        name = _name(body.get("name"))
        if not name:
            raise ValueError("Donne un nom au compte.")
        typ = str(body.get("type") or "courant")
        if typ not in TYPES:
            raise ValueError("Type de compte inconnu.")
        _no_secret(str(body.get("name") or ""))
        a = {"id": "a" + secrets.token_hex(4), "name": name, "type": typ,
             "institution": _name(body.get("institution")), "created": _today()}
        accs.append(a)
        self.db.kv_set("accounts", accs)
        if body.get("balance") not in (None, ""):
            self.set_balance(a["id"], {"amount": body["balance"], "date": body.get("date")})
        return self.history(a["id"])

    @atomic
    def update(self, aid: str, body: dict) -> dict:
        accs = self._list()
        for a in accs:
            if a["id"] == aid:
                if "name" in body:
                    n = _name(body["name"])
                    if not n:
                        raise ValueError("Donne un nom au compte.")
                    a["name"] = n
                if "type" in body:
                    if body["type"] not in TYPES:
                        raise ValueError("Type de compte inconnu.")
                    a["type"] = body["type"]
                if "institution" in body:
                    a["institution"] = _name(body["institution"])
                if "opened" in body:                             # date d'ouverture : l'ancienneté d'un PEA ou d'une assurance vie compte pour l'impôt
                    a.pop("opened", None)
                    if body["opened"]:
                        a["opened"] = _opened(body["opened"])
                if "archived" in body:
                    a["archived"] = bool(body["archived"])
                if "invested" in body:
                    iv = body["invested"]
                    if iv in (None, ""):
                        a.pop("invested", None)
                    else:
                        iv = _amount(iv)
                        if iv < 0:
                            raise ValueError("Le montant versé doit être positif.")
                        a["invested"] = round(iv, 2)
                if "positions" in body:
                    a["positions"] = _positions(body["positions"])
                    a.pop("auto", None)
                if "address" in body:
                    was, a["address"] = a.get("address") or {}, _address(body["address"])
                    if any(was.get(k) != (a["address"] or {}).get(k) for k in ("chain", "addr")):
                        a.pop("avg", None)                                   # autre adresse : le prix moyen suivi ne vaut plus
                    a.pop("auto", None)
                    if not a["address"]:
                        a.pop("address")
                self.db.kv_set("accounts", accs)
                return self.history(aid)
        raise KeyError(aid)

    @staticmethod
    def _live(a: dict) -> bool:
        return not a.get("archived") and bool(a.get("positions") or a.get("cash") or a.get("address") or a.get("exchange"))

    LIVE = ("positions", "address", "exchange", "archived", "cash")      # ce qui fait la valeur d'un compte relié

    def due(self) -> bool:
        """Au moins un compte suit une source, et ses derniers cours ont plus d'une demi-heure."""
        return time.time() - int(self.db.kv_get("auto_refresh_at", 0) or 0) >= AUTO_EVERY_S and any(self._live(a) for a in self._list())

    def refresh(self, src, cur: str, force: bool = False, only: Optional[str] = None, feed: Optional[str] = None) -> int:
        """Recalcule le solde des comptes reliés à une source (positions, adresse). Renvoie le nombre de comptes mis à jour.
        only : un seul compte ; feed : seulement ceux que ce service tient."""
        now = int(time.time())
        with self.db.lock:
            if not force and now - int(self.db.kv_get("auto_refresh_at", 0) or 0) < AUTO_EVERY_S:
                return 0
            if not feed:
                self.db.kv_set("auto_refresh_at", now)
        got, silent = {}, False
        for a in self._list():
            if not self._live(a) or only and a["id"] != only or feed and (a.get("feed") or {}).get("id") != feed:
                continue
            try:
                value, lines = src.value_account(a, cur)
            except Exception as e:                                           # noqa: BLE001  (source injoignable, titre inconnu…)
                got[a["id"]] = (a, None, {**(a.get("auto") or {}), "error": str(e)[:160], "error_at": now})
                silent = silent or isinstance(e, Unreachable)
                continue
            got[a["id"]] = (a, value, {"at": now, "lines": lines})
        n = self._refreshed(got, silent)
        for f in self.after if got else ():
            f()
        return n

    @atomic
    def set_avg(self, avg: dict, only: bool = False) -> None:
        """Prix moyens tenus par le portefeuille crypto : {compte: {crypto: prix, ou None s'il manque}}. only : ces cryptos-là seulement."""
        from .sources import Sources
        accs, dirty = self._list(), False
        for a in accs:
            old, new = a.get("avg") or {}, avg.get(a["id"]) or {}
            new = {**old, **new} if only else new
            if new == old:
                continue
            dirty = True
            a["avg"] = new
            if not new:
                a.pop("avg")
            for x in (a.get("auto") or {}).get("lines") or []:
                if x.get("symbol") in new:
                    for k in ("pru", "cost", "gain", "gain_pct"):
                        x.pop(k, None)
                    if new[x["symbol"]] is not None and x.get("value") is not None:
                        x["pru"] = new[x["symbol"]]
                        Sources._gain(x, x["pru"] * x["qty"])
        if dirty:
            self.db.kv_set("accounts", accs)

    @atomic
    def _refreshed(self, got: dict, silent: bool) -> int:
        """Range les valeurs lues. Les comptes sont relus : l'utilisateur a pu en ajouter, en changer ou en supprimer pendant la lecture des cours."""
        accs, todo = self._list(), []
        for a in accs:
            old, value, auto = got.get(a["id"], (None, None, None))
            if old is None or any(a.get(k) != old.get(k) for k in self.LIVE):
                continue                                                     # calculé sur l'ancien contenu : le prochain passage s'en charge
            a["auto"] = auto
            if value is not None:
                todo.append((a["id"], value))
        self.db.kv_set("accounts", accs)
        for aid, value in todo:
            self.set_balance(aid, {"amount": value, "date": _today()})
        if silent:
            self.db.kv_set("auto_refresh_at", int(time.time()) - AUTO_EVERY_S + RETRY_S)
        return len(todo)

    @atomic
    def set_bank(self, aid: str, link: Optional[dict]) -> None:
        accs = self._list()
        for a in accs:
            if a["id"] == aid:
                was = a.pop("bank", None)
                if link:
                    a["bank"] = link
                    a.pop("bank_was", None)
                elif was and was.get("key"):               # banque retirée : si elle revient, on retrouvera ce compte
                    a["bank_was"] = {k: was[k] for k in ("key", "cur") if was.get(k)}
                self.db.kv_set("accounts", accs)
                return
        raise KeyError(aid)

    @atomic
    def absorb(self, new: str, old: str) -> None:
        """Le compte `new`, que la banque ou un service vient d'apporter, n'est autre que `old`, noté à la main : `old` garde son nom,
        son historique et sa place dans les objectifs, et c'est lui qui est relié désormais."""
        accs = self._list()
        by = {a["id"]: a for a in accs}
        n, o = by.get(new), by.get(old)
        if n is None or o is None or n is o:
            raise KeyError(old)
        k = "bank" if n.get("bank") else "feed"
        if not n.get(k) or not self._by_hand(o, k):
            raise ValueError("Ces deux comptes ne peuvent pas être réunis.")
        o[k] = {x: v for x, v in n[k].items() if x != "ask"}
        if k == "bank":
            o.pop("feed", None)
        if k == "feed":                                       # le service connaît les lignes et les espèces : les siennes remplacent celles notées
            for x in ("positions", "cash", "auto"):
                o.pop(x, None)
                if n.get(x):
                    o[x] = n[x]
        o["institution"] = o.get("institution") or n.get("institution") or ""
        self.db.kv_set("accounts", [a for a in accs if a["id"] != new])
        bal = self._bal()
        pts = {**dict(bal.get(old, [])), **dict(bal.pop(new, []))}
        bal[old] = [[d, pts[d]] for d in sorted(pts)][-MAX_POINTS:]
        self.db.kv_set("balances", bal)
        self._past_id(new, old)

    # --- comptes tenus par un service (Finary, Interactive Brokers) ----------------------------------
    @staticmethod
    def _by_hand(a: dict, k: str = "feed") -> bool:
        """Un compte que l'utilisateur tient lui-même. Des titres notés à la main peuvent laisser la place à ceux d'un service, et le solde
        lu par Finary à celui que la banque donne directement."""
        fed = a.get("feed") and not (k == "bank" and a["feed"].get("id") == "finary")
        return not (a.get("bank") or fed or a.get("address") or a.get("exchange") or k == "bank" and a.get("positions"))

    @atomic
    def set_feed(self, aid: str, link: Optional[dict]) -> None:
        """Confie le compte à un service, ou le reprend : il garde alors ses lignes et son historique, à tenir à la main."""
        accs = self._list()
        a = next((x for x in accs if x["id"] == aid), None)
        if a is None:
            raise KeyError(aid)
        a.pop("feed", None)
        if link:
            a["feed"] = link
        self.db.kv_set("accounts", accs)

    @atomic
    def feed(self, aid: str, positions: list[dict], cash: dict, balance: Optional[float] = None) -> None:
        """Range ce qu'un service vient de lire : des lignes et des espèces, ou un simple solde."""
        accs = self._list()
        a = next((x for x in accs if x["id"] == aid), None)
        if a is None:
            raise KeyError(aid)
        for k, v in (("positions", positions[:FEED_MAX]), ("cash", cash)):
            if v:
                a[k] = v
            else:
                a.pop(k, None)
        if not (positions or cash):
            a.pop("auto", None)
        self.db.kv_set("accounts", accs)
        if not (positions or cash) and balance is not None:
            self.set_balance(aid, {"amount": balance, "date": _today()})

    def maybe_same(self, feed: str) -> list[dict]:
        """Comptes qu'un service vient d'apporter et qui sont peut-être déjà là : tant que l'utilisateur n'a pas répondu, l'argent
        est compté deux fois."""
        accs, out = self.list(), []
        for a in accs:
            f = a.get("feed") or {}
            if f.get("id") == feed and f.get("ask"):
                old = [{k: x[k] for k in ("id", "name", "type", "balance", "date")} for x in accs
                       if x["group"] == a["group"] and (x.get("feed") or {}).get("id") != feed]
                if old:
                    out.append({**{k: a[k] for k in ("id", "name", "type", "balance")}, "bank": a.get("institution") or "", "old": old})
        return out

    @atomic
    def same(self, new: str, old: str) -> Optional[str]:
        """Réponse à « est-ce le même compte ? » pour un service. `old` vide : c'en est un autre. Noté à la main, il est désormais tenu
        par le service ; déjà relié ailleurs, il le reste, et le doublon s'en va. Renvoie le compte qui s'en va."""
        a = self._find(new)
        if not a.get("feed"):
            raise KeyError(new)
        if not old:
            self.set_feed(new, {k: v for k, v in a["feed"].items() if k != "ask"})
            return None
        if self._by_hand(self._find(old)):
            self.absorb(new, old)
        else:
            self._past_id(new, old)
            self.delete(new)
        return new

    @atomic
    def set_past(self, points: dict, ids: list[str]) -> None:
        """Le patrimoine d'avant, donné par un service pour l'ensemble de ses comptes."""
        self.db.kv_set("past", {"points": points, "until": _today(), "ids": ids})

    @atomic
    def _past_id(self, new: str, old: str) -> None:
        p = self.db.kv_get("past", None)
        if p and new in p.get("ids", []):
            self.db.kv_set("past", {**p, "ids": sorted({old if i == new else i for i in p["ids"]})})

    def statement_due(self, aid: str, bal: Optional[dict]) -> bool:
        """Le solde donné par un relevé vaut-il pour ce compte ? Il doit être daté, au moins aussi récent que le dernier connu,
        et le compte ne doit pas déjà suivre une source."""
        if not aid or not bal or not bal.get("date") or bal["date"] > _today():
            return False
        a = next((x for x in self.list() if x["id"] == aid), None)
        return a is not None and not a["linked"] and bal["date"] >= (a["date"] or "")

    @atomic
    def from_statement(self, aid: str, bal: Optional[dict]) -> Optional[float]:
        """Met à jour le solde d'après un relevé importé. Renvoie le nouveau solde, ou rien."""
        if not self.statement_due(aid, bal):
            return None
        self.set_balance(aid, {"amount": bal["amount"], "date": bal["date"]})
        return bal["amount"]

    @atomic
    def set_exchange(self, aid: str, ex: Optional[str]) -> None:
        accs = self._list()
        for a in accs:
            if a["id"] == aid:
                if ex:
                    a["exchange"] = {"id": ex, "since": int(time.time())}
                else:
                    a.pop("exchange", None)
                    if not (a.get("positions") or a.get("address")):
                        a.pop("auto", None)
                self.db.kv_set("accounts", accs)
                return
        raise KeyError(aid)

    def performance(self) -> dict:
        """Plus-values : par ligne (prix de revient noté) ou par compte (montant versé noté)."""
        out, tv, tc = [], 0.0, 0.0
        for a in self.list():
            if a["group"] == "dettes" or a["balance"] is None:
                continue
            lines = [l for l in ((a.get("auto") or {}).get("lines") or [])]
            costed, lines = [l for l in lines if l.get("cost") is not None], [l for l in lines if l.get("kind") != "devise"]
            if costed:
                value = sum(l["value"] for l in costed)
                cost = sum(l["cost"] for l in costed)
                partial = len(costed) < len(lines)
            elif a.get("invested") is not None:
                value, cost, partial = a["balance"], a["invested"], False
            else:
                continue
            gain = value - cost
            out.append({"id": a["id"], "name": a["name"], "type_label": a["type_label"], "value": round(value, 2), "cost": round(cost, 2),
                        "gain": round(gain, 2), "gain_pct": round(gain / cost * 100, 2) if cost else None, "partial": partial,
                        "lines": [{k: l.get(k) for k in ("symbol", "name", "qty", "pru", "price", "currency", "value", "cost", "gain", "gain_pct")} for l in costed]})
            tv, tc = tv + value, tc + cost
        out.sort(key=lambda x: -x["value"])
        return {"accounts": out, "value": round(tv, 2), "cost": round(tc, 2), "gain": round(tv - tc, 2),
                "gain_pct": round((tv - tc) / tc * 100, 2) if tc else None}

    @atomic
    def delete(self, aid: str) -> list[dict]:
        accs = self._list()
        rest = [a for a in accs if a["id"] != aid]
        if len(rest) == len(accs):
            raise KeyError(aid)
        self.db.kv_set("accounts", rest)
        bal = self._bal()
        bal.pop(aid, None)
        self.db.kv_set("balances", bal)
        return self.list()

    @atomic
    def set_balance(self, aid: str, body: dict) -> dict:
        self._find(aid)
        d, v = _date(body.get("date")), _amount(body.get("amount"))
        bal = self._bal()
        pts = [p for p in bal.get(aid, []) if p[0] != d]
        if len(pts) >= MAX_POINTS:
            raise ValueError("Trop de soldes enregistrés pour ce compte.")
        pts.append([d, v])
        pts.sort(key=lambda p: p[0])
        bal[aid] = pts
        self.db.kv_set("balances", bal)
        return self.history(aid)

    @atomic
    def delete_balance(self, aid: str, date: str) -> dict:
        self._find(aid)
        bal = self._bal()
        pts = bal.get(aid, [])
        rest = [p for p in pts if p[0] != date]
        if len(rest) == len(pts):
            raise KeyError(date)
        bal[aid] = rest
        self.db.kv_set("balances", bal)
        return self.history(aid)


# --- cartes posées sur les pages ---------------------------------------------------------------
CARD_TYPES = ("vue", "a-venir", "h-placements", "h-epargne", "lignes", "mois", "s-plusvalue", "s-investi", "s-crypto", "s-lignes", "s-coussin", "s-effort", "s-epargne-mois", "s-revenus", "s-depense", "s-reste", "s-noncl", "d-placements", "d-epargne", "d-crypto", "d-banque", "patrimoine", "repartition", "evolution", "comptes", "a-jour", "marches", "cryptos", "devises", "inflation", "bce", "sentiment", "budget-mois", "budget-analyse", "budget-categories", "budget-evolution", "operations", "objectifs", "projection", "performance", "suivi", "etf-monde", "plan", "impots", "paie", "veille", "dca", "plaisir", "planifiees", "abonnements",
              "idees", "peur", "agenda", "mouvements", "rendement", "afaire", "charges", "achats", "fin-mois", "s-reserve", "s-plaisir")
MAX_CARDS = 24


class Cards:
    """Quelles cartes sont sur quelle page. Leur place et leur taille sont gardées à part (layouts)."""

    def __init__(self, db: Database):
        self.db = db

    def _all(self) -> dict:
        return self.db.kv_get("cards", None) or {}

    def list(self, pid: str) -> list[dict]:
        return self._all().get(pid, [])

    @atomic
    def add(self, pid: str, typ: str, pages: list[dict]) -> list[dict]:
        if pid not in {p["id"] for p in pages}:
            raise KeyError(pid)
        if typ not in CARD_TYPES:
            raise ValueError("Carte inconnue.")
        allc = self._all()
        cur = allc.get(pid, [])
        if len(cur) >= MAX_CARDS:
            raise ValueError(f"{MAX_CARDS} cartes au plus par page.")
        cur.append({"id": "k" + secrets.token_hex(3), "type": typ})
        allc[pid] = cur
        self.db.kv_set("cards", allc)
        return cur

    @atomic
    def remove(self, pid: str, cid: str) -> list[dict]:
        allc = self._all()
        cur = allc.get(pid, [])
        rest = [c for c in cur if c["id"] != cid]
        if len(rest) == len(cur):
            raise KeyError(cid)
        allc[pid] = rest
        self.db.kv_set("cards", allc)
        return rest

    @atomic
    def drop_page(self, pid: str) -> None:
        allc = self._all()
        if allc.pop(pid, None) is not None:
            self.db.kv_set("cards", allc)

    def count(self) -> int:
        return sum(len(v) for v in self._all().values())

    @staticmethod
    def valid_type(typ: Optional[str]) -> bool:
        return typ in CARD_TYPES
