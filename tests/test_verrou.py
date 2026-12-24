"""Verrou : code, blocage après des essais ratés, passkeys, et code oublié (Windows Hello confirme l'identité, puis un nouveau
code remplace l'ancien sans rien effacer). L'appareil est simulé : une vraie clé P-256 et un encodage CBOR minimal."""
import hashlib
import json
from itertools import count

import pytest
from fastapi.testclient import TestClient

from finanza import security as sec
from finanza.api import create_app
from finanza.db import Database

CODE, NEUF = "428915", "730264"
PC, TEL = "http://localhost:8780", "https://pc.exemple.ts.net"
D = 0x1F2E3D4C5B6A79881122334455667788                    # clé privée de l'appareil simulé
X, Y = sec._affine(sec._jmul(sec._G, D))
USAGES = count(1)                                         # compteur de l'appareil : il grandit à chaque utilisation


def _cbor(v) -> bytes:
    def head(major, n):
        return bytes([major << 5 | n]) if n < 24 else bytes([major << 5 | 24, n]) if n < 256 else bytes([major << 5 | 25]) + n.to_bytes(2, "big")
    if isinstance(v, int):
        return head(0, v) if v >= 0 else head(1, -1 - v)
    if isinstance(v, bytes):
        return head(2, len(v)) + v
    if isinstance(v, str):
        return head(3, len(v.encode())) + v.encode()
    return head(5, len(v)) + b"".join(_cbor(k) + _cbor(x) for k, x in v.items())


def _auth_data(rp: str, uv=True, cred=b"") -> bytes:
    out = hashlib.sha256(rp.encode()).digest() + bytes([1 | (4 if uv else 0) | (64 if cred else 0)]) + next(USAGES).to_bytes(4, "big")
    if cred:
        out += bytes(16) + len(cred).to_bytes(2, "big") + cred
        out += _cbor({1: 2, 3: -7, -1: 1, -2: X.to_bytes(32, "big"), -3: Y.to_bytes(32, "big")})
    return out


def _client(typ: str, challenge: str, origin: str) -> bytes:
    return json.dumps({"type": typ, "challenge": challenge, "origin": origin}).encode()


def cree(options: dict, origin: str, rp=None, uv=True) -> dict:
    """Ce que renvoie navigator.credentials.create()."""
    att = _cbor({"fmt": "none", "attStmt": {}, "authData": _auth_data(rp or options["rp"]["id"], uv, b"appareil-simule")})
    return {"clientDataJSON": sec.b64u(_client("webauthn.create", options["challenge"], origin)), "attestationObject": sec.b64u(att)}


def signe(options: dict, origin: str) -> dict:
    """Ce que renvoie navigator.credentials.get()."""
    cdj, ad = _client("webauthn.get", options["challenge"], origin), _auth_data(options["rpId"])
    e, k = int.from_bytes(hashlib.sha256(ad + hashlib.sha256(cdj).digest()).digest(), "big"), 0x77665544332211
    r = sec._affine(sec._jmul(sec._G, k))[0] % sec._N
    s = pow(k, -1, sec._N) * (e + r * D) % sec._N
    ent = lambda n: b"\x02" + bytes([len(b := n.to_bytes(n.bit_length() // 8 + 1, "big"))]) + b  # noqa: E731
    sig = ent(r) + ent(s)
    return {"id": options["allowCredentials"][0]["id"], "clientDataJSON": sec.b64u(cdj), "authenticatorData": sec.b64u(ad),
            "signature": sec.b64u(b"\x30" + bytes([len(sig)]) + sig)}


@pytest.fixture
def app(tmp_path):
    return create_app(str(tmp_path / "v.db"))


def pc(app):
    return TestClient(app, base_url=PC)


def tel(app):
    return TestClient(app, base_url=TEL, headers={"X-Forwarded-For": "100.64.0.2"})


@pytest.fixture
def ouvert(app):
    c = pc(app)
    assert c.post("/api/auth/setup", json={"pin": CODE}).status_code == 200
    return c


def test_le_premier_code_se_cree_sur_le_pc(app):
    t, c = tel(app), pc(app)
    assert c.get("/api/profile").status_code == 401                        # rien n'est lisible avant la création du code
    assert t.post("/api/auth/setup", json={"pin": CODE}).status_code == 422
    for bad in ("123456", "111111", "12345", "abcdef", ""):
        assert c.post("/api/auth/setup", json={"pin": bad}).status_code == 422, bad
    assert c.post("/api/auth/setup", json={"pin": CODE}).status_code == 200
    assert c.get("/api/profile").status_code == 200
    assert pc(app).post("/api/auth/setup", json={"pin": NEUF}).status_code == 409      # un autre navigateur ne peut pas le remplacer
    assert t.get("/api/profile").status_code == 401


def test_cinq_essais_rates_bloquent(app, ouvert):
    c, g = pc(app), app.state.guard
    for _ in range(5):
        assert c.post("/api/auth/pin", json={"pin": "000001"}).status_code == 401
    r = c.post("/api/auth/pin", json={"pin": CODE})
    assert r.status_code == 401 and "réessaie dans" in r.json()["detail"]           # même le bon code attend
    g.now = lambda t=g.now() + 301: t
    assert c.post("/api/auth/pin", json={"pin": CODE}).status_code == 200


def test_passkey_du_telephone(app, ouvert):
    t = tel(app)
    assert t.post("/api/auth/pin", json={"pin": CODE}).status_code == 200
    o = t.post("/api/sec/passkey/options").json()
    assert t.post("/api/sec/passkey", json=cree(o, "https://ailleurs.exemple")).status_code == 422
    assert t.post("/api/sec/passkey", json=cree(t.post("/api/sec/passkey/options").json(), TEL, uv=False)).status_code == 422
    assert t.post("/api/sec/passkey", json=cree(t.post("/api/sec/passkey/options").json(), TEL)).status_code == 200
    t2 = tel(app)
    o = t2.post("/api/auth/passkey/options").json()
    faux = signe(o, TEL)
    faux["signature"] = signe({**o, "challenge": "x"}, TEL)["signature"]
    assert t2.post("/api/auth/passkey", json=faux).status_code == 401
    copie = signe(t2.post("/api/auth/passkey/options").json(), TEL)
    assert t2.post("/api/auth/passkey", json=copie).status_code == 200
    assert t2.get("/api/profile").status_code == 200
    assert tel(app).post("/api/auth/passkey", json=copie).status_code == 401           # la même réponse ne sert pas deux fois


def _sceau(texte: bytes) -> str:
    """Signature du téléphone (ECDSA P-256, SHA-256) avec la clé de l'appareil simulé."""
    e, k = int.from_bytes(hashlib.sha256(texte).digest(), "big"), 0x5566778899AABB
    r = sec._affine(sec._jmul(sec._G, k))[0] % sec._N
    ent = lambda n: b"\x02" + bytes([len(b := n.to_bytes(n.bit_length() // 8 + 1, "big"))]) + b  # noqa: E731
    sig = ent(r) + ent(pow(k, -1, sec._N) * (e + r * D) % sec._N)
    return sec.b64u(b"\x30" + bytes([len(sig)]) + sig)


def test_face_id_de_l_app_iphone(app, ouvert):
    cle = {"pub": sec.b64u(b"\x04" + X.to_bytes(32, "big") + Y.to_bytes(32, "big")), "name": "iPhone"}
    t = tel(app)
    assert t.post("/api/auth/device/options").status_code == 404                       # rien d'enregistré
    assert t.post("/api/sec/device", json=cle).status_code == 401                      # verrouillé : personne n'ajoute sa clé
    assert t.post("/api/auth/pin", json={"pin": CODE}).status_code == 200
    for bad in ("", "pas une clé", sec.b64u(b"\x04" + bytes(64))):
        assert t.post("/api/sec/device", json={"pub": bad}).status_code == 422, bad
    did = t.post("/api/sec/device", json=cle).json()["id"]
    assert [d["name"] for d in t.get("/api/sec").json()["devices"]] == ["iPhone"] and "key" not in t.get("/api/sec").json()["devices"][0]
    assert t.get("/api/reglages").json()["passkeys"] == 1
    neuf = tel(app)
    assert neuf.get("/api/auth/status").json()["devices"] == 1
    defi = lambda: neuf.post("/api/auth/device/options").json()["challenge"]  # noqa: E731
    c = defi()
    assert neuf.post("/api/auth/device", json={"id": did, "challenge": c, "signature": _sceau(b"finanza-device:autre")}).status_code == 401
    assert neuf.get("/api/profile").status_code == 401
    c = defi()
    bon = {"id": did, "challenge": c, "signature": _sceau(b"finanza-device:" + c.encode())}
    assert neuf.post("/api/auth/device", json=bon).status_code == 200 and neuf.get("/api/profile").status_code == 200
    assert tel(app).post("/api/auth/device", json=bon).status_code == 401              # le même défi ne sert pas deux fois
    assert pc(app).delete(f"/api/sec/device/{did}").status_code == 401
    assert ouvert.delete(f"/api/sec/device/{did}").status_code == 200                  # iPhone perdu : retiré depuis le PC
    assert tel(app).post("/api/auth/device/options").status_code == 404


def test_code_oublie(app, ouvert):
    """Sur le PC : Windows Hello confirme, un nouveau code remplace l'ancien, les données et les passkeys restent."""
    told = []
    app.state.alerts.notify = lambda t, b: told.append((t, b))
    ouvert.put("/api/profile", json={"name": "Zoé"})
    t = tel(app)
    t.post("/api/auth/pin", json={"pin": CODE})
    t.post("/api/sec/passkey", json=cree(t.post("/api/sec/passkey/options").json(), TEL))
    c = pc(app)
    for _ in range(5):
        c.post("/api/auth/pin", json={"pin": "000001"})
    o = c.post("/api/auth/forgot/options").json()
    assert o["rp"]["id"] == "localhost" and o["authenticatorSelection"]["userVerification"] == "required"
    token = c.post("/api/auth/forgot", json=cree(o, PC)).json()["token"]
    assert t.get("/api/profile").status_code == 200                              # rien n'a encore changé
    assert c.post("/api/auth/setup", json={"pin": "111111", "token": token}).status_code == 422      # le jeton sert encore après un code refusé
    assert c.post("/api/auth/setup", json={"pin": NEUF, "token": token}).status_code == 200
    assert c.get("/api/profile").json()["name"] == "Zoé"
    assert told and told[0][0] == "Nouveau code"
    assert ouvert.get("/api/profile").status_code == 401 and t.get("/api/profile").status_code == 401     # les autres se reconnectent
    assert pc(app).post("/api/auth/pin", json={"pin": CODE}).status_code == 401
    assert pc(app).post("/api/auth/pin", json={"pin": NEUF}).status_code == 200
    assert t.post("/api/auth/passkey", json=signe(t.post("/api/auth/passkey/options").json(), TEL)).status_code == 200
    assert c.post("/api/auth/setup", json={"pin": CODE, "token": token}).status_code == 422                # jeton à usage unique


def test_code_oublie_refuse(app, ouvert):
    """Sans identité confirmée, ou depuis un autre appareil, l'ancien code reste le seul valable."""
    c, t, g = pc(app), tel(app), app.state.guard
    assert t.post("/api/auth/forgot/options").status_code == 403
    o = c.post("/api/auth/forgot/options").json()
    assert t.post("/api/auth/forgot", json=cree(o, PC)).status_code == 403
    ask = lambda: c.post("/api/auth/forgot/options").json()  # noqa: E731
    for body in (cree(ask(), PC, uv=False), cree(ask(), "http://localhost:9999"), cree(ask(), PC, rp="ailleurs.exemple"),
                 cree({**o, "challenge": "inventé"}, PC), {}, {"clientDataJSON": "e30", "attestationObject": ""}):
        assert c.post("/api/auth/forgot", json=body).status_code == 401, body
    login = c.post("/api/auth/forgot", json=cree({**ask(), "challenge": g.challenge("reg")}, PC))
    assert login.status_code == 401                                           # une demande faite pour autre chose ne sert pas ici
    for token in ("", "inventé", g.challenge("oubli"), None):
        assert c.post("/api/auth/setup", json={"pin": NEUF, "token": token}).status_code in (409, 422), token
    token = c.post("/api/auth/forgot", json=cree(ask(), PC)).json()["token"]
    assert t.post("/api/auth/setup", json={"pin": NEUF, "token": token}).status_code == 409
    now = g.now()
    g.now = lambda: now + sec.RENEW_TTL + 1
    assert c.post("/api/auth/setup", json={"pin": NEUF, "token": token}).status_code == 422
    g.now = lambda: now
    assert pc(app).post("/api/auth/pin", json={"pin": CODE}).status_code == 200


def test_remise_a_zero_en_ligne_de_commande(tmp_path):
    g = sec.Guard(Database(str(tmp_path / "finanza.db")))
    g.set_pin(CODE, local=True)
    tok = g.new_session("", "", "code")
    g.reset()
    assert not g.configured() and g.check(tok) == "none"


def _cadre(tmp_path, monkeypatch, valeur):
    monkeypatch.setenv("FINANZA_CADRES", valeur)
    h = TestClient(create_app(str(tmp_path / "f.db"), lock=False)).get("/api/health").headers
    regle = next(r.strip() for r in h["Content-Security-Policy"].split(";") if r.strip().startswith("frame-ancestors"))
    return regle, h.get("X-Frame-Options")


def test_personne_ne_peut_encadrer_finanza_par_defaut(tmp_path, monkeypatch):
    """Sans origine exacte (schéma, hôte, port), aucune page ne peut afficher Finanza dans un cadre."""
    for i, valeur in enumerate(("", " , ", "*", "https://*.ts.net", "https:", "localhost:8700", "http://localhost:8700/page", "http://localhost:*",
                                "https://a.fr; script-src *", "https://a.fr https://b.fr", "'self'")):
        (tmp_path / str(i)).mkdir()
        assert _cadre(tmp_path / str(i), monkeypatch, valeur) == ("frame-ancestors 'none'", "DENY"), valeur


def test_cadres_permis(tmp_path, monkeypatch):
    regle, xfo = _cadre(tmp_path, monkeypatch, "http://localhost:8700, * ,https://pc.exemple.ts.net:10000")
    assert regle == "frame-ancestors http://localhost:8700 https://pc.exemple.ts.net:10000" and xfo is None
