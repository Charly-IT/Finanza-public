"""Portefeuille crypto : prix moyen tenu tout seul, entrées à confirmer, achat envisagé, fiche d'une crypto (données inventées)."""
import pytest
from fastapi.testclient import TestClient

from finanza import crypto as cr
from finanza.accounts import Accounts
from finanza.api import create_app

ADDR = "12c6DSiU4Rq3P4ZxziKxzrL5LmMBrzjrJX"                  # bloc 1 de Bitcoin, public
ETAT = {"sats": 100_000_000, "eur": 50_000.0}


def fake(url, body=None):
    if "simple/price" in url:
        return {"bitcoin": {"eur": ETAT["eur"], "eur_24h_change": 1.5}}
    if "mempool.space/api/address" in url:
        return {"chain_stats": {"funded_txo_sum": ETAT["sats"], "spent_txo_sum": 0}, "mempool_stats": {}}
    if "/coins/bitcoin/market_chart" in url:
        return {"prices": [[1_700_000_000_000 + i * 86_400_000, 40_000 + i * 30] for i in range(365)]}
    if "/coins/bitcoin?" in url:
        return {"symbol": "btc", "name": "Bitcoin", "market_cap_rank": 1, "market_data": {
            "current_price": {"eur": 50_000}, "market_cap": {"eur": 1e12}, "ath": {"eur": 60_000}, "ath_change_percentage": {"eur": -16.7},
            "ath_date": {"eur": "2026-01-02T00:00:00Z"}, "price_change_percentage_24h_in_currency": {"eur": 1.5}, "circulating_supply": 2e7}}
    if "coins/markets" in url:
        return [{"id": "bitcoin", "symbol": "btc", "name": "Bitcoin", "current_price": 50_000, "market_cap_rank": 1},
                {"id": "ethereum", "symbol": "eth", "name": "Ethereum", "current_price": 2_000, "market_cap_rank": 2}]
    if "/global" in url:
        return {"data": {"total_market_cap": {"eur": 2e12}, "market_cap_percentage": {"btc": 50}}}
    return {}


@pytest.fixture
def app(tmp_path):
    ETAT.update(sats=100_000_000, eur=50_000.0)
    a = create_app(tmp_path / "c.db", lock=False, defaults=False)
    a.state.sources.get = fake
    c = TestClient(a)
    for s in ("coingecko", "mempool"):
        c.post(f"/api/sources/{s}")
    return a, c


def _compte(c, pru=""):
    aid = c.post("/api/accounts", json={"name": "Portefeuille", "type": "crypto"}).json()["id"]
    assert c.put(f"/api/accounts/{aid}", json={"address": {"chain": "btc", "addr": ADDR, "pru": pru}}).status_code == 200
    c.post("/api/accounts/refresh", json={"id": aid})
    return aid


def test_prix_moyen_pondere():
    ls = [{"n": 1, "d": "2026-01-01", "q": 1.0, "cost": 100.0}, {"n": 2, "d": "2026-02-01", "q": 1.0, "cost": 300.0}, {"n": 3, "d": "2026-03-01", "q": -1.0}]
    assert cr.summary(ls) == {"qty": 1.0, "cost": 200.0, "pru": 200.0, "confirm": 0}            # une vente ne change pas le prix moyen
    assert cr.summary([{"q": 1.0, "cost": None}])["pru"] is None
    assert cr.reconcile(ls, 1.0, 500, "2026-04-01") == (ls, None)
    out, ev = cr.reconcile(ls, 1.0005, 500, "2026-04-01")
    assert ev is None                                                                          # 25 centimes : un arrondi, pas une entrée
    out, ev = cr.reconcile(ls, 1.5, 500, "2026-04-01")
    assert ev["kind"] == "entree" and ev["cost"] == 250 and not ev["ok"] and cr.summary(out)["confirm"] == 1
    out, ev = cr.reconcile(ls, 0.5, 500, "2026-04-01")
    assert ev["kind"] == "sortie" and cr.summary(out)["pru"] == 200


def test_achat_envisage():
    ls = [{"q": 1.0, "cost": 200.0}]
    s = cr.simulate(ls, 100, 100)
    assert s["qty"] == 1 and s["pru_after"] == 150 and s["need"] is None
    s = cr.simulate(ls, 100, 100, 1, 150)
    assert s["fee"] == 1 and round(s["qty"], 4) == 0.99
    n = cr.simulate(ls, s["need"], 100, 1, 150)
    assert n["pru_after"] == pytest.approx(150, abs=0.01)                                       # le montant annoncé mène bien au prix visé
    assert cr.simulate(ls, 1, 100, 0, 90)["need"] is None and cr.simulate(ls, 1, 100, 0, 250)["need"] == 0


def test_entrees_reperees_puis_confirmees(app):
    a, c = app
    aid = _compte(c, "30000")
    w = c.get("/api/crypto").json()
    key = f"{aid}:bitcoin"
    assert w["total"] == 50_000 and w["rows"][0]["key"] == key and w["rows"][0]["pru"] == 30_000 and w["gain"] == 20_000
    assert c.get(f"/api/crypto/entrees/{key}").json()["lots"][0]["kind"] == "depart"
    assert c.get("/api/outils").json() == {"crypto": True}                                      # un compte crypto : l'outil se montre
    ETAT.update(sats=150_000_000, eur=60_000.0)
    a.state.sources.db.cache_clear("src:")
    c.post("/api/accounts/refresh", json={"id": aid})
    l = c.get(f"/api/crypto/entrees/{key}").json()
    e = next(x for x in l["lots"] if x["kind"] == "entree")
    assert e["q"] == 0.5 and e["cost"] == 30_000 and l["confirm"] == 1 and l["pru"] == 40_000
    assert c.get("/api/crypto").json()["rows"][0]["confirm"] == 1
    l = c.put(f"/api/crypto/entrees/{key}", json={"n": e["n"], "cost": "24 000", "note": "Achat"}).json()
    assert l["confirm"] == 0 and l["pru"] == 36_000
    r = c.get("/api/crypto").json()["rows"][0]
    assert r["pru"] == 36_000 and r["gain"] == 36_000 and r["gain_pct"] == pytest.approx(66.67, abs=0.01)
    c.post("/api/accounts/refresh", json={"id": aid})                                          # une nouvelle lecture ne défait rien
    assert c.get("/api/crypto").json()["rows"][0]["pru"] == 36_000


def test_mouvements_a_la_main(app):
    _, c = app
    aid = _compte(c)
    key = f"{aid}:bitcoin"
    u = f"/api/crypto/entrees/{key}"
    l = c.get(u).json()
    assert l["pru"] is None and c.get("/api/crypto").json()["gain"] is None                      # prix payé inconnu : pas de plus-value inventée
    assert c.put(u, json={"n": 1, "delete": True}).status_code == 422                            # lu tout seul : se corrige, ne se supprime pas
    assert c.put(u, json={"n": 9, "cost": 1}).status_code == 404 and c.put(u, json={"n": 1, "cost": -5}).status_code == 422
    assert c.put(u, json={"n": 1, "cost": 20_000}).json()["pru"] == 20_000
    for bad in ({}, {"q": -1, "cost": 5}, {"q": 0.5}, {"q": 3, "cost": 5}, {"q": 0.5, "cost": 5, "d": "2099-01-01"}):
        assert c.put(u, json=bad).status_code == 422, bad                                       # le total reste celui de l'adresse
    l = c.put(u, json={"q": "0,25", "cost": "10 000", "d": "2026-03-01"}).json()                 # détaille un achat de l'arrivée
    assert l["qty"] == 1 and l["cost"] == 25_000 and [x["q"] for x in l["lots"]] == [0.75, 0.25]
    l = c.put(u, json={"q": 0.75, "cost": 30_000, "d": "2026-04-01"}).json()
    assert l["qty"] == 1 and l["pru"] == 40_000 and len(l["lots"]) == 2                          # arrivée entièrement détaillée
    for n in [x["n"] for x in l["lots"]]:
        l = c.put(u, json={"n": n, "delete": True}).json()
    assert l["qty"] == 1 and l["pru"] == 20_000 and len(l["lots"]) == 1                          # tout revient comme avant
    s = c.post(f"{u}/simuler", json={"amount": "50000", "fee": 0, "target": 30_000}).json()
    assert s["qty"] == 1 and s["pru_after"] == 35_000 and s["need"] == 0
    assert c.post(f"{u}/simuler", json={"amount": 0}).status_code == 422
    assert c.get("/api/crypto/entrees/rien:bitcoin").status_code == 404


def test_changer_d_adresse_repart_de_zero(app):
    a, c = app
    aid = _compte(c, "30000")
    ETAT["sats"] = 10_000_000
    a.state.sources.db.cache_clear("src:")
    c.put(f"/api/accounts/{aid}", json={"address": {"chain": "btc", "addr": "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa", "pru": "45000"}})
    c.post("/api/accounts/refresh", json={"id": aid})
    l = c.get(f"/api/crypto/entrees/{aid}:bitcoin").json()
    assert [x["kind"] for x in l["lots"]] == ["depart"] and l["qty"] == 0.1 and l["pru"] == 45_000
    c.delete(f"/api/accounts/{aid}")
    autre = _compte(c)
    assert list(a.state.sources.db.kv_get("lots", None)) == [f"{autre}:bitcoin"]                # compte supprimé : ses mouvements aussi


def test_marche_fiche_et_suivi(app):
    _, c = app
    aid = _compte(c, "30000")
    m = c.get("/api/crypto/marche").json()
    assert [x["on"] for x in m["coins"]] == [True, False] and m["btc_share"] == 50                # détenue : suivie d'office
    assert c.put("/api/crypto/suivi/ethereum", json={"on": True}).json() == ["ethereum"]
    assert c.put("/api/crypto/suivi/a%20b", json={"on": True}).status_code == 422
    f = c.get("/api/crypto/fiche/bitcoin").json()
    assert f["price"] == 50_000 and f["from_ath"] == -16.7 and f["mine"][0]["account"] == aid and f["trend"]["state"] == "hausse"
    g = c.get("/api/crypto/cours/bitcoin?range=1a").json()
    assert g["source"] == "CoinGecko" and len(g["points"]) == 365 and not g["long"]
    assert c.get("/api/crypto/cours/bitcoin?range=9a").status_code == 422


def test_lecture_en_cours_puis_affichee(app):
    a, c = app
    aid = c.post("/api/accounts", json={"name": "Portefeuille", "type": "crypto"}).json()["id"]
    db = a.state.workspace.db
    lu = lambda: cr.Crypto(db, Accounts(db), a.state.sources).wallet()  # noqa: E731
    assert not lu()["reading"]                                                                 # rien de relié : rien à attendre
    c.put(f"/api/accounts/{aid}", json={"address": {"chain": "btc", "addr": ADDR}})
    assert lu()["reading"]
    c.post("/api/accounts/refresh", json={"id": aid})
    w = c.get("/api/crypto").json()
    assert w["rows"] and not w["reading"]
