"""Alertes : règles, déclenchement une seule fois, réarmement, journal."""
import datetime as dt

from fastapi.testclient import TestClient

from finanza.api import create_app

SENT = []


def _c(tmp_path):
    from tests.test_sources import fake
    app = create_app(str(tmp_path / "f.db"), lock=False)
    app.state.sources.get = fake
    app.state.alerts.notify = lambda t, b: SENT.append((t, b)) or True
    return TestClient(app)


def test_alertes(tmp_path):
    SENT.clear()
    c = _c(tmp_path)
    c.post("/api/sources/yahoo")
    c.put("/api/profile", json={"country": "MA", "currency": "EUR"})   # pas de calendrier fiscal : le résultat ne dépend pas du jour où le test tourne
    old = (dt.date.today() - dt.timedelta(days=60)).isoformat()
    c.post("/api/accounts", json={"name": "Livret", "type": "livret", "balance": 100, "date": old})
    c.post("/api/goals", json={"name": "Déjà là", "target": 50, "saved": 80})
    for body in ({"kind": "soldes", "days": 31}, {"kind": "cours", "source": "bourse", "symbol": "cw8.pa", "dir": "above", "price": 90},
                 {"kind": "objectif"}, {"kind": "budget", "pct": 100}):
        assert c.post("/api/alerts", json=body).status_code == 200
    assert c.post("/api/alerts", json={"kind": "cours", "symbol": "X", "dir": "?", "price": 1}).status_code == 422
    r = c.post("/api/alerts/check").json()
    assert r["fired"] == 2 and r["unread"] == 2                       # solde ancien + cours (100 > 90) ; l'objectif déjà atteint ne compte pas
    assert {t for t, _ in SENT} == {"Soldes à mettre à jour", "CW8.PA : 100,00 EUR"}
    assert c.post("/api/alerts/check").json()["fired"] == 0          # pas deux fois
    g = c.post("/api/goals", json={"name": "Voyage", "target": 10, "saved": 20}).json()
    assert c.post("/api/alerts/check").json()["fired"] == 1
    assert c.put("/api/alerts", json={"seen": True}).json()["unread"] == 0
    rid = c.get("/api/alerts").json()["rules"][0]["id"]
    assert len(c.delete(f"/api/alerts/{rid}").json()["rules"]) == 8


# --- comptes reliés ----------------------------------------------------------------------------------------------------------------
def _seul(tmp_path, comptes):
    """Une app qui ne garde que l'alerte « Comptes », sur des comptes donnés."""
    sent = []
    a = create_app(str(tmp_path / "f.db"), background=False, lock=False)
    al = a.state.alerts
    al.notify, al.bank, al.links = (lambda t, b: sent.append((t, b)) or True), None, ()
    al.acc = type("Comptes", (), {"list": lambda s, archived=False: comptes})()
    st = al._st()
    st["rules"] = [r for r in st["rules"] if r["kind"] == "soldes"]
    al._save(st)
    return al, sent


def _wallet(lines, **auto):
    return {"id": "w", "name": "Portefeuille", "type": "crypto", "linked": True, "age_days": 0, "address": {"chain": "bitcoin", "addr": "x"},
            "auto": {"at": 1, "lines": lines, **auto}}


def test_liaison_en_panne_signalee_une_fois(tmp_path, monkeypatch):
    al, sent = _seul(tmp_path, [])
    st = {"on": True, "error": "Le code d'accès n'est plus valable."}
    al.links = (("Courtier", lambda: st), ("Coupé", lambda: {"on": False, "error": "x"}))
    t = [1_000_000]
    monkeypatch.setattr("finanza.alerts.time.time", lambda: t[0])
    al.check()
    assert sent == []                                        # une panne qui vient de commencer ne dérange personne
    for _ in range(3):
        t[0] += 6 * 3600
        al.check()
    assert sent == [("Liaison à vérifier : Courtier", "Le code d'accès n'est plus valable.")]
    st["error"] = None
    al.check()
    st["error"] = "Autre panne."
    al.check()
    t[0] += 7 * 3600
    al.check()
    assert [b for _, b in sent] == ["Le code d'accès n'est plus valable.", "Autre panne."]


def test_cryptos_recues_ou_sorties(tmp_path):
    btc = {"symbol": "bitcoin", "kind": "crypto", "name": "Bitcoin", "qty": 0.01, "value": 800.0}
    comptes = [_wallet([btc])]
    al, sent = _seul(tmp_path, comptes)
    al.check()
    assert sent == []                                        # première lecture : point de départ
    comptes[0] = _wallet([{**btc, "qty": 0.011, "value": 880.0}])
    al.check()
    al.check()
    assert sent == [("Cryptos reçues", "Portefeuille : Bitcoin, 80,00 €.")]
    comptes[0] = _wallet([{**btc, "qty": 0.01100001, "value": 880.0}])                     # récompense de quelques centimes
    al.check()
    comptes[0] = _wallet([], error="Réseau injoignable.")                                   # panne : rien n'est sorti
    al.check()
    comptes[0] = _wallet([{**btc, "qty": 0.011, "value": 990.0}])                            # le cours monte, pas la quantité
    al.check()
    assert len(sent) == 1
    comptes[0] = _wallet([{"symbol": "solana", "kind": "crypto", "name": "Solana", "qty": 2.0, "value": 300.0}, {"symbol": "spam", "kind": "crypto", "name": "Spam", "qty": 9e6, "value": 0}])
    al.check()
    assert sent[1:] == [("Cryptos sorties", "Portefeuille : Bitcoin, 990,00 €."), ("Cryptos reçues", "Portefeuille : Solana, 300,00 €.")]


def test_avis_change_sur_un_titre_detenu(tmp_path):
    sent = []
    a = create_app(str(tmp_path / "f.db"), background=False, lock=False)
    al = a.state.alerts
    al.notify = lambda t, b: sent.append((t, b)) or True
    al.acc = type("Comptes", (), {"list": lambda s, archived=False: [{"id": "c", "name": "Titres", "type": "bourse", "linked": True, "age_days": 0, "auto": {
        "lines": [{"kind": "bourse", "symbol": "ACME", "name": "Acme", "value": 100.0}]}}]})()
    st = al._st()
    st["rules"] = [r for r in st["rules"] if r["kind"] == "avis"]
    al._save(st)
    avis = {"decision": "Garder"}
    al.ana.brief = lambda t: {**avis} if t == "ACME" else None
    al.check()
    avis["decision"] = "Alléger"
    al.check()
    assert sent == [("Acme : Alléger", "L'avis passe de « Garder » à « Alléger ».")]
