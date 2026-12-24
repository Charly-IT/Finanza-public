"""Simulateur crypto : quatre états de marché, règles, portefeuille fictif, rattrapage après un arrêt (cours inventés)."""
import json
import math
import random
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from finanza import regimes as rg
from finanza import simulateur as sm
from finanza.api import create_app
from finanza.sources import SourceError

PAS = 60_000
T0 = 1_800_000_000_000 // PAS * PAS


@pytest.fixture(autouse=True)
def _vite(monkeypatch):
    monkeypatch.setattr(rg, "SOUFFLE", 0)


def bougies(n, seed=1, phases=((0.0009, 0.0008), (0.0, 0.0008), (-0.0009, 0.0008), (0.0, 0.0003)), long=150):
    """Marché inventé : hausse, calme, baisse, resserrement, en boucle."""
    rnd, p, out = random.Random(seed), 100.0, []
    for i in range(n):
        mu, sd = phases[(i // long) % len(phases)]
        o = p
        p *= math.exp(rnd.gauss(mu, sd))
        h, l = max(o, p) * (1 + abs(rnd.gauss(0, sd / 2))), min(o, p) * (1 - abs(rnd.gauss(0, sd / 2)))
        out.append([T0 + i * PAS, o, h, l, p, 1.0])
    return out


def test_les_etats_sont_nommes_et_les_tendances_reconnues():
    d = rg.prepare(bougies(3000))
    m = rg.apprendre(d["obs"][200:1700])
    P = rg.filtre(m, d["obs"][1700:])
    assert all(abs(sum(p) - 1) < 1e-9 for p in P) and all(abs(sum(r) - 1) < 1e-9 for r in m["A"])
    ici = [(P[i - 1700], (i // 150) % 4) for i in range(1700, 3000) if i % 150 > 40]        # début de phase : le modèle a le droit d'hésiter
    moy = lambda phase, etat: (lambda x: sum(x) / len(x))([p[etat] for p, f in ici if f == phase])  # noqa: E731
    assert moy(0, 0) > 0.6 and moy(2, 1) > 0.6 and moy(0, 1) < 0.1


def test_ne_regarde_jamais_la_suite():
    b = bougies(2200)
    a, c = rg.prepare(b), rg.prepare(b[:1900])
    for k in ("atr", "ef", "haut", "bas"):
        assert a[k][25:1900] == c[k][25:], k
    assert a["obs"][:1900] == c["obs"]
    m = rg.apprendre(a["obs"][200:1700])
    assert rg.filtre(m, a["obs"])[:1900] == rg.filtre(m, c["obs"])
    assert a["haut"][50] == max(x[2] for x in b[30:50])                  # la bougie en cours n'est pas dans sa fourchette


def test_sorties_prudentes():
    d = lambda o, h, l, c: {"o": [o], "h": [h], "l": [l], "c": [c]}  # noqa: E731
    pos = lambda s: {"etat": "monte", "sens": s, "entree": 100.0, "stop": 100 - s * 1.2, "but": 100 + s * 1.8, "t": 0, "n": 0}  # noqa: E731
    assert rg.suivre(pos(1), d(100, 102, 98, 101), 0, 1.0) == (98.8, "protection")       # les deux touchés : protection d'abord
    assert rg.suivre(pos(1), d(97, 99, 96, 98), 0, 1.0) == (97, "protection")             # trou à l'ouverture : prix réel, pire
    assert rg.suivre(pos(1), d(100, 102, 99.5, 101), 0, 1.0) == (101.8, "objectif")
    assert rg.suivre(pos(-1), d(100, 100.5, 98, 99), 0, 1.0) == (98.2, "objectif")
    assert rg.suivre(pos(-1), d(100, 101.5, 98, 99), 0, 1.0) == (101.2, "protection")
    assert rg.suivre(pos(1), d(100, 100.5, 99.5, 100.2), 0, 0.3) == (100.2, "etat")
    assert rg.suivre(pos(1), d(100, 100.5, 99.5, 100.2), 0, 0.9) is None


def test_frais_et_kelly():
    assert rg.resultat({"sens": 1, "entree": 100.0}, 100.0) == pytest.approx(-0.0013)      # rien n'a bougé : on perd les frais
    assert rg.resultat({"sens": -1, "entree": 100.0}, 99.0) == pytest.approx(0.01 - 0.0013)
    assert rg.kelly([0.01] * 40 + [-0.01] * 60)["mise"] == 0                               # pas d'avantage : pas de mise
    assert rg.kelly([0.01] * 11 + [-0.01] * 9)["mise"] == 0                                # trop peu d'essais
    assert rg.kelly([0.01] * 55 + [-0.01] * 45)["mise"] == pytest.approx(0.05)
    assert rg.kelly([0.01] * 90 + [-0.01] * 10)["mise"] == rg.MISE_MAX


def test_test_sur_le_passe_sans_levier():
    cours = {c: bougies(3000, i) for i, c in enumerate("ABCDEF")}
    r = rg.tester(cours, 250.0)
    assert r["positions"] > 50 and r["net"] == pytest.approx(r["brut"] - 0.0013) and r["sans_frais"] > r["solde"]
    assert rg.tester({"A": bougies(500)}, 250.0) is None
    S, prep = rg.nouveau(250.0), {c: rg.prepare(b) for c, b in cours.items()}
    P = {c: rg.filtre(rg.apprendre(d["obs"][120:1620]), d["obs"][1620:]) for c, d in prep.items()}
    for i in range(0, 1300, 10):
        rg.avancer(S, {c: (prep[c], 1620 + i, P[c][i:i + 10]) for c in prep})
        ouvertes = [x["pos"]["mise"] for x in S["cryptos"].values() if x["pos"]]
        assert sum(ouvertes) <= S["solde"] * 1.02 and all(m <= S["solde"] * 0.21 for m in ouvertes)     # jamais plus que le capital
    r = rg.tester({"A": cours["A"], "B": cours["B"], "NEUVE": bougies(1900, 3)}, 250.0)
    assert sorted(r["cryptos"]) == ["A", "B"]                              # une crypto récente ne raccourcit pas le test


def test_les_signaux_les_plus_surs_sont_servis_d_abord():
    """Six signaux à la même bougie, de la place pour cinq : le moins sûr est suivi à blanc, quel que soit son nom."""
    d, S = rg.prepare(bougies(300)), rg.nouveau(250.0)
    for n, c in enumerate("ABCDEF"):
        S["cryptos"][c] = {"pos": None, "att": ["monte", 1, 0.81 + n / 100]}
    rg.avancer(S, {c: (d, 250, [[0.97, 0.01, 0.01, 0.01]]) for c in "ABCDEF"})
    mises = {c: x["pos"]["mise"] if x["pos"] else next(j["mise"] for j in S["journal"] if j["crypto"] == c) for c, x in S["cryptos"].items()}
    assert mises["A"] == 0 and all(mises[c] == pytest.approx(50) for c in "BCDEF")


def test_les_demandes_respectent_la_limite(monkeypatch):
    h = SimpleNamespace(t=0.0)
    monkeypatch.setattr(sm, "time", SimpleNamespace(monotonic=lambda: h.t))
    b, longues = sm.Debit(), 0
    while not b.attente(104, "tests", 420):
        longues += 1
    assert longues == 4                                                  # les tests s'arrêtent à leur plafond…
    assert all(b.attente(21) == 0 for _ in range(30))                    # … et les 30 cryptos passent quand même
    assert sum(x[1] for x in b._pris) <= sm.LIMITE and b.attente(104) > 0
    h.t = 61
    assert b.attente(104, "tests", 420) == 0


# ---------- côté serveur ----------
@pytest.fixture
def banc(tmp_path, monkeypatch):
    monkeypatch.setattr(sm, "CRYPTOS", sm.CRYPTOS[:4])                     # quatre suffisent ici, et vont plus vite

    def make(nom="a.db", i=2000):
        h = SimpleNamespace(i=i)
        monkeypatch.setattr(sm, "time", SimpleNamespace(time=lambda: (T0 + h.i * PAS + 1000) / 1000, sleep=lambda s: None, monotonic=lambda: 0.0))
        app = create_app(tmp_path / nom, lock=False)
        svc = app.state.simulateur
        cours = {k: bougies(3000, n) for n, k in enumerate(sm.CRYPTOS)}
        svc.lire = lambda coin, bougie, depuis: [b for b in cours[coin] if b[0] >= depuis and b[0] < T0 + h.i * PAS]
        svc.debit = None
        svc.run = lambda: None                                            # le test fait avancer lui-même
        return h, TestClient(app), svc
    return make


def test_demarrer_verifie_les_reglages(banc):
    _, c, _ = banc()
    d = c.get("/api/simulateur").json()
    assert d["actif"] is False and d["tests"] == [] and d["total"] == 4
    for bad in ({"capital": 1}, {"capital": "abc"}, {"capital": 250, "bougie": "3s"}, {"capital": 250, "mise": "levier"}):
        assert c.post("/api/simulateur", json=bad).status_code == 422, bad
    assert c.put("/api/simulateur", json={"marche": False}).status_code == 422
    d = c.post("/api/simulateur", json={"capital": 250, "bougie": "1m", "mise": "fixe"}).json()
    assert d["actif"] and d["marche"] and d["valeur"] == 250
    assert c.delete("/api/simulateur").json()["actif"] is False


def test_rattraper_donne_le_meme_resultat_que_suivre_en_direct(banc):
    h, c, svc = banc("direct.db")
    c.post("/api/simulateur", json={"capital": 250})
    for i in [*range(2000, 2601, 40), 2600]:
        h.i = i
        svc.advance()
    direct = svc._etat()

    h, c, svc = banc("retard.db")
    c.post("/api/simulateur", json={"capital": 250})
    svc.advance()
    copie = json.loads(json.dumps(svc.db.kv_get(sm.COPIE, None)))
    svc._mem = {}                                                        # Finanza redémarré : plus rien en mémoire
    h.i = 2600
    svc.advance()
    retard = svc._etat()
    cle = lambda S: [(j["crypto"], j["de"], j["a"], j["motif"]) for j in S["journal"]]  # noqa: E731
    assert len(direct["journal"]) > 5 and cle(direct) == cle(retard)
    assert direct["solde"] == pytest.approx(retard["solde"], abs=1e-3)
    assert min(j["de"] for j in direct["journal"]) >= T0 + 2000 * PAS      # rien n'est joué avant le démarrage

    h, c, svc = banc("autre.db", 2600)                                   # autre appareil : il repart de la copie qui suit le compte
    svc.db.kv_set(sm.COPIE, copie)
    svc.advance()
    assert cle(svc._etat()) == cle(direct) and svc._etat()["solde"] == pytest.approx(direct["solde"], abs=1e-3)


def test_affichage_pause_et_tests(banc):
    h, c, svc = banc()
    c.post("/api/simulateur", json={"capital": 500})
    h.i = 2400
    svc.advance()
    d = c.get("/api/simulateur").json()
    assert len(d["cryptos"]) == 4 and d["joues"] > 0 and d["erreur"] is None and d["courbe"][0][1] == 500
    for x in d["cryptos"]:
        assert sum(x["p"]) == pytest.approx(1, abs=0.01) and x["confiance"] == max(x["p"]) and len(x["mini"]) == 60
    c.put("/api/simulateur", json={"marche": False})
    S = svc._etat()
    assert not any(x["pos"] for x in S["cryptos"].values()) and svc.due() is False
    h.i = 2700
    svc.advance()
    assert svc._etat()["solde"] == S["solde"]                              # en pause : rien ne bouge
    c.put("/api/simulateur", json={"marche": True})
    h.i = 2900
    svc.advance()
    apres = [j for j in svc._etat()["journal"] if j["motif"] != "pause" and j["de"] >= T0 + 2400 * PAS]
    assert apres and all(j["de"] >= T0 + 2700 * PAS for j in apres)        # la pause n'est pas rejouée
    svc.backtest()
    d = c.get("/api/simulateur").json()
    assert [t["bougie"] for t in d["tests"]] == ["1m", "5m", "15m", "1h"] and all("essais" not in t for t in d["tests"])
    assert max(len(x) for x in svc._mem.values()) <= sm.FENETRE + 300


def test_recommencer_pendant_une_lecture(banc):
    h, c, svc = banc()
    c.post("/api/simulateur", json={"capital": 250})
    lire, vus = svc.lire, []

    def source(coin, bougie, depuis):
        vus.append(coin)
        if len(vus) == 3:                                                # une commande arrive pendant la lecture
            h.i += 5
            c.post("/api/simulateur", json={"capital": 900})
        return lire(coin, bougie, depuis)
    svc.lire = source
    svc.advance()
    S = svc._etat()
    assert S["capital"] == S["solde"] == 900 and S["cryptos"] == {} and S["vu"] is None
    svc.advance()
    assert len(svc._etat()["cryptos"]) == 4


def test_une_panne_est_dite_sans_rien_casser(banc):
    _, c, svc = banc()
    c.post("/api/simulateur", json={"capital": 250})

    def panne(*_a):
        raise SourceError("Le service a répondu 503.")
    svc.lire = panne
    svc.advance()
    d = c.get("/api/simulateur").json()
    assert d["erreur"] == "Le service a répondu 503." and d["valeur"] == 250 and d["cryptos"] == []


def test_source_publique_en_lecture_seule(tmp_path):
    app, vus = create_app(tmp_path / "s.db", lock=False), []

    def poster(url, body=None):
        vus.append((url, body))
        row = lambda t, T: {"t": t, "T": T, "o": "1", "h": "2", "l": "0.5", "c": "1.5", "v": "3"}  # noqa: E731
        return {"universe": []} if body["type"] == "meta" else [row(2, 3), row(1, 2), row(4, 10 ** 15)]
    app.state.sources.get = poster
    s = app.state.simulateur
    app.state.sources.install("hyperliquid")
    assert s.lire("BTC", "1m", 0) == [[1, 1.0, 2.0, 0.5, 1.5, 3.0], [2, 1.0, 2.0, 0.5, 1.5, 3.0]]         # bougies closes seulement
    assert all(u == "https://api.hyperliquid.xyz/info" for u, _ in vus)                                       # jamais le point d'accès des ordres
    assert len(sm.CRYPTOS) == len(set(sm.CRYPTOS)) == 30
    app.state.sources.uninstall("hyperliquid")
    with pytest.raises(SourceError):
        s.lire("BTC", "1m", 0)
