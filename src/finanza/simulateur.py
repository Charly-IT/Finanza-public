"""Simulateur crypto : fait tourner regimes.py sur les cours publics d'Hyperliquid, avec de l'argent fictif.

Aucun ordre, aucun compte, aucune clé. La simulation avance bougie par bougie : si Finanza était fermé, elle rattrape les bougies
manquées dans l'ordre, comme si elle avait tourné.

`simu_etat` : la simulation, propre à cet appareil (elle change à chaque bougie). `simulateur` : sa copie, rafraîchie quelques fois par
jour, qui suit le compte ; un autre appareil repart d'elle et rejoue la suite sur les mêmes cours, donc arrive au même point.
`simu_tests` : les tests sur le passé."""
from __future__ import annotations

import bisect
import datetime as dt
import threading
import time
from typing import Callable, Optional

from . import regimes as rg
from .accounts import _amount
from .sources import SourceError

ETAT, COPIE, TESTS = "simu_etat", "simulateur", "simu_tests"
URL = "https://api.hyperliquid.xyz/info"
# Les 30 plus échangées d'Hyperliquid au 24/12/2026 (99 % du volume), sauf celles dont l'écart entre achat et vente dépasse 0,08 %.
# kPEPE : contrat sur 1 000 PEPE.
CRYPTOS = ("BTC", "ETH", "ZEC", "HYPE", "SOL", "XRP", "PUMP", "NEAR", "ENA", "XMR", "ONDO", "VVV", "WLD", "LIT", "STRK",
           "WLFI", "kPEPE", "DOGE", "UNI", "MON", "SUI", "AAVE", "BNB", "TAO", "LINK", "XPL", "ADA", "ASTER", "FET", "ARB")
BOUGIES = {"1m": 60_000, "5m": 300_000, "15m": 900_000, "1h": 3_600_000}     # durée en millisecondes
MAX_BOUGIES = 5000                                                            # limite du service
LIMITE = 1050                                                                 # le service accepte 1 200 par minute et par adresse
FENETRE = rg.CHAUFFE + rg.APPRENTISSAGE + 80                                  # bougies gardées en mémoire
TEST_S, COPIE_S = 24 * 3600, 6 * 3600


def _iso(ms: Optional[int]) -> Optional[str]:
    return None if ms is None else dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).isoformat()


class Debit:
    """Partage la limite par minute entre la simulation et les tests sur le passé, qui ont un plafond à eux pour ne jamais la retarder."""

    def __init__(self, limite: int = LIMITE):
        self.limite, self._pris, self._lock = limite, [], threading.Lock()

    def attente(self, poids: int, voie: str = "simulation", plafond: int = LIMITE) -> float:
        """0 : la demande peut partir. Sinon : secondes à attendre avant de redemander."""
        with self._lock:
            now = time.monotonic()
            self._pris = [x for x in self._pris if now - x[0] < 60]
            total, mine = sum(x[1] for x in self._pris), sum(x[1] for x in self._pris if x[2] == voie)
            if not self._pris or (total + poids <= self.limite and mine + poids <= plafond):
                self._pris.append((now, poids, voie))
                return 0.0
            return max(0.2, min(5.0, 60 - (now - self._pris[0][0])))


class Simulateur:
    def __init__(self, db, src, lire: Optional[Callable] = None, bump: Optional[Callable] = None):
        self.db, self.src, self.bump = db, src, bump
        self.lire = lire or self._hyperliquid                   # (crypto, bougie, depuis) → bougies closes ; remplaçable dans les tests
        self.debit = Debit() if lire is None else None
        self._lock, self._runs, self._stop = threading.RLock(), {}, threading.Event()
        self._mem: dict[str, list] = {}
        self._lus = (None, 0)

    # --- cours ------------------------------------------------------------------------------------------
    def _hyperliquid(self, coin: str, bougie: str, depuis: int) -> list[list]:
        now = int(time.time() * 1000)
        rows = self.src.live("hyperliquid", URL, {"type": "candleSnapshot", "req": {"coin": coin, "interval": bougie, "startTime": int(depuis), "endTime": now}})
        return sorted([int(r["t"]), float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"]), float(r["v"])] for r in rows or [] if int(r["T"]) < now)

    def _demander(self, coin: str, bougie: str, depuis: int, voie: str = "simulation", plafond: int = LIMITE) -> list:
        """Demande des bougies, en attendant son tour s'il le faut."""
        if self.debit:
            n = (int(time.time() * 1000) - depuis) // BOUGIES[bougie]
            while (s := self.debit.attente(21 + max(0, n) // 60, voie, plafond)):       # coût annoncé par le service : 20, plus 1 par tranche de 60
                if self._stop.wait(s):
                    raise SourceError("Finanza s'arrête.")
        return self.lire(coin, bougie, depuis)

    def _bougies(self, coin: str, bougie: str, t0: int) -> list:
        """Bougies closes les plus récentes : la mémoire est complétée par ce qui manque, rien n'est relu deux fois."""
        pas, old = BOUGIES[bougie], self._mem.get(coin) or []
        depuis = old[-1][0] + 1 if old else max(t0 - FENETRE * pas, int(time.time() * 1000) - (MAX_BOUGIES - 1) * pas)
        self._mem[coin] = (old + [b for b in self._demander(coin, bougie, depuis) if not old or b[0] > old[-1][0]])[-MAX_BOUGIES:]
        return self._mem[coin]

    # --- commandes ----------------------------------------------------------------------------------------
    def _etat(self) -> Optional[dict]:
        """La simulation de cet appareil, ou celle qui a suivi le compte."""
        S = self.db.kv_get(ETAT, None)
        return S if S is not None else self.db.kv_get(COPIE, None)

    def _garder(self, S: dict, copie: bool = False) -> None:
        with self.db.lock:
            old = self.db.kv_get(COPIE, None) or {}
            if copie or time.time() - (old.get("copie") or 0) > COPIE_S or old.get("debut") != S.get("debut"):
                S["copie"] = int(time.time())
                self.db.kv_set(COPIE, S)
            self.db.kv_set(ETAT, S)

    def start(self, body: dict) -> dict:
        """Nouvelle simulation : elle remplace la précédente."""
        capital, bougie, mise = round(_amount(body.get("capital")), 2), str(body.get("bougie") or "1m"), str(body.get("mise") or "fixe")
        if not 10 <= capital <= 1_000_000:
            raise ValueError("Choisis un capital fictif entre 10 et 1 000 000.")
        if bougie not in BOUGIES or mise not in ("fixe", "kelly"):
            raise ValueError("Réglage inconnu.")
        if self.debit and not self.src.installed("hyperliquid"):
            self.src.install("hyperliquid")                     # la source se met en route avec la première simulation
        with self._lock:
            essais = ((self.db.kv_get(TESTS, None) or {}).get(bougie) or {}).get("essais")
            S, now = rg.nouveau(capital, mise, essais), int(time.time() * 1000)
            S.update({"bougie": bougie, "debut": now, "marche": True, "vu": None, "erreur": None, "amorce": bool(essais), "courbe": [[now, capital, capital]]})
            self._mem = {}
            self._garder(S, True)
        self.run()
        return self.state()

    def pause(self, marche: bool) -> dict:
        with self._lock:
            S = self._etat()
            if not S:
                raise ValueError("Aucune simulation en cours.")
            now = int(time.time() * 1000)
            for nom, c in S["cryptos"].items():
                if not marche and c.get("pos"):                 # pause : les positions fictives se ferment au dernier cours connu
                    rg.fermer(S, nom, c["prix"], now, "pause")
                c["att"] = None
                if marche and not S["marche"]:                  # reprise : ce qui s'est passé pendant la pause n'est pas joué
                    c["t"] = now
            S["marche"] = bool(marche)
            self._garder(S, True)
        if marche:
            self.run()
        return self.state()

    def drop(self) -> dict:
        with self._lock:
            for k in (ETAT, COPIE):
                self.db.kv_set(k, None)
            self._mem = {}
        return self.state()

    # --- moteur ----------------------------------------------------------------------------------------------
    def due(self) -> bool:
        """Une nouvelle bougie est-elle close depuis le dernier passage ?"""
        S = self._etat()
        if not S or not S.get("marche") or self.debit and not self.src.installed("hyperliquid"):
            return False
        pas = BOUGIES[S["bougie"]]
        return not S.get("vu") or int(time.time() * 1000) // pas > S["vu"] // pas

    def tick(self) -> None:
        """Appelé en fond : avance la simulation, et refait les tests une fois par jour. Sans simulation, ne fait rien."""
        if self.due():
            self.run()

    def run(self) -> None:
        for nom, fn in (("jeu", self.advance), ("tests", self.backtest)):
            t = self._runs.get(nom)
            if nom == "tests" and not (self._etat() or {}).get("vu"):
                continue                                         # d'abord la première lecture de la simulation, sans rien lui prendre
            if t is None or not t.is_alive():                   # chacun dans son fil : la première lecture prend une à deux minutes
                self._runs[nom] = threading.Thread(target=self._calme, args=(fn,), name=f"simulateur-{nom}", daemon=True)
                self._runs[nom].start()

    def _calme(self, fn: Callable) -> None:
        try:
            fn()
        except Exception as e:                                   # noqa: BLE001  la simulation reprendra au prochain passage
            from . import support
            print("Simulateur :", e)
            support.note("simulateur", e)

    @staticmethod
    def _t0(S: dict, coin: str) -> int:
        """Première bougie à jouer. Une crypto arrivée en cours de route ne joue pas ce qui s'est passé avant elle."""
        return (S["cryptos"].get(coin) or {}).get("t") or S.get("vu") or S["debut"]

    def advance(self) -> None:
        """Joue toutes les bougies closes depuis le dernier passage."""
        S = self._etat()
        if not S or not S.get("marche"):
            return
        debut, bougie, pas, now = S["debut"], S["bougie"], BOUGIES[S["bougie"]], int(time.time() * 1000)
        cours, erreur = {}, None
        for coin in CRYPTOS:                                     # lecture des cours, sans bloquer les commandes
            try:
                bars = self._bougies(coin, bougie, self._t0(S, coin))
            except (SourceError, KeyError, TypeError, ValueError) as exc:
                erreur = str(exc)[:160]
                continue
            cours[coin] = [b for b in bars if b[0] + pas <= now]                       # toutes s'arrêtent à la même bougie
            self._lus = (debut, len(cours))
        prep: dict = {}
        for coin, bars in cours.items():
            t0 = self._t0(S, coin)
            bars = bars[-(FENETRE + sum(b[0] >= t0 for b in bars)):]
            if len(bars) >= rg.CHAUFFE + rg.APPRENTISSAGE:
                prep[coin] = (rg.prepare(bars), t0)
        appris: dict = {}
        for c, (d, t0) in prep.items():                          # modèle absent ou trop ancien : réappris sur les bougies d'avant celles à jouer
            C = S["cryptos"].get(c) or {}
            if not C.get("modele") or (d["t"][-1] - C.get("appris", 0)) / pas >= rg.REAPPREND:
                fin = max(bisect.bisect_left(d["t"], t0 - pas + 1), rg.CHAUFFE + rg.APPRENTISSAGE)       # bougies closes à ce moment-là
                m = rg.apprendre(d["obs"][fin - rg.APPRENTISSAGE:fin])
                if m:
                    appris[c] = {"modele": m, "appris": int(d["t"][fin - 1])}
                time.sleep(rg.SOUFFLE)
        with self._lock:
            S = self._etat()
            if not S or not S.get("marche") or S["debut"] != debut:                    # mise en pause ou remplacée pendant la lecture
                return
            lots = {}
            for c, (d, _t) in prep.items():
                C = S["cryptos"].setdefault(c, {"pos": None, "att": None})
                C.update(appris.get(c, {}))
                if not C.get("modele"):
                    continue
                i0 = max(bisect.bisect_left(d["t"], self._t0(S, c)), rg.CHAUFFE)
                av = max(rg.CHAUFFE, i0 - 200)                   # le filtre reprend un peu avant : son état de départ s'oublie vite
                P = rg.filtre(C["modele"], d["obs"][av:])
                C.update({"p": [round(x, 4) for x in P[-1]], "prix": d["c"][-1], "t": max(int(d["t"][-1]) + 1, self._t0(S, c)), "mini": d["c"][-60:]})
                if i0 < len(d["t"]):
                    lots[c] = (d, i0, P[i0 - av:])
            if lots:
                rg.avancer(S, lots)
            if prep:
                S["vu"] = now
            S["erreur"] = erreur
            self._garder(S)
            for c in prep:                                       # déjà joué : on ne garde que ce qui sert à la suite
                del self._mem[c][:-(FENETRE + 300)]

    def backtest(self, force: bool = False) -> None:
        """Test sur le passé, aux quatre échelles de temps. Refait une fois par jour au plus."""
        T, S = self.db.kv_get(TESTS, None) or {}, self._etat() or {}
        plafond = 420 if S.get("marche") and S.get("bougie") == "1m" else 900           # à 1 min, la simulation relit tout chaque minute
        for bougie, pas in sorted(BOUGIES.items(), key=lambda x: x[0] != S.get("bougie")):          # celle de la simulation d'abord
            old = T.get(bougie) or {}
            if not force and old.get("suivies") == list(CRYPTOS) and time.time() - old.get("fait", 0) < TEST_S:
                continue
            cours, depuis = {}, int(time.time() * 1000) - (MAX_BOUGIES - 1) * pas
            for coin in CRYPTOS:
                try:
                    cours[coin] = self._demander(coin, bougie, depuis, "tests", plafond)
                except (SourceError, KeyError, TypeError, ValueError):
                    if self._stop.is_set():
                        return
            r = rg.tester(cours, 250.0)
            if r:
                T[bougie] = {**r, "fait": time.time(), "suivies": list(CRYPTOS)}
                with self.db.lock:
                    self.db.kv_set(TESTS, T)
        with self._lock:                                         # la simulation en cours profite des essais du passé (mise Kelly)
            S = self._etat()
            if S and not S.get("amorce") and (T.get(S["bougie"]) or {}).get("essais"):
                S["essais"] = {e: (T[S["bougie"]]["essais"][e] + S["essais"][e])[-rg.MEMOIRE:] for e in rg.STATES}
                S["amorce"] = True
                self._garder(S)

    # --- affichage ----------------------------------------------------------------------------------------------
    def state(self) -> dict:
        S, T = self._etat(), self.db.kv_get(TESTS, None) or {}
        tests = [{"bougie": b, **{k: v for k, v in T[b].items() if k not in ("essais", "fait", "suivies")}, "cryptos": len(T[b]["cryptos"])} for b in BOUGIES if b in T]
        base = {"actif": bool(S), "seuil": rg.SEUIL, "etats": list(rg.STATES), "cout": 2 * (rg.FRAIS + rg.GLISSEMENT), "tests": tests, "total": len(CRYPTOS)}
        if not S:
            return base
        if self.due():
            self.run()
        cryptos, latent = [], 0.0
        for c in CRYPTOS:
            C = S["cryptos"].get(c) or {}
            if not C.get("p"):
                continue
            k, pos = C["p"].index(max(C["p"])), C.get("pos")
            if pos:
                r = rg.resultat(pos, C["prix"])
                latent += pos["mise"] * r
                pos = {**pos, "r": r, "gain": pos["mise"] * r, "t": _iso(pos["t"])}
            cryptos.append({"crypto": c, "p": C["p"], "etat": rg.STATES[k], "confiance": C["p"][k], "prix": C["prix"], "mini": C.get("mini") or [],
                            "A": C["modele"]["A"], "pos": pos})
        valeur, (debut, lus) = S["solde"] + latent, self._lus
        courbe = S["courbe"] + ([[S["vu"], round(valeur, 4), None]] if S.get("vu") else [])
        return {**base, "marche": S["marche"], "bougie": S["bougie"], "mise": S["mise"], "capital": S["capital"], "debut": _iso(S["debut"]),
                "vu": _iso(S.get("vu")), "erreur": S.get("erreur"), "valeur": round(valeur, 2), "sans_frais": round(S["sans_frais"], 2),
                "joues": S["joues"], "gagnants": S["gagnants"], "ecartes": S["ecartes"], "cryptos": cryptos,
                "essais": {e: rg.kelly(S["essais"][e]) for e in rg.STATES}, "lus": lus if debut == S["debut"] else 0,
                "journal": [{**j, "de": _iso(j["de"]), "a": _iso(j["a"])} for j in reversed(S["journal"][-40:])], "courbe": [[_iso(t), v] for t, v, _ in courbe]}
