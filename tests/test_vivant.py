"""La page ouverte suit les données, et n'attend jamais un service qui ne répond plus."""
import threading
import time

import pytest
from fastapi.testclient import TestClient

from finanza import accounts, sources
from finanza.accounts import AUTO_EVERY_S, RETRY_S, Accounts
from finanza.api import create_app
from finanza.db import Database
from finanza.sources import SourceError, Sources, Unreachable


def chart(price):
    return {"chart": {"result": [{"meta": {"regularMarketPrice": price, "currency": "EUR", "shortName": "Titre", "chartPreviousClose": price},
                                  "timestamp": [], "indicators": {"quote": [{"close": []}]}}]}}


def rev(r) -> int:
    return int(r.headers["X-Fz-Rev"])


def test_numero_des_donnees(tmp_path):
    db = Database(tmp_path / "f.db")
    n = db.rev
    db.kv_set("goals", [{"id": "a"}])
    assert db.rev == n + 1
    db.kv_set("goals", [{"id": "a"}])                     # même contenu : la page n'a rien à relire
    for k in ("sources", "alerts", "sec_log", "auto_refresh_at", "bank", "onboarding"):
        db.kv_set(k, {"x": 1})                            # suivi interne
    assert db.rev == n + 1


def test_lire_ne_change_rien(tmp_path, monkeypatch):
    """Une page qui se redessine relit tout : si une lecture modifiait les données, elle se redessinerait sans fin."""
    def coupe(*a, **k):
        raise OSError("pas de réseau dans les tests")
    monkeypatch.setattr("urllib.request.urlopen", coupe)
    monkeypatch.setattr("finanza.analyse.yahoo.Yahoo._open", lambda s, u: (_ for _ in ()).throw(Unreachable("coupé")))
    app = create_app(str(tmp_path / "f.db"), lock=False)
    c = TestClient(app)
    a = c.post("/api/accounts", json={"name": "PEA", "type": "bourse", "balance": 100, "date": "2026-11-01"}).json()["id"]
    c.put(f"/api/accounts/{a}", json={"positions": [{"kind": "bourse", "symbol": "AAA.PA", "qty": 1}]})
    c.post("/api/budget/tx", json={"date": "2026-11-02", "label": "Courses", "amount": -20})
    c.post("/api/goals", json={"name": "Voyage", "target": 500, "date": "2027-06-01"})
    paths = sorted({r.path for r in app.routes if "GET" in (getattr(r, "methods", None) or ()) and r.path.startswith("/api/") and "{" not in r.path})
    assert len(paths) > 30
    for p in paths:
        c.get(p)
    n = rev(c.get("/api/rev"))
    changed = []
    for p in paths:
        m = rev(c.get(p)) if p != "/api/health" else n
        if m != n:
            changed.append(p)
            n = m
    assert not changed


def test_service_muet_laisse_tranquille(tmp_path, monkeypatch):
    calls, now = [], [1000.0]
    monkeypatch.setattr(sources.time, "monotonic", lambda: now[0])

    def get(url, *a):
        calls.append(url)
        if "yahoo" in url:
            raise Unreachable("Le service n'a pas répondu à temps. Réessaie plus tard.")
        raise SourceError("Le service a répondu 404.")
    src = Sources(Database(tmp_path / "f.db"), get)
    src.db.kv_set("sources", {"yahoo": {"installed": 1}, "coingecko": {"installed": 1}})
    for s in ("AAA", "BBB", "CCC"):
        with pytest.raises(SourceError, match="à temps"):
            src.quote(s)
    assert len(calls) == 1                                # un seul titre a attendu
    for _ in range(2):
        with pytest.raises(SourceError, match="404"):     # un service qui répond « introuvable » n'est pas en panne
            src._call("coingecko", "https://api.coingecko.com/x", 0)
    assert len(calls) == 3
    now[0] += sources.REST_S + 1
    with pytest.raises(SourceError):
        src.quote("AAA")
    assert len(calls) == 4                                # une minute plus tard, nouvel essai


def test_accueil_sans_attendre_les_cours(tmp_path, monkeypatch):
    app = create_app(str(tmp_path / "f.db"), lock=False)
    c, src, db = TestClient(app), app.state.sources, app.state.sources.db
    src.get = lambda url, *a: chart(10)
    a = c.post("/api/accounts", json={"name": "PEA", "type": "bourse"}).json()["id"]
    c.put(f"/api/accounts/{a}", json={"positions": [{"kind": "bourse", "symbol": "AAA.PA", "qty": 3}]})
    c.post("/api/accounts/refresh", json={})
    assert c.get("/api/wealth").json()["total"] == 30

    gate = threading.Event()

    def slow(url, *a):
        gate.wait(20)
        return chart(20)
    src.get = slow
    db.cache_clear()
    db.kv_set("auto_refresh_at", 0)
    t = time.time()
    first = c.get("/api/accounts")
    assert time.time() - t < 4 and first.json()[0]["balance"] == 30          # le dernier solde connu, tout de suite
    n = rev(first)
    gate.set()
    for _ in range(100):
        if c.get("/api/wealth").json()["total"] == 60:
            break
        time.sleep(.05)
    r = c.get("/api/rev")
    assert c.get("/api/wealth").json()["total"] == 60 and rev(r) > n and r.json()["rev"] == rev(r)       # la page ouverte sait qu'elle doit relire


def test_nouvel_essai_apres_une_coupure(tmp_path):
    db = Database(tmp_path / "f.db")
    acc = Accounts(db)
    a = acc.add({"name": "PEA", "type": "bourse", "balance": 50})["id"]
    acc.update(a, {"positions": [{"kind": "bourse", "symbol": "AAA.PA", "qty": 1}]})

    class Src:
        def __init__(self, e):
            self.e = e

        def value_account(self, a, cur):
            raise self.e
    assert acc.due()
    acc.refresh(Src(Unreachable("Pas de connexion internet")), "EUR")
    left = db.kv_get("auto_refresh_at") + AUTO_EVERY_S - time.time()
    assert RETRY_S - 5 < left <= RETRY_S                  # PC sorti de veille : dans cinq minutes, pas dans une demi-heure
    acc.refresh(Src(SourceError("Titre introuvable")), "EUR", force=True)
    assert db.kv_get("auto_refresh_at") + AUTO_EVERY_S - time.time() > AUTO_EVERY_S - 5
    assert acc._list()[0]["auto"]["error"] == "Titre introuvable" and acc.wealth()["total"] == 50 and not acc.due()
    assert accounts.RETRY_S < AUTO_EVERY_S


def test_plateforme_coupee_garde_le_dernier_solde():
    """Une coupure sur la partie « Earn » ne doit pas faire croire à un solde plus petit."""
    from finanza.exchanges import Exchanges
    ex = Exchanges()

    def http(method, url, headers, body=None):
        if "simple-earn" in url:
            raise Unreachable("Plateforme injoignable. Réessaie plus tard.")
        if "apiRestrictions" in url:
            return 200, {"enableReading": True}
        if "/api/v3/account" in url:
            return 200, {"balances": [{"asset": "BTC", "free": "1", "locked": "0"}]}
        return 200, []
    ex.http = http
    with pytest.raises(Unreachable):
        ex.balances("binance", {"key": "k", "secret": "s"})
