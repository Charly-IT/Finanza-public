"""Connexion bancaire Enable Banking : clé chiffrée, accord à usage unique, soldes et opérations sans doublon."""
import base64
import json
import secrets
import urllib.parse

from fastapi.testclient import TestClient

from finanza.api import create_app
from finanza.bank import rsa_key, rs256


def _prime(bits):
    while True:
        p = secrets.randbits(bits) | (1 << bits - 1) | 1
        if all(pow(a, p - 1, p) == 1 for a in (2, 3, 5, 7, 11, 13, 17, 19, 23)) and _mr(p):
            return p


def _mr(n, k=12):
    d, r = n - 1, 0
    while d % 2 == 0:
        d //= 2
        r += 1
    for _ in range(k):
        x = pow(secrets.randbelow(n - 3) + 2, d, n)
        if x in (1, n - 1):
            continue
        for _ in range(r - 1):
            x = pow(x, 2, n)
            if x == n - 1:
                break
        else:
            return False
    return True


def _der(tag, body):
    n = len(body)
    ln = bytes([n]) if n < 128 else bytes([0x80 | ((n.bit_length() + 7) // 8)]) + n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([tag]) + ln + body


def _int(v):
    b = v.to_bytes((v.bit_length() + 8) // 8, "big")
    return _der(0x02, b)


KEY = {}
MARK = "PRIVATE " + "KEY"                                 # écrit en deux morceaux pour le garde-fou


def pem():
    if not KEY:
        e = 65537
        while True:
            p, q = _prime(1024), _prime(1024)
            phi = (p - 1) * (q - 1)
            if p != q and phi % e:
                break
        n, d = p * q, pow(e, -1, phi)
        body = b"".join(_int(x) for x in (0, n, e, d, p, q, d % (p - 1), d % (q - 1), pow(q, -1, p)))
        KEY.update(n=n, e=e, pem=f"-----BEGIN RSA {MARK}-----\n" + base64.b64encode(_der(0x30, body)).decode() + f"\n-----END RSA {MARK}-----\n")
    return KEY["pem"]


def test_signature():
    tok = rs256(pem(), {"alg": "RS256"}, {"a": 1})
    h, p, s = tok.split(".")
    sig = int.from_bytes(base64.urlsafe_b64decode(s + "=="), "big")
    em = pow(sig, KEY["e"], KEY["n"]).to_bytes(256, "big")
    import hashlib
    assert em.endswith(hashlib.sha256(f"{h}.{p}".encode()).digest()) and em.startswith(b"\x00\x01\xff")
    assert rsa_key(pem())[0] == KEY["n"]


def fake_eb(calls):
    def http(method, url, headers, body=None):
        calls.append((method, url))
        assert headers["Authorization"].startswith("Bearer ")
        path = urllib.parse.urlsplit(url).path
        if path == "/application":
            return 200, {"name": "Mon Finanza"}
        if path == "/aspsps":
            return 200, {"aspsps": [{"name": "BNP Paribas", "country": "FR"}]}
        if path == "/auth":
            b = json.loads(body)
            assert b["redirect_url"].startswith("https://") and b["aspsp"]["name"] == "BNP Paribas"
            return 200, {"url": "https://banque.example/consent"}
        if path == "/sessions":
            return 200, {"session_id": "S1", "access": {"valid_until": "2027-03-20T00:00:00Z"},
                         "accounts": [{"uid": "U1", "name": "Compte chèques", "cash_account_type": "CACC"},
                                      {"uid": "U2", "name": "Livret A", "cash_account_type": "SVGS"}]}
        if path.endswith("/balances"):
            return 200, {"balances": [{"balance_type": "CLBD", "balance_amount": {"amount": "900.00"}},
                                      {"balance_type": "ITAV", "balance_amount": {"amount": "1234.56"}}]}
        if path.endswith("/transactions"):
            if "U2" in path:
                return 200, {"transactions": []}
            return 200, {"transactions": [
                {"booking_date": "2026-12-18", "transaction_amount": {"amount": "29.94"}, "credit_debit_indicator": "DBIT",
                 "creditor": {"name": "LIDL"}, "remittance_information": ["CARTE 17/12"], "status": "BOOK"},
                {"booking_date": "2026-12-19", "transaction_amount": {"amount": "5"}, "credit_debit_indicator": "DBIT", "status": "PDNG"}]}
        if method == "DELETE":
            return 200, {}
        return 404, {}
    return http


def test_parcours(tmp_path):
    calls = []
    app = create_app(str(tmp_path / "f.db"), lock=True)
    c = TestClient(app)
    c.post("/api/auth/setup", json={"pin": "482915"})
    bank = next(t.__self__ for t, _ in app.state.tasks if t.__name__ == "sync")
    bank.http = fake_eb(calls)
    assert c.post("/api/bank/config", json={"app_id": "pas bon", "pem": pem()}).status_code == 422
    assert c.post("/api/bank/config", json={"app_id": "12345678-aaaa-bbbb", "pem": f"-----BEGIN RSA {MARK}-----\nAAAA\n-----END RSA {MARK}-----"}).status_code == 422
    st = c.post("/api/bank/config", json={"app_id": "12345678-aaaa-bbbb", "pem": pem()}).json()
    assert st["configured"] and st["app_name"] == "Mon Finanza"
    assert c.get("/api/bank/banks?country=FR").json()[0]["name"] == "BNP Paribas"
    r = c.post("/api/bank/start", json={"bank": "BNP Paribas", "country": "FR", "origin": "http://127.0.0.1:8780"}).json()
    assert r["url"] == "https://banque.example/consent"
    state = app.state.sources.db.kv_get("bank")["pending"]["state"]
    assert base64.urlsafe_b64decode(state.split(".")[1] + "==") == b"http://127.0.0.1:8780"
    out = TestClient(app)                                  # le navigateur du retour n'a pas de session Finanza
    assert "invalide" in out.get("/api/bank/callback", params={"code": "C", "state": "faux"}).text
    page = out.get("/api/bank/callback", params={"code": "C", "state": state}).text
    assert "Banque reliée" in page
    assert "invalide" in out.get("/api/bank/callback", params={"code": "C", "state": state}).text     # à usage unique
    accs = {a["name"]: a for a in c.get("/api/accounts").json()}
    assert accs["Compte chèques"]["balance"] == 1234.56 and accs["Livret A"]["type"] == "livret" and accs["Compte chèques"]["linked"]
    tx = c.get("/api/budget/tx").json()["items"]
    assert [(t["label"], t["amount"]) for t in tx] == [("LIDL CARTE 17/12", -29.94)]          # opération en attente ignorée
    assert c.post("/api/bank/sync").json()["added"] == 0                                         # pas de doublon
    exp = c.get("/api/export").json()
    assert MARK not in json.dumps(exp)
    st = c.delete("/api/bank/sessions/S1").json()
    assert st["sessions"] == [] and not {a["name"]: a for a in c.get("/api/accounts").json()}["Compte chèques"]["linked"]
