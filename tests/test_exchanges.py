"""Plateformes crypto en lecture seule : droits vérifiés, soldes lus, clés chiffrées et jamais exportées."""
import base64
import json
import secrets
import sys

import pytest

from finanza import security as sec
from finanza import vault
from finanza.exchanges import Exchanges, coinbase_jwt, normalize
from tests.test_sources import _c

BEGIN, END = "-----BEGIN EC " + "PRIVATE KEY-----", "-----END EC " + "PRIVATE KEY-----"    # écrit en deux morceaux pour le garde-fou
SAFE = {"enableReading": True, "enableWithdrawals": False, "enableSpotAndMarginTrading": False}


def binance(risky=False):
    def http(method, url, headers, body=None):
        assert headers["X-MBX-APIKEY"] == "k" and "signature=" in url
        if "apiRestrictions" in url:
            return 200, {**SAFE, "enableWithdrawals": risky}
        if "/api/v3/account" in url:
            return 200, {"balances": [{"asset": "BTC", "free": "0.1", "locked": "0"}, {"asset": "EUR", "free": "50", "locked": "0"},
                                      {"asset": "ZZZQ", "free": "3", "locked": "0"}]}
        if "get-funding-asset" in url:
            return 200, [{"asset": "ETH", "free": "1", "locked": "0", "freeze": "0"}]
        if "simple-earn" in url:
            return 200, {"rows": [{"asset": "BTC", "totalAmount": "0.05"}]}
        return 404, {}
    return http


def test_binance(tmp_path):
    c = _c(tmp_path)
    c.post("/api/sources/coingecko")
    app = c.app
    app.state.sources.exchanges.http = binance()
    a = c.post("/api/accounts", json={"name": "Binance", "type": "crypto"}).json()
    assert c.post(f"/api/accounts/{a['id']}/exchange", json={"exchange": "binance", "key": "k"}).status_code == 422
    r = c.post(f"/api/accounts/{a['id']}/exchange", json={"exchange": "binance", "key": "k", "secret": "s"})
    assert r.status_code == 200
    acc = c.get(f"/api/accounts/{a['id']}").json()
    assert acc["linked"] and acc["balance"] == round(0.15 * 50000 + 2000 + 50, 2)            # ZZZQ : cours inconnu, pas compté
    assert any(l["kind"] == "inconnu" for l in acc["auto"]["lines"])
    kept = app.state.sources.db.kv_get("sec_vault")
    assert list(kept.values())[0].startswith("dpapi:" if sys.platform == "win32" else "plain:")   # chiffré sous Windows
    exp = c.get("/api/export").json()
    assert "sec_vault" not in exp["data"] and "\"secret\"" not in json.dumps(exp)
    b = c.post("/api/accounts", json={"name": "Risque", "type": "crypto"}).json()
    app.state.sources.exchanges.http = binance(risky=True)
    r = c.post(f"/api/accounts/{b['id']}/exchange", json={"exchange": "binance", "key": "k", "secret": "s"})
    assert r.status_code == 422 and "retirer" in r.json()["detail"]
    assert c.delete(f"/api/accounts/{a['id']}/exchange").json()["linked"] is False
    assert "ex_" + a["id"] not in (app.state.sources.db.kv_get("sec_vault") or {})


@pytest.mark.skipif(sys.platform != "win32", reason="protection de données de Windows")
def test_coffre_sans_session_ouverte(monkeypatch):
    """Un serveur lancé au démarrage du PC ne lit pas ce qui est lié à la session : ses clés sont liées au PC."""
    monkeypatch.delenv("FINANZA_COFFRE", raising=False)
    monkeypatch.setattr(vault, "session", lambda: True)
    assert (vault._flags(True), vault._flags(False)) == (0x1, 0x1)
    mine = vault.seal({"token": "abc"})
    monkeypatch.setattr(vault, "session", lambda: False)
    assert vault._flags(True) == 0x5
    pc = vault.seal({"token": "abc"})
    monkeypatch.setattr(vault, "session", lambda: True)
    monkeypatch.setenv("FINANZA_COFFRE", "pc")                         # relancé à la main, le même serveur garde des clés lisibles au prochain démarrage
    assert vault._flags(True) == 0x5
    assert [vault.unseal(x) for x in (mine, pc)] == [{"token": "abc"}] * 2 and "abc" not in pc


def test_kraken_confirmation(tmp_path):
    c = _c(tmp_path)
    c.post("/api/sources/coingecko")
    a = c.post("/api/accounts", json={"name": "Kraken", "type": "crypto"}).json()
    r = c.post(f"/api/accounts/{a['id']}/exchange", json={"exchange": "kraken", "key": "k", "secret": base64.b64encode(b"x").decode()})
    assert r.status_code == 422 and "consulter" in r.json()["detail"]


def test_noms_kraken():
    assert [normalize("kraken", x) for x in ("XXBT", "ZEUR", "XBT.F", "ETH2.S", "DOT.S", "USDC")] == ["BTC", "EUR", "BTC", "ETH", "DOT", "USDC"]
    assert normalize("binance", "LDBTC") == "BTC" and normalize("binance", "LDO") == "LDO"


def _der_int(n):
    b = n.to_bytes(32, "big").lstrip(b"\0")
    if b[0] & 0x80:
        b = b"\0" + b
    return b"\x02" + bytes([len(b)]) + b


def test_signature_coinbase():
    d = secrets.randbelow(sec._N - 1) + 1
    x, y = sec._affine(sec._jmul(sec._G, d))
    der = (b"\x30\x77\x02\x01\x01\x04\x20" + d.to_bytes(32, "big") + b"\xa0\x0a\x06\x08\x2a\x86\x48\xce\x3d\x03\x01\x07"
           + b"\xa1\x44\x03\x42\x00\x04" + x.to_bytes(32, "big") + y.to_bytes(32, "big"))
    pem = BEGIN + "\\n" + base64.b64encode(der).decode() + "\\n" + END + "\\n"
    tok = coinbase_jwt("organizations/o/apiKeys/k", pem, "GET", "api.coinbase.com", "/api/v3/brokerage/accounts")
    h, p, s = tok.split(".")
    raw = base64.urlsafe_b64decode(s + "==")
    sig = _der_int(int.from_bytes(raw[:32], "big")) + _der_int(int.from_bytes(raw[32:], "big"))
    sig = b"\x30" + bytes([len(sig)]) + sig
    assert sec.es256_verify(x, y, f"{h}.{p}".encode(), sig)
    assert json.loads(base64.urlsafe_b64decode(p + "=="))["uri"] == "GET api.coinbase.com/api/v3/brokerage/accounts"


def test_coinbase_droits():
    calls = []

    def http(method, url, headers, body=None):
        calls.append(url)
        return 200, {"can_view": True, "can_trade": True, "can_transfer": False}
    ex = Exchanges(http)
    d = secrets.randbelow(sec._N - 1) + 1
    der = b"\x30\x31\x02\x01\x01\x04\x20" + d.to_bytes(32, "big")
    pem = BEGIN + "\n" + base64.b64encode(der).decode() + "\n" + END
    try:
        ex.balances("coinbase", {"key": "k", "secret": pem})
        assert False
    except Exception as e:                       # noqa: BLE001
        assert "View" in str(e) and len(calls) == 1
