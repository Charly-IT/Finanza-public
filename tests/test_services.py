"""Finary et Interactive Brokers : connexion, lecture, comptes rangés sans doublon (réseau simulé, chiffres inventés)."""
import base64
import datetime as dt
import json
import urllib.parse

import pytest

from finanza import finary as fi
from finanza import ibkr as ib
from finanza.sources import Unreachable
from tests.test_sources import _c

TODAY = dt.date.today()


# --- Finary -------------------------------------------------------------------------------------------------
def acc(i, name, typ, total, conn="k1"):
    return {"id": i, "attributes": {"name": name, "account_type": typ, "total_owned_value_eur": str(total)},
            "relationships": {"institution_connection": {"data": {"id": conn}}}}


def line(hid, name, sym, isin, qty, worth, cur="EUR"):
    return {"type": "security", "attributes": {"name": name, "symbol": sym, "isin": isin, "currency": cur, "quantity": str(qty), "current_value": str(worth), "holding_id": hid}}


def cash(v, cur="EUR"):
    return {"type": "cash", "attributes": {"name": "Euro", "currency": cur, "quantity": str(v), "current_value": str(v), "holding_id": "x"}}


def finary_data():
    return {
        "accounts": {"data": [acc("t1", "PEA Titres Titres", "investment", 1010), acc("e1", "PEA Espèces Espèces", "investment", 40), acc("l1", "Livret A", "saving", 2000),
                              acc("c1", "Compte de chèques", "checking", 300), acc("i1", "Moi", "investment", 500, "k2"), acc("m1", "Maison", "real-estate", 150000, None),
                              acc("p1", "Prêt", "loan", -900), acc("z1", "Autre chose", "nft", 5)],
                     "included": [{"id": "k1", "type": "institution-connections", "relationships": {"institution": {"data": {"id": "b1"}}}},
                                  {"id": "k2", "type": "institution-connections", "relationships": {"institution": {"data": {"id": "b2"}}}},
                                  {"id": "b1", "type": "institutions", "attributes": {"name": "Banque Exemple"}},
                                  {"id": "b2", "type": "institutions", "attributes": {"name": "Interactive Brokers"}}]},
        # 10 titres à 100 € : le cours simulé ; le second n'a pas de code sûr, sa valeur est celle de Finary
        "holdings": {"t1": {"data": [line("h1", "Fonds Exemple", "FEX", "FR0000000001", 6, 600), line("h2", "Fonds irlandais", "FIR", "IE0000000002", 4, 390), cash(20)], "included": []},
                     "e1": {"data": [cash(40)], "included": []},
                     "i1": {"data": [{"type": "security-holdings", "id": "9", "attributes": {"quantity": "5", "buying_price": "80", "buying_price_currency": "USD", "current_value": "400", "current_value_currency": "EUR"},
                                      "relationships": {"security": {"data": {"type": "securities", "id": "s9"}}}},
                                     {"type": "fiat-holdings", "attributes": {"quantity": "100", "current_value": "100", "current_value_currency": "EUR"}}],
                            "included": [{"id": "s9", "type": "securities", "attributes": {"isin": "US0378331005", "symbol": "AAPL", "name": "Apple", "current_price_currency_code": "USD"}}]}},
        "tx": {"t1": [{"holding_id": "h1", "valuable_type": "security", "transaction_type": "buy", "quantity": "8", "amount": "640", "date": "2026-01-01"},
                      {"holding_id": "h1", "valuable_type": "security", "transaction_type": "sell", "quantity": "2", "amount": "190", "date": "2026-03-01"}]},
        "past": {"all": [("2026-01-01", "1000"), ("2026-06-01", "3000")], "1m": [("2026-06-01", "3100"), ("2026-06-02", "3200")]}}


class Fake:
    """Imite la page de connexion et le serveur de lecture de Finary. Chaque renouvellement remplace l'ancien accord."""

    def __init__(self):
        self.d, self.n, self.calls, self.down, self.says = finary_data(), 1, [], False, None

    def __call__(self, method, url, body, headers):
        self.calls.append(url)
        if self.down:
            raise Unreachable("Finary ne répond pas.")
        if url.endswith("/oauth/register"):
            return 201, {}, json.dumps({"client_id": "cid"}).encode()
        if url.endswith("/oauth/token"):
            f = dict(urllib.parse.parse_qsl(body.decode()))
            if f["grant_type"] == "refresh_token" and f["refresh_token"] != f"ref{self.n}" or f["grant_type"] == "authorization_code" and f["code"] != "bon":
                return 400, {}, b'{"error":"invalid_grant"}'
            self.n += f["grant_type"] == "refresh_token"
            return 200, {}, json.dumps({"access_token": f"acc{self.n}", "refresh_token": f"ref{self.n}", "expires_in": 3600}).encode()
        assert url == fi.MCP
        if headers["Authorization"] != f"Bearer acc{self.n}":
            return 401, {}, b""
        m = json.loads(body)
        if "id" not in m:
            return 202, {}, b""
        if m["method"] == "initialize":
            out = {}
        elif self.says:
            out = {"isError": True, "content": [{"type": "text", "text": self.says}]}
        else:
            name, a = m["params"]["name"], m["params"]["arguments"]
            out = {"content": [{"type": "text", "text": json.dumps(
                self.d["accounts"] if name == "accounts" else self.d["holdings"].get(a["account_id"], {"data": []}) if name == "holdings"
                else {"transactions": self.d["tx"].get(a["account_id"], [])} if name == "investment_transactions"
                else {"family": {"points": [{"at": f"{d}T00:00:00Z", "value": v} for d, v in self.d["past"].get(a["period"], [])]}})}]}
        return 200, {"content-type": "text/event-stream", "mcp-session-id": "s"}, f"event: message\ndata: {json.dumps({'jsonrpc': '2.0', 'id': m['id'], 'result': out})}\n\n".encode()


def app(tmp_path, fake=None):
    c = _c(tmp_path)
    for s in ("yahoo", "frankfurter", "coingecko"):
        c.post(f"/api/sources/{s}")
    c.app.state.finary.http = c.fake = fake or Fake()
    return c


def connect(c, code="bon"):
    url = c.post("/api/finary/start", json={"origin": "http://localhost:8780"}).json()["url"]
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
    assert q["redirect_uri"] == ["http://127.0.0.1:8780/api/finary/callback"] and q["code_challenge_method"] == ["S256"]
    return c.get("/api/finary/callback", params={"code": code, "state": q["state"][0]})


def by_name(c):
    return {a["name"]: a for a in c.get("/api/accounts").json()}


def test_connexion_et_comptes(tmp_path):
    c = app(tmp_path)
    r = connect(c)
    assert "Finary est relié" in r.text and "href='http://localhost:8780/#/reglages/finary'" in r.text      # le retour ramène là où Finanza était ouvert
    a = by_name(c)
    assert sorted(a) == ["Compte de chèques", "Livret A", "Maison", "Moi", "PEA", "Prêt"]                        # le PEA n'en fait qu'un, l'inconnu est laissé
    assert (a["Livret A"]["type"], a["Livret A"]["balance"], a["Livret A"]["institution"]) == ("livret", 2000, "Banque Exemple")
    assert (a["Prêt"]["type"], a["Prêt"]["balance"], a["Maison"]["type"]) == ("emprunt", 900, "immobilier")
    pea = a["PEA"]
    assert pea["balance"] == 6 * 100 + 390 + 40                                                                    # la ligne « espèces » du compte Titres n'est pas de l'argent
    assert [(p["kind"], p["symbol"]) for p in pea["positions"]] == [("bourse", "FEX.PA"), ("fixe", "IE0000000002")]
    assert pea["auto"]["lines"][0]["pru"] == 80 and pea["auto"]["lines"][0]["gain"] == 120                          # la vente ne change pas le prix moyen
    moi = a["Moi"]
    assert moi["balance"] == 5 * 100 / 1.25 + 100 and next(x for x in moi["auto"]["lines"] if x["symbol"] == "AAPL")["cost"] == 5 * 80 / 1.25
    s = c.get("/api/finary").json()
    assert s["on"] and not s["error"] and len(s["accounts"]) == 6 and s["same"] == []
    assert "acc1" not in json.dumps(c.get("/api/export").json()) and c.get("/api/reglages").json()["feeds"]["finary"] == "on"
    p = c.get("/api/wealth").json()["series"]
    assert [(x["date"], x["value"]) for x in p[:-1]] == [("2026-01-01", 1000), ("2026-06-01", 3100), ("2026-06-02", 3200)] and p[-1]["date"] == TODAY.isoformat()


def test_retour_refuse(tmp_path):
    c = app(tmp_path)
    assert "expiré" in c.get("/api/finary/callback", params={"code": "bon", "state": "faux"}).text
    assert "accord" in c.get("/api/finary/callback", params={"error": "access_denied"}).text
    assert "✕" in connect(c, "mauvais").text and not c.get("/api/finary").json()["on"]
    assert c.post("/api/finary/start", json={"origin": "http://192.168.1.5:8780"}).status_code == 422                # Finary n'accepte de revenir que sur ce PC, ou en https


def test_accord_renouvele_puis_perdu(tmp_path):
    c = app(tmp_path)
    connect(c)
    f = c.app.state.finary
    k = f._keys()
    f.vault.put("finary", {**k, "end": 0})
    assert c.post("/api/finary/sync").status_code == 200 and f._keys()["refresh"] == "ref2"
    # un autre appareil l'a renouvelé entre-temps : le jeton le plus récent vient du compte
    new = f._keys()
    f.vault.put("finary", {**new, "end": 0, "refresh": "ref1"})
    f.fresh = lambda: f.vault.put("finary", {**new, "end": 0})
    assert c.post("/api/finary/sync").status_code == 200 and f._keys()["refresh"] == "ref3"
    f.fresh = lambda: None
    f.vault.put("finary", {**f._keys(), "end": 0, "refresh": "vieux"})
    r = c.post("/api/finary/sync")
    assert r.status_code == 502 and "reconnecte-toi" in r.json()["detail"]


def test_panne_passagere_reste_discrete(tmp_path):
    c = app(tmp_path)
    connect(c)
    f = c.app.state.finary
    n = len(c.fake.calls)
    f.sync()
    assert len(c.fake.calls) == n                                                                                   # déjà lu dans l'heure
    c.fake.down = True
    f._up(tried=0)
    f.sync()
    assert f.state()["error"] is None
    f._up(tried=0, ok=0)
    f.sync()
    assert "ne répond pas" in f.state()["error"]
    c.fake.down, c.fake.says = False, "Rate limit exceeded"
    assert "limite" in c.post("/api/finary/sync").json()["detail"]
    c.fake.says = None
    c.post("/api/finary/sync")
    assert f.state()["error"] is None


def test_reponse_incomplete_et_mauvais_titre(tmp_path):
    c = app(tmp_path)
    connect(c)
    was = by_name(c)["PEA"]
    c.fake.d["holdings"]["t1"] = {"data": []}
    c.fake.d["accounts"]["data"][0]["attributes"]["total_owned_value_eur"] = "0"
    c.post("/api/finary/sync")
    assert by_name(c)["PEA"]["positions"] == was["positions"]                                                       # une panne de Finary n'efface pas le compte
    # le code trouvé désigne un autre titre : sa valeur vient de Finary
    c.fake.d["holdings"]["t1"] = {"data": [line("h1", "Fonds Exemple", "FEX", "FR0000000001", 6, 60)]}
    c.fake.d["accounts"]["data"][0]["attributes"]["total_owned_value_eur"] = "60"
    c.post("/api/finary/sync")
    assert by_name(c)["PEA"]["balance"] == 60 + 40


def test_compte_supprime_puis_repris(tmp_path):
    c = app(tmp_path)
    connect(c)
    c.delete(f"/api/accounts/{by_name(c)['Prêt']['id']}")
    c.post("/api/finary/sync")
    assert "Prêt" not in by_name(c)
    off = c.get("/api/finary").json()["off"]
    assert [x["name"] for x in off] == ["Prêt"]
    c.post("/api/finary/again", json={"key": off[0]["key"]})
    assert by_name(c)["Prêt"]["balance"] == 900
    c.delete("/api/finary")
    a = by_name(c)["PEA"]
    assert not c.get("/api/finary").json()["on"] and a["positions"] and "feed" not in a and a["balance"] == 1030


def test_meme_compte(tmp_path):
    c = app(tmp_path)
    mine = c.post("/api/accounts", json={"name": "Mon livret", "type": "livret", "balance": 1500, "date": "2026-02-01"}).json()
    bank = c.post("/api/accounts", json={"name": "Chez ma banque", "type": "courant", "balance": 300}).json()
    c.app.state.finary.acc.set_bank(bank["id"], {"uid": "u", "session": "s"})
    connect(c)
    a = by_name(c)
    assert "Compte de chèques" not in a                                                                             # au centime près celui de la banque : pas compté deux fois
    same = c.get("/api/finary").json()["same"]
    assert [(x["name"], [o["name"] for o in x["old"]]) for x in same] == [("Livret A", ["Mon livret"])]
    assert c.get("/api/reglages").json()["feeds"]["finary"] == "check"
    assert c.post("/api/feeds/same", json={"id": same[0]["id"], "old": mine["id"]}).status_code == 200
    a = by_name(c)
    assert "Livret A" not in a and a["Mon livret"]["balance"] == 2000 and a["Mon livret"]["points"] == 2
    c.fake.d["accounts"]["data"][2]["attributes"]["total_owned_value_eur"] = "2100"
    c.post("/api/finary/sync")
    assert by_name(c)["Mon livret"]["balance"] == 2100 and "Livret A" not in by_name(c)


def test_banque_reconnectee_dans_finary(tmp_path):
    """Finary donne alors de nouveaux identifiants aux mêmes comptes : aucun ne doit apparaître deux fois."""
    c = app(tmp_path)
    c.fake.d["accounts"]["data"].append(acc("l2", "LDDS", "saving", 700))
    connect(c)
    was = by_name(c)
    c.put(f"/api/accounts/{was['Compte de chèques']['id']}", json={"name": "Mon compte"})
    c.delete(f"/api/accounts/{was['Prêt']['id']}")                                                                 # retiré ici : il ne revient pas
    total = c.get("/api/wealth").json()["total"]
    d = c.fake.d
    for a in d["accounts"]["data"]:
        if a["id"] not in ("m1", "p1"):
            a["id"] += "bis"
    for k in ("holdings", "tx"):
        d[k] = {i + "bis": v for i, v in d[k].items()}
    c.post("/api/finary/sync")
    now = by_name(c)
    assert sorted(now) == ["LDDS", "Livret A", "Maison", "Moi", "Mon compte", "PEA"] and c.get("/api/wealth").json()["total"] == total
    assert {n: a["id"] for n, a in now.items()} == {{"Compte de chèques": "Mon compte"}.get(n, n): a["id"] for n, a in was.items() if n != "Prêt"}
    st = c.get("/api/finary").json()
    assert st["same"] == [] and [x["name"] for x in st["off"]] == ["Prêt"]
    c.fake.d["accounts"]["data"][2]["attributes"]["total_owned_value_eur"] = "2100"
    c.post("/api/finary/sync")
    assert by_name(c)["Livret A"]["balance"] == 2100 and len(by_name(c)) == 6


def test_compte_crypto_vide_de_finary(tmp_path):
    c = app(tmp_path)
    c.fake.d["accounts"]["data"].append(acc("w1", "Finary Crypto", "crypto", 0, None))
    connect(c)
    assert "Finary Crypto" not in by_name(c) and "Finary Crypto" not in [x["name"] for x in c.get("/api/finary").json()["off"]]
    c.fake.d["accounts"]["data"][-1]["attributes"]["total_owned_value_eur"] = "25"
    c.post("/api/finary/sync")
    assert by_name(c)["Finary Crypto"]["balance"] == 25


def test_passe_sans_double_compte(tmp_path):
    """Avant Finanza : la courbe de Finary, plus les comptes que Finary ne connaît pas."""
    c = app(tmp_path)
    c.post("/api/accounts", json={"name": "Voiture", "type": "autre", "balance": 500, "date": "2026-05-01"})
    c.post("/api/accounts", json={"name": "Ancien", "type": "autre", "balance": 10, "date": "2025-05-01"})
    connect(c)
    s = c.get("/api/wealth").json()
    assert [(x["date"], x["value"]) for x in s["series"][:-1]] == [("2025-05-01", 10), ("2026-01-01", 1010), ("2026-05-01", 1510), ("2026-06-01", 3610), ("2026-06-02", 3710)]
    assert s["series"][-1]["value"] == s["total"]


# --- Interactive Brokers --------------------------------------------------------------------------------------------
def flex(pos="", cash='<CashReportCurrency currency="BASE_SUMMARY" endingCash="60"/><CashReportCurrency currency="EUR" endingCash="50" levelOfDetail="Currency"/><CashReportCurrency currency="USD" endingCash="12.5" levelOfDetail="Currency"/>',
         trades="", tx="", start="20251224"):
    return f"""<FlexQueryResponse queryName="finanza" type="AF"><FlexStatements count="1"><FlexStatement accountId="U0000001" fromDate="{start}" toDate="20261223">
<AccountInformation accountId="U0000001" currency="EUR"/><CashReport>{cash}</CashReport><OpenPositions>{pos}</OpenPositions><Trades>{trades}</Trades>{tx}</FlexStatement></FlexStatements></FlexQueryResponse>""".encode()


APPLE = '<OpenPosition symbol="AAPL" description="APPLE INC" isin="US0378331005" conid="1" listingExchange="NASDAQ" currency="USD" assetCategory="STK" position="2.5" positionValue="250" costBasisPrice="80" levelOfDetail="SUMMARY"/>'
AIR = '<OpenPosition symbol="AI" description="AIR LIQUIDE" isin="FR0000120073" conid="2" listingExchange="SBF" currency="EUR" assetCategory="STK" position="1" positionValue="100" costBasisPrice="90" levelOfDetail="SUMMARY"/>'
BUY = '<Trade tradeID="1" symbol="AAPL" isin="US0378331005" listingExchange="NASDAQ" currency="USD" assetCategory="STK" tradeDate="20260105" quantity="2.5" tradePrice="80" ibCommission="-1" fxRateToBase="0.9" levelOfDetail="{}"/>'
DIV = '<CashTransactions><CashTransaction type="Dividends" transactionID="5" symbol="AAPL" currency="USD" amount="3" fxRateToBase="0.9" settleDate="20260210"/><CashTransaction type="Deposits/Withdrawals" transactionID="6" currency="EUR" amount="400" dateTime="20260102;120000"/><CashTransaction type="Other Fees" transactionID="7" currency="EUR" amount="-1" dateTime="20260102"/></CashTransactions>'


def broker(*docs, wait=1):
    left, asked = list(docs), []

    def http(url):
        asked.append(url)
        if "SendRequest" in url:
            if "t=1111111111" not in url:
                return b"<FlexStatementResponse><Status>Fail</Status><ErrorCode>1015</ErrorCode><ErrorMessage>Token is invalid.</ErrorMessage></FlexStatementResponse>"
            return b"<FlexStatementResponse><Status>Success</Status><ReferenceCode>77</ReferenceCode></FlexStatementResponse>"
        if len([u for u in asked if "GetStatement" in u]) <= wait:
            return b"<FlexStatementResponse><Status>Warn</Status><ErrorCode>1019</ErrorCode></FlexStatementResponse>"
        return left.pop(0) if len(left) > 1 else left[0]
    http.asked = asked
    return http


def ibapp(tmp_path, http):
    c = app(tmp_path)
    c.app.state.ibkr.http, c.app.state.ibkr.sleep = http, lambda s: None
    return c


def test_courtier(tmp_path):
    c = ibapp(tmp_path, broker(flex(APPLE + AIR + APPLE, trades=BUY.format("EXECUTION") + BUY.format("ORDER"), tx=DIV)))
    assert c.put("/api/ibkr", json={"token": "abc", "query": "1"}).status_code == 422
    r = c.put("/api/ibkr", json={"token": "2222222222", "query": "123456"})
    assert r.status_code == 502 and "Jeton refusé" in r.json()["detail"] and not c.get("/api/ibkr").json()["on"]
    s = c.put("/api/ibkr", json={"token": " 1111111111 ", "query": "123456"}).json()
    assert s["on"] and s["trades"] == 1 and s["since"] == "2025-12-24"
    a = by_name(c)["Compte-titres"]
    assert a["institution"] == "Interactive Brokers" and [p["symbol"] for p in a["positions"]] == ["AAPL", "AI.PA"]     # une ligne donnée deux fois n'est comptée qu'une
    assert a["cash"] == {"EUR": 50, "USD": 12.5} and a["balance"] == 2.5 * 100 / 1.25 + 100 + 50 + 10
    ops = c.app.state.ibkr.ops()
    assert [t["type"] for t in ops["cash_tx"]] == ["versement", "dividende"] and ops["trades"][0]["fx"] == .9
    assert "1111111111" not in json.dumps(c.get("/api/export").json())
    n = len(c.app.state.ibkr.http.asked)
    c.app.state.ibkr.sync()
    assert len(c.app.state.ibkr.http.asked) == n                                                                      # un relevé par jour


def test_releve_importe_et_historique(tmp_path):
    c = ibapp(tmp_path, None)
    put = lambda raw: c.post("/api/ibkr/file", json={"data": base64.b64encode(raw).decode()})                               # noqa: E731
    assert put(b"<x/>").status_code == 422 and put(b"<!DOCTYPE a [<!ENTITY b 'c'>]><FlexQueryResponse/>").status_code == 502
    assert put(flex(APPLE, trades=BUY.format("EXECUTION"))).status_code == 200
    # l'année suivante, le relevé ne remonte plus aussi loin : les opérations déjà lues restent ; tout est vendu
    assert put(flex("", start="20260601")).status_code == 200
    s = c.get("/api/ibkr").json()
    assert s["trades"] == 1 and s["since"] == "2025-12-24" and c.app.state.ibkr.ops()["cash_tx"] is None
    a = by_name(c)["Compte-titres"]
    assert a["balance"] == 60 and "positions" not in a


def test_courtier_prend_la_suite_de_finary(tmp_path):
    c = ibapp(tmp_path, broker(flex(APPLE)))
    connect(c)
    was = by_name(c)["Moi"]
    c.put("/api/ibkr", json={"token": "1111111111", "query": "123456"})
    now = by_name(c)["Moi"]
    assert now["id"] == was["id"] and now["feed"]["id"] == "ibkr" and now["balance"] == 260 and "Compte-titres" not in by_name(c)
    c.post("/api/finary/sync")
    assert by_name(c)["Moi"]["balance"] == 260 and len(by_name(c)) == 6


@pytest.mark.parametrize("sym,cur,isin,want", [("FEX", "EUR", "FR0000000001", "FEX.PA"), ("AAPL", "USD", "US0378331005", "AAPL"), ("AAPL", "EUR", "US0378331005", ""),
                                               ("FIR", "EUR", "IE0000000002", ""), ("NESN", "CHF", "CH0038863350", "NESN.SW"), ("", "EUR", "FR0000000001", "")])
def test_code_de_cotation(sym, cur, isin, want):
    assert fi.yahoo_of(isin, sym, cur) == want


def test_codes_du_courtier():
    assert (ib.code("AI", "SBF"), ib.code("BRK B", "NYSE"), ib.code("SAP", "IBIS")) == ("AI.PA", "BRK-B", "SAP.DE")
