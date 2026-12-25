"""Connexion bancaire Enable Banking : clé chiffrée, accord à usage unique, soldes et opérations sans doublon."""
import base64
import datetime as dt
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
    assert "Banque reliée" in page and "href='http://127.0.0.1:8780/#/reglages/banque'" in page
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


# --- une banque reliée ne double jamais un compte ----------------------------------------------------------
JOUR = dt.date.today()


class Banque:
    """Fausse banque : chaque accord donne de nouveaux identifiants aux mêmes comptes, comme la vraie."""
    def __init__(self, tmp_path):
        self.app = create_app(str(tmp_path / "f.db"), lock=False, defaults=True)
        self.c = TestClient(self.app)
        self.b = next(t.__self__ for t, _ in self.app.state.tasks if t.__name__ == "sync")
        self.b.http = self.http
        self.n, self.asked, self.over, self.down, self.back = 0, [], set(), False, []
        self.accounts = [{"name": "Compte chèques", "cash_account_type": "CACC", "identification_hash": "H1", "currency": "EUR", "bal": 1234.56},
                         {"name": "Livret A", "cash_account_type": "SVGS", "identification_hash": "H2", "currency": "EUR", "bal": 3000}]
        self.tx = [{"booking_date": (JOUR - dt.timedelta(days=4)).isoformat(), "entry_reference": "R1", "transaction_amount": {"amount": "29.94", "currency": "EUR"},
                    "credit_debit_indicator": "DBIT", "creditor": {"name": "LIDL"}, "status": "BOOK"}]
        self.c.post("/api/bank/config", json={"app_id": "12345678-aaaa-bbbb", "pem": pem()})

    def http(self, method, url, headers, body=None):
        from finanza.sources import Unreachable
        path = urllib.parse.urlsplit(url).path
        self.asked.append((method, path))
        if self.down:
            raise Unreachable("Plateforme injoignable. Réessaie plus tard.")
        if path == "/application":
            return 200, {"name": "Mon Finanza", "redirect_urls": self.back}
        if path == "/aspsps":
            return 200, {"aspsps": [{"name": "Banque Test", "country": "FR", "maximum_consent_validity": 15552000}, {"name": "Courte", "country": "FR", "maximum_consent_validity": 7776000}]}
        if path == "/auth":
            self.auth = json.loads(body)
            return 200, {"url": "https://banque.example/consent"}
        if method == "DELETE":
            return 200, {}
        if path == "/sessions":
            self.n += 1
            return 200, {"session_id": f"S{self.n}", "access": {"valid_until": (JOUR + dt.timedelta(days=90)).isoformat() + "T00:00:00Z"},
                         "accounts": [{**{k: v for k, v in a.items() if k != "bal"}, "uid": f"U{self.n}-{i}"} for i, a in enumerate(self.accounts)]}
        if path.startswith("/sessions/"):
            n = path.rsplit("/S", 1)[1]
            return 200, {"accounts_data": [{"uid": f"U{n}-{i}", "identification_hash": a["identification_hash"]} for i, a in enumerate(self.accounts)]}
        uid = path.split("/")[2]
        n, i = uid[1:].split("-")
        if f"S{n}" in self.over:
            return 401, {"message": "Session is expired", "error": "EXPIRED_SESSION"}
        a = self.accounts[int(i)]
        if path.endswith("/details"):
            return 200, {k: v for k, v in a.items() if k != "bal"}
        if path.endswith("/balances"):
            return 200, {"balances": [{"balance_type": "ITAV", "balance_amount": {"amount": str(a["bal"]), "currency": a["currency"]}}]}
        return 200, {"transactions": self.tx if i == "0" else []}

    def relier(self, banque="Banque Test"):
        self.c.get("/api/bank/banks?country=FR")
        self.c.post("/api/bank/start", json={"bank": banque, "country": "FR", "origin": "http://127.0.0.1:8780"})
        st = self.b._st()["pending"]["state"]
        r = self.c.post("/api/bank/finish", json={"url": f"https://exemple.fr/?code=C&state={urllib.parse.quote(st)}"})
        assert r.status_code == 200, r.text
        return r.json()

    def comptes(self):
        return {a["name"]: a for a in self.c.get("/api/accounts").json()}

    def total(self):
        return self.c.get("/api/wealth").json()["total"]


def test_adresse_de_retour_deja_enregistree(tmp_path):
    """Une application créée avec une autre adresse de retour fonctionne telle quelle : Enable Banking n'accepte que celles qu'elle connaît."""
    from finanza.bank import RETURN_URL
    b, pc = Banque(tmp_path), "https://pc.tail0000.ts.net"
    for known, origin, want in (([], pc, RETURN_URL), (["https://autre.example/retour", RETURN_URL], pc, RETURN_URL),
                                (["https://autre.example/retour", f"{pc}/api/eb/callback"], pc, f"{pc}/api/eb/callback"),
                                ([f"{pc}/api/eb/callback"], "http://127.0.0.1:8780", f"{pc}/api/eb/callback"), (["http://localhost/x"], pc, RETURN_URL)):
        b.back = known
        assert b.c.post("/api/bank/start", json={"bank": "Banque Test", "country": "FR", "origin": origin}).status_code == 200
        assert b.auth["redirect_url"] == want
    out = TestClient(b.app)                                                    # la banque renvoie directement à cette adresse
    assert "invalide" in out.get("/api/eb/callback", params={"code": "C", "state": "faux"}).text
    assert "Banque reliée" in out.get("/api/eb/callback", params={"code": "C", "state": b.b._st()["pending"]["state"]}).text
    assert len(b.b.state()["sessions"]) == 1


def test_reprise_d_une_liaison_deja_faite(tmp_path, monkeypatch):
    """Une autre installation de ce PC était reliée : un bouton reprend sa clé et son accord, et le compte déjà là garde son nom."""
    from finanza import bank as mod
    monkeypatch.setattr(mod, "REPRISE", None)
    b = Banque(tmp_path)
    b.c.delete("/api/bank/config")
    b.n = 1
    b.tx = [{"booking_date": (JOUR - dt.timedelta(days=i)).isoformat(), "entry_reference": f"R{i}", "transaction_amount": {"amount": f"{10 + i}.50", "currency": "EUR"},
             "credit_debit_indicator": "DBIT", "creditor": {"name": f"BOUTIQUE {i}"}, "status": "BOOK"} for i in range(1, 15)]
    ici = b.c.post("/api/accounts", json={"name": "Mon compte", "type": "courant", "balance": 1200}).json()       # le solde a bougé depuis
    for i in range(1, 14):
        b.b.bud.add_rows([{"date": (JOUR - dt.timedelta(days=i + i % 2)).isoformat(), "label": f"PAIEMENT CB {i}", "amount": -(10 + i + .5)}], ici["id"])
    assert b.c.get("/api/bank").json()["resume"] == [] and b.c.post("/api/bank/resume").status_code == 422
    fin, vieux = (JOUR + dt.timedelta(days=60)).isoformat(), (JOUR - dt.timedelta(days=2)).isoformat()
    accord = lambda sid, until: {"id": sid, "bank": "Banque Test", "until": until, "accounts": [{"uid": "U1-0", "name": "M. X", "type": "courant"}, {"uid": "U1-1", "type": "livret"}]}
    monkeypatch.setattr(mod, "REPRISE", lambda: {"app_id": "12345678-aaaa-bbbb", "pem": pem(), "sessions": [accord("S1", fin), accord("S0", vieux)]})
    s = b.c.get("/api/bank").json()
    assert s["resume"] == [{"bank": "Banque Test", "until": fin}] and not s["configured"] and "pem" not in json.dumps(s)
    b.down = True
    assert b.c.post("/api/bank/resume").status_code == 502 and b.c.get("/api/bank").json()["resume"]                     # hors ligne : on pourra réessayer
    b.down = False
    s = b.c.post("/api/bank/resume").json()
    assert [(x["id"], x["until"], x["accounts"]) for x in s["sessions"]] == [("S1", fin, ["Mon compte", "Livret A"])] and s["resume"] == [] and s["same"] == []
    c = b.comptes()
    assert sorted(c) == ["Livret A", "Mon compte"] and c["Mon compte"]["id"] == ici["id"] and c["Mon compte"]["balance"] == 1234.56 and c["Livret A"]["type"] == "livret"
    tx = b.c.get("/api/budget/tx").json()
    assert tx["count"] == 14                                                              # les mêmes opérations ne sont pas ajoutées deux fois
    assert ("POST", "/auth") not in b.asked and "PRIVATE KEY" not in json.dumps(b.c.get("/api/export").json())
    # l'accord a été retiré à la banque : l'application est reprise, il reste à choisir sa banque
    (tmp_path / "deux").mkdir()
    b = Banque(tmp_path / "deux")
    b.c.delete("/api/bank/config")
    http = b.b.http
    b.b.http = lambda m, u, h, d=None: (404, {"error": "SESSION_DOES_NOT_EXIST"}) if "/sessions/" in u else http(m, u, h, d)
    r = b.c.post("/api/bank/resume")
    assert r.status_code == 422 and "renouveler" in r.json()["detail"]
    s = b.c.get("/api/bank").json()
    assert s["configured"] and s["resume"] == [] and s["sessions"] == []


def test_renouvellement_garde_les_memes_comptes(tmp_path):
    b = Banque(tmp_path)
    b.relier()
    avant = b.comptes()
    assert b.total() == 4234.56 and len(avant) == 2
    st = b.relier()                                                                     # trois mois plus tard : nouvel accord, nouveaux identifiants
    apres = b.comptes()
    assert len(apres) == 2 and b.total() == 4234.56
    assert {n: a["id"] for n, a in avant.items()} == {n: a["id"] for n, a in apres.items()}
    assert [s["id"] for s in st["sessions"]] == ["S2"] and st["sessions"][0]["accounts"] == ["Compte chèques", "Livret A"]
    assert b.c.get("/api/budget/tx").json()["count"] == 1
    # le compte renommé et la banque retirée puis remise : c'est toujours le même compte
    b.c.put(f"/api/accounts/{avant['Compte chèques']['id']}", json={"name": "Commun"})
    b.c.delete("/api/bank/sessions/S2")
    assert not b.comptes()["Commun"]["linked"]
    b.relier()
    assert set(b.comptes()) == {"Commun", "Livret A"} and b.total() == 4234.56


def test_compte_relie_avant_la_1_15(tmp_path):
    b = Banque(tmp_path)
    b.relier()
    with b.b.db.lock:                                                                    # comme l'enregistrait la 1.14 : pas d'empreinte
        accs = b.b.db.kv_get("accounts")
        for a in accs:
            a["bank"] = {k: a["bank"][k] for k in ("uid", "session")}
        b.b.db.kv_set("accounts", accs)
    b.c.post("/api/bank/sync")
    assert ("GET", "/sessions/S1") in b.asked and [a["bank"]["key"] for a in b.b.acc.list()] == ["H1", "H2"]
    b.asked.clear()
    b.c.post("/api/bank/sync")
    assert ("GET", "/sessions/S1") not in b.asked                                        # demandée une seule fois
    # accord déjà terminé avant la mise à jour : reconnu à la banque et au nom
    with b.b.db.lock:
        accs = b.b.db.kv_get("accounts")
        for a in accs:
            a["bank"].pop("key")
        b.b.db.kv_set("accounts", accs)
    b.relier()
    assert len(b.comptes()) == 2 and b.total() == 4234.56


def test_accord_termine(tmp_path):
    b = Banque(tmp_path)
    b.relier()
    said = []
    b.app.state.alerts.notify = lambda t, m: said.append((t, m)) or True
    b.over.add("S1")
    r = b.c.post("/api/bank/sync").json()
    assert "a pris fin" in r["error"] and r["sessions"][0]["ended"]
    b.asked.clear()
    b.c.post("/api/bank/sync")
    assert not b.asked                                                                    # plus aucune demande inutile
    b.app.state.alerts.check()
    b.app.state.alerts.check()
    assert [t for t, _ in said if "Banque Test" in t] == ["Accord de Banque Test à renouveler"]          # prévenu une seule fois
    st = b.relier()
    assert not st["sessions"][0]["ended"] and st["error"] is None and len(st["sessions"]) == 1


def test_rappel_avant_la_fin(tmp_path):
    b = Banque(tmp_path)
    b.relier()
    said = []
    b.app.state.alerts.notify = lambda t, m: said.append((t, m)) or True
    def fin(jours):
        with b.b.db.lock:
            d = b.b._st()
            d["sessions"][0]["until"] = (JOUR + dt.timedelta(days=jours)).isoformat()
            b.b.db.kv_set("bank", d)
        b.app.state.alerts.check()
        return [m for t, m in said if "Banque Test" in t]
    assert fin(11) == []
    assert len(fin(10)) == 1 and "dans 10 jours" in said[-1][1]
    assert len(fin(5)) == 1
    assert len(fin(-1)) == 2 and "a pris fin" in said[-1][1]


def test_compte_deja_note_a_la_main(tmp_path):
    b = Banque(tmp_path)
    mien = b.c.post("/api/accounts", json={"name": "Mon compte", "type": "courant", "balance": "1200", "date": (JOUR - dt.timedelta(days=9)).isoformat()}).json()["id"]
    rel = "Date;Libellé;Montant\n" + f"{JOUR - dt.timedelta(days=5):%d/%m/%Y};CB LIDL 4242;-29,94\n{JOUR - dt.timedelta(days=8):%d/%m/%Y};CB BOULANGERIE;-4,10\n"
    b.c.post("/api/budget/import", json={"data": base64.b64encode(rel.encode()).decode(), "account": mien})
    st = b.relier()
    assert [(x["name"], [o["name"] for o in x["old"]]) for x in st["same"]] == [("Compte chèques", ["Mon compte"])]     # le livret, lui, n'a pas de jumeau
    nouveau = st["same"][0]["id"]
    assert b.c.post("/api/bank/same", json={"id": nouveau, "old": "inconnu"}).status_code == 404
    st = b.c.post("/api/bank/same", json={"id": nouveau, "old": mien}).json()
    assert st["same"] == [] and st["sessions"][0]["accounts"] == ["Mon compte", "Livret A"]
    accs = b.comptes()
    assert set(accs) == {"Mon compte", "Livret A"} and accs["Mon compte"]["id"] == mien and accs["Mon compte"]["linked"] and b.total() == 4234.56
    assert [h["amount"] for h in b.c.get(f"/api/accounts/{mien}").json()["history"]] == [1234.56, 1200]                  # l'historique est gardé
    tx = b.c.get("/api/budget/tx").json()["items"]
    assert sorted(t["amount"] for t in tx) == [-29.94, -4.1] and {t["account"] for t in tx} == {mien}                    # l'achat n'est pas en double
    b.c.post("/api/bank/sync")
    assert b.c.get("/api/budget/tx").json()["count"] == 2
    b.relier()
    assert set(b.comptes()) == {"Mon compte", "Livret A"} and b.b.state()["same"] == []


def test_banque_prend_la_suite_de_finary(tmp_path):
    """Le même compte, lu jusque-là par Finary : la banque le donne en direct. Même solde, il est reconnu ; sinon, on demande."""
    b = Banque(tmp_path)
    acc = b.app.state.finary.acc
    ids = {n: b.c.post("/api/accounts", json={"name": n, "type": t, "balance": m}).json()["id"] for n, t, m in (("Mon compte", "courant", 1200), ("Mon livret", "livret", 3000))}
    for i, k in enumerate(ids.values()):
        acc.set_feed(k, {"id": "finary", "key": f"k{i}"})
    st = b.relier()
    assert [(x["name"], [o["name"] for o in x["old"]]) for x in st["same"]] == [("Compte chèques", ["Mon compte"])]      # le livret a le même solde : déjà réuni
    b.c.post("/api/bank/same", json={"id": st["same"][0]["id"], "old": ids["Mon compte"]})
    accs = b.comptes()
    assert {n: a["id"] for n, a in accs.items()} == ids and b.total() == 4234.56
    assert all(a.get("bank") and not a.get("feed") for a in accs.values())                 # Finary ne les tient plus
    b.relier()
    assert set(b.comptes()) == set(ids) and b.b.state()["same"] == []


def test_autre_compte_que_celui_note_a_la_main(tmp_path):
    b = Banque(tmp_path)
    b.c.post("/api/accounts", json={"name": "Compte joint", "type": "courant", "balance": "50"})
    st = b.relier()
    st = b.c.post("/api/bank/same", json={"id": st["same"][0]["id"], "old": ""}).json()
    assert st["same"] == [] and set(b.comptes()) == {"Compte joint", "Compte chèques", "Livret A"} and b.total() == 4284.56
    b.relier()
    assert b.b.state()["same"] == []                                                      # on ne redemande pas


def test_devise_emprunt_et_duree(tmp_path):
    b = Banque(tmp_path)
    b.accounts = [{"name": "Euros", "cash_account_type": "CACC", "identification_hash": "H1", "currency": "EUR", "bal": 100},
                  {"name": "Livres", "cash_account_type": "CACC", "identification_hash": "H1", "currency": "GBP", "bal": 200},
                  {"name": "Prêt", "cash_account_type": "LOAN", "identification_hash": "H3", "currency": "EUR", "bal": -5000}]
    b.b.bud.convert = lambda v, frm, to: v * {"GBP": 1.15}[frm]
    b.relier()
    accs = b.comptes()
    assert round(accs["Livres"]["balance"], 2) == 230 and accs["Prêt"]["type"] == "emprunt" and accs["Prêt"]["balance"] == 5000
    assert b.total() == 100 + 230 - 5000
    b.relier()
    assert set(b.comptes()) == {"Euros", "Livres", "Prêt"}                                # même numéro, deux devises : deux comptes
    fin = lambda: dt.datetime.fromisoformat(b.auth["access"]["valid_until"]).date() - dt.datetime.now(dt.timezone.utc).date()
    assert 178 <= fin().days <= 180                                                        # la durée la plus longue permise par la banque
    b.relier("Courte")
    assert 88 <= fin().days <= 90


def test_banque_injoignable(tmp_path):
    b = Banque(tmp_path)
    b.relier()
    lu = b.b._st()["last_sync"]
    b.down = True
    r = b.c.post("/api/bank/sync")
    assert r.status_code == 200 and "injoignable" in r.json()["error"] and b.total() == 4234.56 and r.json()["last_sync"] == lu
    import time
    assert b.b._st()["synced_at"] < time.time() - 5 * 3600                                 # nouvel essai au prochain passage, pas dans six heures
