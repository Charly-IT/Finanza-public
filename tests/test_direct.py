"""Cours en direct (décodage, connexion, service), règle de sortie d'une ligne, actualités et séances d'une fiche. Sans réseau."""
import base64
import datetime as dt
import json
import socket
import struct
import time

import pytest
from fastapi.testclient import TestClient

from finanza import direct as dr
from finanza import pays
from finanza.analyse import ligne
from finanza.analyse.models import Prices
from finanza.api import create_app
from finanza.sources import SourceError


# --- décodage du flux -----------------------------------------------------------------------------------
def _varint(n: int) -> bytes:
    out = b""
    while n > 127:
        out, n = out + bytes([n & 127 | 128]), n >> 7
    return out + bytes([n])


def _message(code="AAA.PA", px=95.5, at=1_798_000_000, cur="EUR", kind=8, hours=1, pct=1.25, high=96.0, low=94.0) -> str:
    text = lambda n, v: _varint(n << 3 | 2) + _varint(len(v)) + v.encode()                         # noqa: E731
    real = lambda n, v: _varint(n << 3 | 5) + struct.pack("<f", v)                                 # noqa: E731
    whole = lambda n, v: _varint(n << 3) + _varint(v)                                              # noqa: E731
    raw = text(1, code) + real(2, px) + whole(3, at * 1000 * 2) + text(4, cur) + whole(6, kind) + whole(7, hours) + real(8, pct) + real(10, high) + real(11, low)
    return json.dumps({"type": "pricing", "message": base64.b64encode(raw).decode()})


def test_lecture_d_un_cours():
    assert dr.tick(_message()) == ("AAA.PA", {"p": 95.5, "c": 1.25, "t": 1_798_000_000, "h": 96.0, "l": 94.0})
    assert dr.tick(_message("BBB.L", 1234.0, cur="GBp"))[1]["p"] == 12.34                           # Londres cote en pence
    assert dr.tick(_message("AAA", hours=2)) is None                                               # hors séance : le cours de clôture reste
    assert dr.tick(_message("BTC-EUR", kind=41, hours=0))[0] == "BTC-EUR"                           # une crypto cote sans arrêt
    for bad in ("", "[]", "{}", '{"type":"pricing"}', '{"type":"pricing","message":"%%%"}', '{"type":"pricing","message":"CgM="}', _message("<b>")):
        assert dr.tick(bad) is None


# --- connexion ------------------------------------------------------------------------------------------
@pytest.fixture
def wire():
    a, b = socket.socketpair()
    link = dr.Link.__new__(dr.Link)
    link.sock, link.buf, link.part = a, bytearray(), b""
    a.settimeout(.2)
    b.settimeout(2)
    yield link, b
    a.close(); b.close()


def test_messages_de_la_connexion(wire):
    link, far = wire
    far.sendall(b"\x81\x02ok" + b"\x01\x02ab" + b"\x89\x01!" + b"\x80\x01c")                           # entier, en deux morceaux avec un ping entre les deux
    assert link.read() == ["ok", "abc"]
    got = far.recv(100)
    assert got[0] == 0x8A and got[1] == 0x81 and got[6] ^ got[2] == ord("!")                        # réponse au ping, masquée
    link.send("x" * 200)
    got = far.recv(1000)
    assert got[:2] == b"\x81\xfe" and struct.unpack(">H", got[2:4])[0] == 200 and bytes(c ^ got[4 + i % 4] for i, c in enumerate(got[8:])) == b"x" * 200
    assert link.read() == []                                                                       # rien reçu : on rend la main
    far.sendall(b"\x81\x7f" + struct.pack(">Q", 1 << 40))
    with pytest.raises(OSError):
        link.read()                                                                                # message démesuré


def test_connexion_fermee(wire):
    link, far = wire
    far.sendall(b"\x88\x00")
    with pytest.raises(OSError):
        link.read()


# --- service --------------------------------------------------------------------------------------------
class FakeLink:
    made: list = []

    def __init__(self, url):
        self.sent, self.closed = [], False
        FakeLink.made.append(self)

    def send(self, text, op=1):
        self.sent.append(json.loads(text))

    def read(self):
        time.sleep(.02)
        return [_message(c, 10.0, int(time.time()) - 5) for c in self.sent[0]["subscribe"]] if len(self.sent) == 1 else []

    def close(self):
        self.closed = True


class On:
    on = True

    def installed(self, _):
        return self.on


def _wait(ok, s=3.0):
    end = time.time() + s
    while time.time() < end:
        if ok():
            return True
        time.sleep(.02)
    return False


def test_service_en_direct(monkeypatch):
    FakeLink.made = []
    src = On()
    d = dr.Direct(src, link=FakeLink)
    first = d.ask(["AAA.PA", "BTC-EUR", "<x>", "AAA.PA"])
    assert first == {"q": {}, "next": 2}
    assert _wait(lambda: len(d.ask(["AAA.PA", "BTC-EUR"])["q"]) == 2)
    q = d.ask(["AAA.PA"])
    assert list(q["q"]) == ["AAA.PA"] and q["q"]["AAA.PA"]["live"] and 4 <= q["q"]["AAA.PA"]["late"] <= 8 and q["next"] == 2
    assert FakeLink.made[0].sent[0] == {"subscribe": ["AAA.PA", "BTC-EUR"]}                          # seuls les codes affichés partent
    monkeypatch.setattr(dr, "IDLE_S", 0)                                                           # plus aucune page ouverte : la connexion se ferme
    assert _wait(lambda: d.job is None and FakeLink.made[0].closed) and len(FakeLink.made) == 1
    src.on = False
    assert d.ask(["AAA.PA"]) == {"q": {}, "next": 60} and d.job is None                               # source coupée : rien ne part


def test_route_du_direct(tmp_path):
    app = create_app(tmp_path / "d.db", background=False, lock=False, defaults=False)
    app.state.direct.link = FakeLink
    c = TestClient(app)
    assert c.get("/api/direct?s=AAA.PA").json() == {"q": {}, "next": 60}                             # Yahoo pas activé
    assert c.get("/api/direct").json()["q"] == {}


# --- règle de sortie ------------------------------------------------------------------------------------
def _days(closes, spread=1.0) -> Prices:
    p, n = Prices(kind="EQUITY"), len(closes)
    for i, x in enumerate(closes):
        p.dates.append((dt.date.today() - dt.timedelta(days=n - 1 - i)).isoformat())
        p.close.append(x); p.high.append(x + spread); p.low.append(x - spread)
    return p


def _ago(n):
    return (dt.date.today() - dt.timedelta(days=n)).isoformat()


def test_seuil_de_sortie():
    flat = _days([100.0] * 60)                                                                     # amplitude d'une séance : 2
    s = ligne.floor(flat, 100.0, _ago(30), True)
    assert s == {"stop": 92.0, "kind": "achat", "high": 100.0}                                      # prix moyen moins 4 amplitudes
    up = _days([100.0] * 30 + [150.0] * 30)
    s = ligne.floor(up, 100.0, _ago(40), True)
    assert s["kind"] == "suiveur" and s["high"] == 150 and 120 < s["stop"] < 126                     # il monte avec le cours…
    assert ligne.floor(up, 100.0, _ago(40), True, mine=140.0)["kind"] == "choisi"                    # … et un seuil choisi plus haut l'emporte
    down = _days([100.0] * 30 + [60.0] * 30)
    assert ligne.floor(down, 100.0, _ago(5), False)["stop"] < 60 < ligne.floor(down, 100.0, _ago(50), True)["stop"]      # ligne découverte déjà en perte
    assert ligne.floor(_days([100.0] * 10), 100.0, _ago(5), True) is None and ligne.floor(flat, None, _ago(5), True) is None


def test_conseil_sur_une_ligne():
    a = ligne.advice
    assert a(91.0, 3, 92.0, 10) == {"action": "vendre", "why": "seuil", "sell": 3}
    assert a(99.0, 3, 92.0, 10) == {"action": "garder", "why": "", "sell": 0.0}
    assert a(99.0, 3, 92.0, 10, fragile=True) == {"action": "alleger", "why": "qualite", "sell": 1.5}
    assert a(99.0, 3, 92.0, 10, grave="Enquête ouverte")["why"] == "nouvelle"
    assert a(99.0, 10, 92.0, 50) == {"action": "alleger", "why": "poids", "sell": 5.0}


@pytest.fixture
def held(tmp_path, monkeypatch):
    """Un compte avec une ligne, des cours inventés, et l'app autour."""
    from finanza.analyse.yahoo import Yahoo

    def make(closes, qty=2.0, pru=100.0, name="Compte-titres"):
        p = _days(closes)
        monkeypatch.setattr(Yahoo, "prices", lambda self, t, rng="2y", scale=1.0, age=0: p)
        app = create_app(tmp_path / "l.db", background=False, lock=False, defaults=False)
        app.state.sources.db.kv_set("sources", {"yahoo": {"installed": 1}})
        app.state.sources.quote = lambda s: {"symbol": s, "name": "Société Test", "price": p.close[-1], "currency": "EUR", "change_pct": 0.0, "spark": []}
        c = TestClient(app)
        c.put("/api/profile", json={"name": "Alex", "country": "FR", "currency": "EUR"})
        c.post("/api/accounts", json={"name": name, "type": "bourse"})
        aid = next(a["id"] for a in c.get("/api/accounts").json() if a["name"] == name)
        r = c.put(f"/api/accounts/{aid}", json={"positions": [{"kind": "bourse", "symbol": "AAA.PA", "qty": qty, "pru": pru}]})
        assert r.status_code == 200, r.text
        c.post("/api/accounts/refresh", json={})
        return app, c, aid
    return make


def test_ma_ligne(held):
    app, c, aid = held([100.0] * 30 + [150.0] * 20 + [120.0] * 10)
    book = lambda: app.state.sources.db.kv_get("lignes", None)                                       # noqa: E731
    assert book() == [{"ticker": "AAA.PA", "d": _ago(0)}]                                           # découverte à la lecture du compte
    x = c.get("/api/titres/aaa.pa").json()
    assert (x["qty"], x["value"], x["cost"], x["gain"], x["accounts"], x["since"]) == (2, 240, 200, 40, ["Compte-titres"], None)
    assert x["action"] == "alleger" and x["why"] == "poids" and x["sale"]["amount"] == pytest.approx(180, abs=.1)      # seule ligne : 100 % des placements
    assert x["sale"]["tax"] == pytest.approx(30 * .314, abs=.05)                                    # l'impôt ne porte que sur la part vendue
    x = c.put("/api/titres/AAA.PA", json={"since": _ago(40)}).json()                                  # la vraie date d'achat : le seuil suit le plus haut depuis
    assert x["since"] == _ago(40) and x["stop_kind"] == "suiveur" and x["stop"] > 100
    x = c.put("/api/titres/AAA.PA", json={"stop": "125,5"}).json()
    assert (x["mine"], x["stop"], x["action"], x["why"], x["sell"]) == (125.5, 125.5, "vendre", "seuil", 2)
    assert next(r for r in c.get("/api/titres").json() if r["ticker"] == "AAA.PA")["rule"] == {"action": "vendre", "why": "seuil", "stop": 125.5}
    x = c.put("/api/titres/AAA.PA", json={"stop": "", "since": ""}).json()
    assert x["mine"] is None and x["since"] is None
    for bad in ({"stop": -1}, {"since": (dt.date.today() + dt.timedelta(days=1)).isoformat()}, {"since": "hier"}):
        assert c.put("/api/titres/AAA.PA", json=bad).status_code == 422
    assert c.get("/api/titres/BBB.PA").json() == {}                                                 # pas détenu : rien à montrer


def test_ligne_vendue_puis_oubliee(tmp_path):
    from finanza.analyse.service import Analyse
    from finanza.db import Database
    from finanza.sources import Sources
    db = Database(tmp_path / "t.db")
    ana = Analyse(db, Sources(db, lambda u, b=None: {}))
    have = [{"name": "CTO", "group": "placements", "balance": 10, "auto": {"lines": [{"kind": "bourse", "symbol": "AAA", "qty": 2, "value": 10.0, "price": 5.0}]}}]
    ana.lines_seen(have, {"AAA": ("2026-01-05", 2.0)})
    assert db.kv_get("lignes", None) == [{"ticker": "AAA", "d": _ago(0), "t": "2026-01-05"}]          # premier achat lu chez le courtier
    ana.lines_seen([])
    assert db.kv_get("lignes", None)[0]["off"] == _ago(0)
    ana.lines_seen(have)
    assert "off" not in db.kv_get("lignes", None)[0]                                                 # revenue : tout est gardé
    ana.lines_seen([])
    db.kv_set("lignes", [{**x, "off": _ago(9)} for x in db.kv_get("lignes", None)])
    ana.lines_seen([])
    assert db.kv_get("lignes", None) == []
    ana.lines_seen(have, {"AAA": ("2026-01-05", 1.0)})
    assert "t" not in db.kv_get("lignes", None)[0]                                                   # les opérations lues n'expliquent pas toute la ligne


def test_ligne_dans_un_pea(held):
    _, c, aid = held([100.0] * 50 + [80.0] * 10, name="PEA")
    x = c.get("/api/titres/AAA.PA").json()
    assert x["sale"]["tax"] == 0                                                                    # vendre dans un PEA ne coûte rien
    accs = c.get("/api/accounts").json()
    pea = next(a for a in accs if a["id"] == aid)
    assert pays.account_rate("FR", pea) == 18.6 and pays.account_rate("FR", {"type": "bourse", "name": "CTO"}) == 31.4 == pays.account_rate("FR", None)
    assert pays.account_rate("BE", pea) == pays.tax_rate("BE", "bourse")
    r = c.get(f"/api/achat/AAA.PA?montant=100&compte={aid}").json()
    assert r["tax_rate"] == 18.6


def test_seuil_atteint_signale_une_fois(held):
    app, c, _ = held([100.0] * 60)
    sent, al = [], app.state.alerts
    al.notify = lambda t, b: sent.append((t, b)) or True
    st = al._st()
    st["rules"] = [{"id": "a", "kind": "avis", "on": True}]
    al._save(st)
    al.check()
    assert sent == []
    c.put("/api/titres/AAA.PA", json={"stop": 101})
    al.check(); al.check()
    assert sent == [("Société Test : seuil de sortie atteint", "Le cours est passé en dessous de 101,00 EUR.")]
    c.put("/api/titres/AAA.PA", json={"stop": 90})                                                   # repassée nettement au-dessus : elle pourra prévenir de nouveau
    al.check()
    c.put("/api/titres/AAA.PA", json={"stop": 101})
    al.check()
    assert len(sent) == 2


# --- séances, variation du jour, actualités ----------------------------------------------------------------
def _chart(cur="EUR", px=95.51, prev=95.30):
    return {"chart": {"result": [{"meta": {"currency": cur, "regularMarketPrice": px, "chartPreviousClose": prev, "regularMarketTime": 1_798_117_446, "regularMarketDayHigh": 96.2,
                                          "regularMarketDayLow": 95.5, "longName": "Société Test", "instrumentType": "EQUITY"},
                                 "timestamp": [1_798_099_200, 1_798_099_500], "indicators": {"quote": [{"open": [96.2, 95.9], "high": [96.2, 96.0], "low": [95.8, 95.5], "close": [95.9, 95.51]}]}}]}}


def test_seance_du_jour(tmp_path, monkeypatch):
    from finanza.analyse.yahoo import Yahoo
    monkeypatch.setattr(Yahoo, "_fetch", lambda self, url: _chart("GBp", 9551.0, 9530.0) if ".L" in url else _chart())
    app = create_app(tmp_path / "s.db", background=False, lock=False, defaults=False)
    app.state.sources.db.kv_set("sources", {"yahoo": {"installed": 1}})
    c = TestClient(app)
    d = c.get("/api/cours/AAA.PA?range=1j").json()
    assert d["points"][0]["t"] == "2026-12-24T08:00:00Z"                                             # une heure de séance, à lire dans le fuseau de l'utilisateur
    assert (d["day"]["price"], d["day"]["prev"], d["day"]["change_pct"], d["day"]["open"], d["day"]["high"]) == (95.51, 95.30, 0.22, 96.2, 96.2) and not d["day"]["live"]
    y = c.get("/api/cours/AAA.PA?range=1a").json()
    assert y["points"][0]["t"] == "2026-12-24T08:00:00" and "day" not in y                           # un point par jour : une date, sans fuseau
    p = c.get("/api/cours/BBB.L?range=1j").json()
    assert p["currency"] == "GBP" and p["day"]["price"] == 95.51 and p["points"][1]["c"] == pytest.approx(.9551)


def test_variation_du_jour_quand_yahoo_n_a_pas_encore_cloture(tmp_path):
    from finanza.analyse.models import Fundamentals, MarketData
    from finanza.analyse.service import Analyse
    from finanza.db import Database
    from finanza.sources import Sources

    class Y:
        def load(self, t, bench):
            f = Fundamentals(ticker=t, name="Société Test", currency="EUR", quote_currency="EUR", price=95.51)
            return MarketData(fundamentals=f, prices=_days([94.0] * 299 + [95.30]), benchmark=_days([100.0] * 300)), {"prev": 95.30, "pe": 8.4, "dividend": 6.46, "dividend_pct": 6.78}

        def prices(self, t, rng="2y", scale=1.0, age=0):
            return _days([94.0] * 299 + [95.30])
    db = Database(tmp_path / "v.db")
    a = Analyse(db, Sources(db, lambda u, b=None: {}), Y()).avis("AAA.PA")
    assert a["change_pct"] == 0.22 and a["figures"]["pe"] == 8.4 and a["figures"]["dividend"] == 6.46   # et non l'écart entre les deux dernières clôtures connues


def test_comptes_ou_le_titre_ne_s_achete_pas(held):
    app, c, aid = held([100.0] * 60, name="PEA")
    from finanza.analyse.service import Analyse
    fiche = {"ticker": "AAA", "quote_type": "EQUITY", "country": "United States"}
    orig, Analyse.avis = Analyse.avis, lambda self, t, refresh=False: dict(fiche)
    try:
        assert c.get("/api/avis/AAA").json()["off"] == [aid]
        fiche.update(ticker="AAA.PA", country="France")
        assert c.get("/api/avis/AAA.PA").json()["off"] == []
        fiche.update(ticker="AAA", quote_type="ETF", country=None)
        assert c.get("/api/avis/AAA").json()["off"] == []                                             # un fonds : Finanza ne sait pas, il laisse le choix
    finally:
        Analyse.avis = orig


def test_actualites_d_une_societe(tmp_path):
    from email.utils import format_datetime
    app = create_app(tmp_path / "n.db", background=False, lock=False, defaults=False)
    src, asked = app.state.sources, []
    src.db.kv_set("sources", {"news": {"installed": 1}})
    now = format_datetime(dt.datetime.now(dt.timezone.utc))
    titles = ["Acme relève ses objectifs", "Un titre sans rapport", "Acme relève ses objectifs", "ACME Cours Action ACM, Cotation Bourse Paris"]
    rss = "<rss><channel>" + "".join(f"<item><title>{t} - Journal {i}</title><link>https://exemple.test/{i}</link><pubDate>{now}</pubDate><source>Journal {i}</source></item>" for i, t in enumerate(titles)) + "</channel></rss>"
    src.text = lambda sid, url, ttl: asked.append(url) or rss
    src.db.cache_set("avis:ACM.PA", {"ticker": "ACM.PA", "name": "Acme", "quote_type": "EQUITY"})
    src.db.cache_set("avis:ETF.PA", {"ticker": "ETF.PA", "name": "Fonds Monde", "quote_type": "ETF"})
    c = TestClient(app)
    assert [x["title"] for x in c.get("/api/veille?ticker=acm.pa").json()["items"]] == ["Acme relève ses objectifs"]
    assert c.get("/api/veille?ticker=ETF.PA").json() == {"items": []} and len(asked) == 1               # un fonds n'a pas d'actualité à lui


def test_premier_achat_lu_chez_le_courtier(tmp_path):
    app = create_app(tmp_path / "b.db", background=False, lock=False, defaults=False)
    t = lambda i, d, side, q: {"id": str(i), "date": d, "symbol": "AAA", "side": side, "qty": q}            # noqa: E731
    ops = [t(1, "2026-01-05", "achat", 2), t(2, "2026-02-05", "vente", 2), t(3, "2026-03-05", "achat", 1), t(4, "2026-04-05", "achat", .5)]
    app.state.sources.db.kv_set("ibkr_ops", {"trades": {x["id"]: x for x in ops}})
    assert app.state.ibkr.bought() == {"AAA": ("2026-03-05", 1.5)}                                   # tout vendu puis racheté : la date repart du rachat


def test_sigle_des_cryptos(tmp_path):
    app = create_app(tmp_path / "c.db", background=False, lock=False, defaults=False)
    app.state.sources.db.kv_set("coin_ids", {"ZZZ": "zzz-coin", "NON": None})
    s = app.state.sources.coin_symbols()
    assert s["bitcoin"] == "BTC" and s["dogecoin"] == "DOGE" and s["zzz-coin"] == "ZZZ" and None not in s


def test_courbe_d_une_crypto_sans_trou(tmp_path):
    from finanza.crypto import holes
    app = create_app(tmp_path / "h.db", background=False, lock=False, defaults=False)
    cry = app.state.crypto
    src, day = app.state.sources, lambda *hours: [{"t": f"2026-12-24T{h:02d}:00:00Z", **dict.fromkeys("ohlc", 10.0)} for h in hours]
    assert not holes(day(*range(8))) and holes(day(0, 1, 2, 3, 4, 5, 9))
    src.coin = lambda cid, cur: {"id": cid, "symbol": "BTC", "price": 10.0}
    src.coin_history = lambda cid, cur, days: [("2026-12-24T00:00:00Z", 11.0), ("2026-12-24T01:00:00Z", 12.0)]
    cry._yahoo = lambda sym, price: "BTC-EUR"
    cry.ana.chart = lambda t, rng: {"currency": "EUR", "points": day(*range(8)) if rng != "24h" else day(0, 1, 2, 3, 4, 5, 9)}
    assert cry.chart("bitcoin", "1j")["source"] == "CoinGecko" and cry.chart("bitcoin", "7j")["source"] == "Yahoo Finance"

    def down(*_):
        raise SourceError("saturé")
    src.coin_history = down
    assert cry.chart("bitcoin", "1j")["source"] == "Yahoo Finance"                                    # mieux vaut une courbe trouée que rien
