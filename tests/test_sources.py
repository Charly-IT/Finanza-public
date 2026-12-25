"""Sources de données : installation, suivi, comptes reliés (réseau simulé)."""
from fastapi.testclient import TestClient

from finanza.api import create_app
from finanza.sources import SourceError

CALLS = []


def fake(url, body=None):
    CALLS.append(url)
    if "solana.com" in url:
        return {"result": "ok"} if body["method"] == "getHealth" else {"result": {"value": 2_500_000_000}}
    if "alternative.me" in url:
        return {"data": [{"value": "13", "value_classification": "Extreme Fear", "timestamp": "1797724800"},
                         {"value": "40", "value_classification": "Fear", "timestamp": "1797638400"}]}
    if "query1.finance.yahoo.com/v8" in url:
        sym = url.split("/chart/")[1].split("?")[0]
        if "NOPE" in sym:
            raise SourceError("Le service a répondu 404.")
        cur = "USD" if sym == "AAPL" else "EUR"
        return {"chart": {"result": [{"meta": {"currency": cur, "regularMarketPrice": 100.0, "shortName": sym, "regularMarketTime": 3 * 86400 + 50},
                                      "timestamp": [1 * 86400, 2 * 86400, 3 * 86400],
                                      "indicators": {"quote": [{"close": [80.0, 95.0, None]}]}}]}}
    if "v1/finance/search" in url:
        return {"quotes": [{"symbol": "CW8.PA", "longname": "Amundi MSCI World", "typeDisp": "ETF", "exchDisp": "Paris"}]}
    if "coingecko.com/api/v3/simple/price" in url:
        return {"bitcoin": {"eur": 50000.0, "eur_24h_change": 1.5}, "ethereum": {"eur": 2000.0, "eur_24h_change": -1}, "solana": {"eur": 100.0}}
    if "frankfurter" in url:
        return {"base": "EUR", "date": "2026-12-18", "rates": {"USD": 1.25, "GBP": 0.8}}
    if "mempool.space/api/address" in url:
        return {"chain_stats": {"funded_txo_sum": 150_000_000, "spent_txo_sum": 50_000_000}, "mempool_stats": {}}
    if "mempool.space" in url or "blockscout" in url and "stats" in url:
        return {"ok": 1}
    if "eurostat" in url:
        return {"dimension": {"time": {"category": {"index": {"2026-10": 0, "2026-11": 1}}}}, "value": {"0": 1.1, "1": 0.9}}
    if "ecb.europa.eu" in url:
        return {"dataSets": [{"series": {"0:0": {"observations": {"0": [2.0], "1": [1.75]}}}}],
                "structure": {"dimensions": {"observation": [{"values": [{"id": "2026-11-01"}, {"id": "2099-12-01"}]}]}}}
    raise SourceError("inconnu")


def _c(tmp_path):
    app = create_app(tmp_path / "f.db", lock=False, defaults=False)       # sources à installer une à une
    app.state.sources.get = fake
    return TestClient(app)


def test_rien_sans_installation(tmp_path):
    c = _c(tmp_path)
    CALLS.clear()
    l = c.get("/api/sources").json()
    assert len(l) >= 7 and not any(s["installed"] for s in l)
    assert c.get("/api/data/marches").status_code == 502
    assert CALLS == []                                       # aucune connexion tant que rien n'est installé


def test_installer_suivre_desinstaller(tmp_path):
    c = _c(tmp_path)
    s = c.post("/api/sources/yahoo").json()
    assert s["installed"] and s["calls"] == 1 and s["last_ok"]
    m = c.get("/api/data/marches").json()
    assert m[0]["name"] == "CAC 40" and m[0]["change_pct"] == 5.26
    assert c.get("/api/sources/search?q=world").json()[0]["symbol"] == "CW8.PA"
    assert c.post("/api/sources/inconnue").status_code == 404
    assert not c.delete("/api/sources/yahoo").json()["installed"]


def test_compte_bourse_relie(tmp_path):
    c = _c(tmp_path)
    for s in ("yahoo", "frankfurter"):
        c.post(f"/api/sources/{s}")
    a = c.post("/api/accounts", json={"name": "PEA", "type": "bourse"}).json()
    r = c.put(f"/api/accounts/{a['id']}", json={"positions": [{"kind": "bourse", "symbol": "cw8.pa", "qty": 10},
                                                              {"kind": "bourse", "symbol": "AAPL", "qty": 5}]})
    assert r.status_code == 200 and r.json()["positions"][0]["symbol"] == "CW8.PA"
    r = c.post("/api/accounts/refresh", json={}).json()
    pea = next(x for x in r["accounts"] if x["id"] == a["id"])
    assert r["updated"] == 1 and pea["balance"] == 1000 + 5 * 100 / 1.25 and pea["linked"]
    assert len(pea["auto"]["lines"]) == 2


def test_adresse_bitcoin_et_refus_des_secrets(tmp_path):
    c = _c(tmp_path)
    for s in ("coingecko", "mempool"):
        c.post(f"/api/sources/{s}")
    a = c.post("/api/accounts", json={"name": "Phantom", "type": "crypto"}).json()
    phrase = " ".join(["abandon"] * 11 + ["about"])
    r = c.put(f"/api/accounts/{a['id']}", json={"address": {"addr": phrase}})
    assert r.status_code == 422 and "phrase de récupération" in r.json()["detail"]
    r = c.put(f"/api/accounts/{a['id']}", json={"address": {"addr": "e" * 64}})
    assert r.status_code == 422
    assert c.put(f"/api/accounts/{a['id']}", json={"address": {"addr": "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa"}}).status_code == 200
    r = c.post("/api/accounts/refresh", json={}).json()
    assert next(x for x in r["accounts"] if x["id"] == a["id"])["balance"] == 50000.0


def test_solana_et_sentiment(tmp_path):
    c = _c(tmp_path)
    for s in ("coingecko", "solana", "feargreed"):
        assert c.post(f"/api/sources/{s}").status_code == 200
    a = c.post("/api/accounts", json={"name": "Phantom", "type": "crypto"}).json()
    assert c.put(f"/api/accounts/{a['id']}", json={"address": {"chain": "sol", "addr": "1" * 30}}).status_code == 422
    assert c.put(f"/api/accounts/{a['id']}", json={"address": {"chain": "sol", "addr": "4" * 88}}).status_code == 422     # clé privée
    r = c.put(f"/api/accounts/{a['id']}", json={"address": {"chain": "sol", "addr": "vines1vzrYbzLMRdu58ou5XTby4qAqVRLmqo36NKPTg"}})
    assert r.status_code == 200 and r.json()["address"]["chain"] == "sol"
    r = c.post("/api/accounts/refresh", json={}).json()
    assert r["accounts"][0]["balance"] == 250.0
    f = c.get("/api/data/sentiment").json()
    assert f["value"] == 13 and f["label"] == "Peur extrême" and f["series"][0]["value"] == 40


def test_erreur_notee(tmp_path):
    c = _c(tmp_path)
    c.post("/api/sources/yahoo")
    a = c.post("/api/accounts", json={"name": "CTO", "type": "bourse", "balance": 10}).json()
    c.put(f"/api/accounts/{a['id']}", json={"positions": [{"kind": "bourse", "symbol": "NOPE", "qty": 1}]})
    r = c.post("/api/accounts/refresh", json={}).json()
    cto = next(x for x in r["accounts"] if x["id"] == a["id"])
    assert r["updated"] == 0 and cto["balance"] == 10 and "404" in cto["auto"]["error"]
    assert next(s for s in c.get("/api/sources").json() if s["id"] == "yahoo")["last_error"]


def test_economie(tmp_path):
    c = _c(tmp_path)
    c.post("/api/sources/eurostat"); c.post("/api/sources/bce")
    assert c.get("/api/data/inflation").json()["last"] == {"month": "2026-11", "value": 0.9}
    b = c.get("/api/data/bce").json()
    assert b["rate"] == 2.0 and b["next"] == {"date": "2099-12-01", "value": 1.75}


def test_taux_bce_sans_son_service(tmp_path):
    """Le service de données de la BCE se tait : son site dit la même chose. Les deux en panne : le dernier taux connu, sans alerte."""
    import time

    from finanza.sources import ECB_PAGE, Unreachable
    page = """<table><tr><td>Deposit facility : autre tableau</td></tr></table><table><thead><tr><th>Date</th><th>Deposit facility</th></tr></thead><tbody>
      <tr><td class="number"><strong>2099</strong></td><td class="number">1 Dec.</td><td class="number">1.75</td><td>1.90</td></tr>
      <tr><td class="number"><strong>2026</strong></td><td class="number">18 Sep.<sup>5</sup></td><td class="number">2.00</td><td>2.15</td></tr>
      <tr><td class="number">&nbsp;</td><td class="number">7 May</td><td class="number">\u22120.50</td><td>0.00</td></tr></tbody></table>"""
    down, seen = {"data": True, "page": False}, []

    def get(url, body=None, text=False):
        seen.append(url)
        if down["page" if url == ECB_PAGE else "data"]:
            raise Unreachable("Le service n'a pas répondu à temps. Réessaie plus tard.")
        return page if url == ECB_PAGE else fake(url)
    app = create_app(tmp_path / "f.db", lock=False, defaults=False)
    src = app.state.sources
    src.get, c = get, TestClient(app)
    c.post("/api/sources/bce")
    r = src.ecb_rate()
    assert (r["rate"], r["since"], r["next"]) == (2.0, "2026-09-18", {"date": "2099-12-01", "value": 1.75}) and r["series"][0] == {"date": "2026-05-07", "value": -0.5}
    bce = lambda: next(s for s in c.get("/api/sources").json() if s["id"] == "bce")
    assert len(seen) == 2 and not bce()["last_error"]                    # une seule lecture, puis la mémoire
    with src.db._tx() as t:                                              # huit heures plus tard, les deux sont en panne
        t.execute("UPDATE cache SET stored_at = stored_at - 28800")
    src._down.clear(); seen.clear(); down["page"] = True
    assert src.ecb_rate()["rate"] == 2.0 and seen[0] == ECB_PAGE         # celui qui a répondu la dernière fois est demandé d'abord
    assert bce()["last_error"] and not bce()["late"]                     # la dernière réponse sert encore : pas d'alerte
    st = src._st(); st["bce"]["last_ok"] = int(time.time()) - 40 * 86400; src.db.kv_set("sources", st)
    assert bce()["late"]


def test_plus_values(tmp_path):
    c = _c(tmp_path)
    for s in ("yahoo", "frankfurter", "coingecko", "mempool"):
        c.post(f"/api/sources/{s}")
    pea = c.post("/api/accounts", json={"name": "PEA", "type": "bourse"}).json()
    c.put(f"/api/accounts/{pea['id']}", json={"positions": [{"kind": "bourse", "symbol": "CW8.PA", "qty": 10, "pru": "80"},
                                                            {"kind": "bourse", "symbol": "AAPL", "qty": 2, "pru": 100},
                                                            {"kind": "bourse", "symbol": "AI.PA", "qty": 1}]})
    btc = c.post("/api/accounts", json={"name": "BTC", "type": "crypto"}).json()
    c.put(f"/api/accounts/{btc['id']}", json={"address": {"chain": "btc", "addr": "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa", "pru": 40000}})
    av = c.post("/api/accounts", json={"name": "Assurance vie", "type": "assurance_vie", "balance": 11000}).json()
    c.put(f"/api/accounts/{av['id']}", json={"invested": "10 000"})
    c.post("/api/accounts", json={"name": "Courant", "type": "courant", "balance": 500})
    c.post("/api/accounts/refresh", json={})
    p = c.get("/api/performance").json()
    by = {a["name"]: a for a in p["accounts"]}
    assert set(by) == {"PEA", "BTC", "Assurance vie"}
    assert by["PEA"]["cost"] == 800 + 160 and by["PEA"]["value"] == 1000 + 160 and by["PEA"]["partial"]   # AAPL : 2 × 100 $ / 1,25
    assert by["BTC"]["gain"] == 10000 and by["Assurance vie"]["gain_pct"] == 10.0
    assert p["gain"] == 200 + 10000 + 1000
    assert c.put(f"/api/accounts/{pea['id']}", json={"positions": [{"kind": "bourse", "symbol": "X", "qty": 1, "pru": -2}]}).status_code == 422


def test_serveur_muet_on_passe_au_suivant(monkeypatch):
    """Un serveur qui accepte la connexion puis se tait ne bloque pas le service : l'adresse suivante est essayée, puis retenue."""
    import socket
    import threading
    from finanza import sources as so
    mute, good = socket.create_server(("127.0.0.1", 0)), socket.create_server(("127.0.0.1", 0))
    addr = [s.getsockname() for s in (mute, good)]

    def speak():
        for _ in range(2):
            c, _a = good.accept()
            c.sendall(b"x")
    threading.Thread(target=speak, daemon=True).start()
    monkeypatch.setattr(so.socket, "getaddrinfo", lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", x) for x in addr])
    monkeypatch.setattr(so, "TRY_S", 0.2)
    monkeypatch.setattr(so, "_GOOD", {})
    tried = []

    class Ctx:
        verify_mode, check_hostname, post_handshake_auth = 0, False, None

        def wrap_socket(self, s, server_hostname=None):
            tried.append(s.getpeername())
            assert s.recv(1) == b"x"
            return s
    for _ in range(2):
        c = so._Https("service.test", 443, timeout=3, context=Ctx())
        c.connect()
        c.close()
    assert tried == [addr[0], addr[1], addr[1]] and so._GOOD == {"service.test": addr[1]}
    mute.close()
    good.close()
