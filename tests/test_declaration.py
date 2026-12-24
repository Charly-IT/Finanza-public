"""Déclaration : prix de revient selon le pays, ventes, dividendes, cases et formulaires. Opérations inventées, sans réseau."""
import datetime as dt

import pytest
from fastapi.testclient import TestClient

from finanza import pays
from finanza.api import create_app
from finanza.declaration import disposals, gain_tax
from tests.test_sources import fake

Y = dt.date.today().year


@pytest.fixture
def app(tmp_path):
    a = create_app(str(tmp_path / "f.db"), lock=False, defaults=False)
    a.state.sources.get = fake
    return a


def _op(i, day, side, qty, price, **k):
    return {"id": str(i), "account": "U1", "date": day, "symbol": k.pop("sym", "AAA"), "isin": k.pop("isin", "US0000000001"), "name": k.pop("name", "Alpha"), "side": side, "qty": qty, "price": price,
            "cur": k.pop("cur", "USD"), "fees": k.pop("fees", 0), "fees_cur": k.pop("fees_cur", "USD"), "fx": k.pop("fx", 0.5), "base": k.pop("base", "EUR")}


def _ops(app, trades, cash=None):
    app.state.alerts.db.kv_set("ibkr_ops", {"trades": {t["id"]: t for t in trades}, **({"cash_tx": {c["id"]: c for c in cash}} if cash is not None else {}), "from": f"{Y - 1}-01-02"})


def _cash(i, day, typ, amount, isin="US0000000001"):
    return {"id": str(i), "account": "U1", "date": day, "type": typ, "symbol": "AAA", "isin": isin, "amount": amount, "cur": "USD", "fx": 0.5, "base": "EUR"}


def test_methodes():
    t = [{"date": f"2026-01-0{i}", "key": "A", "name": "A", "isin": "", "side": s, "qty": q, "amount": a} for i, (s, q, a) in enumerate([("achat", 10, 100), ("achat", 10, 200), ("vente", 10, 300), ("vente", 12, 360)], 1)]
    cost = lambda m: [(round(x["cost"], 2), x["missing"]) for x in disposals(t, m)]  # noqa: E731
    assert cost("moyen") == [(150, 0), (150, 2)] and cost("fifo") == [(100, 0), (200, 2)] and cost("lifo") == [(200, 0), (100, 2)]
    assert gain_tax({"rate": 10, "allow": 100}, 300) == 20 and gain_tax({"rate": 19, "brackets": [[100, 10], [None, 20]]}, 300) == 50 and gain_tax({"rate": 5, "early": [5, 30]}, 100, 2) == 30
    assert gain_tax({"rate": 30}, -50) == 0


def test_declaration_francaise(app):
    w = TestClient(app)
    w.post("/api/accounts", json={"name": "Compte-titres", "type": "bourse", "institution": "Interactive Brokers", "balance": 900})
    w.post("/api/accounts", json={"name": "Mes cryptos", "type": "crypto", "institution": "Kraken", "balance": 10})
    w.post("/api/accounts", json={"name": "Ledger", "type": "crypto", "balance": 10})
    _ops(app, [_op(1, f"{Y - 1}-03-02", "achat", 10, 20, fees=2), _op(2, f"{Y - 1}-06-02", "achat", 10, 40, fees=2, fees_cur="EUR"),
               _op(9, f"{Y}-01-02", "vente", 2, 50, fees=1), _op(10, f"{Y}-01-02", "vente", 3, 50), _op(11, f"{Y}-01-02", "vente", 5, 10, sym="BBB", isin="DE0000000002", name="Beta")],
         [_cash(1, f"{Y}-01-02", "dividende", 40), _cash(2, f"{Y}-01-02", "retenue", -6), _cash(3, f"{Y}-01-02", "interet", 2), _cash(4, f"{Y - 1}-05-05", "dividende", 8)])
    r = w.get("/api/impots/declaration").json()
    # 10 titres à 101 € et 10 à 202 € (la commission en euros n'est pas convertie) : 15,15 € l'un ; cinq vendus le même jour
    a, b = next(x for x in r["sales"] if x["name"] == "Alpha"), next(x for x in r["sales"] if x["name"] == "Beta")
    assert (a["qty"], a["proceeds"], a["cost"], a["gain"], a["missing"]) == (5, 124.5, 75.75, 48.75, 0) and (b["missing"], b["cost"], b["gain"]) == (5, 0, 25)
    assert (r["net"], r["tax"], r["method"], r["years"]) == (73.75, round(73.75 * .314, 2), "moyen", [Y, Y - 1])
    assert r["dividends"] == {"gross": 20, "withheld": 3, "interest": 1, "by": [{"code": "US", "gross": 20, "withheld": 3}], "hand": []}
    assert {x["box"]: x["amount"] for x in r["boxes"]} == {"3VG": 73.75, "2DC": 20, "8VL": 3, "2TR": 1, "8UU": None}
    assert [x["form"] for x in r["forms"]] == ["3916-bis", "2074", "2047"] and "Kraken" in r["forms"][0]["note"] and "Ledger" not in r["forms"][0]["note"]
    # l'achat manquant se complète à la main, et les pertes passées se déduisent
    assert w.put("/api/impots", json={"cost": {"id": b["id"], "amount": "65"}}).status_code == 200 and w.put("/api/impots", json={"losses": 5}).status_code == 200
    r = w.get("/api/impots/declaration").json()
    assert (r["net"], r["used"], r["taxable"], r["losses"]) == (8.75, 5, 3.75, 40) and any(x["form"] == "2074-CMV" for x in r["forms"])
    w.put("/api/impots", json={"cost": {"id": b["id"], "amount": "100"}})
    r = w.get("/api/impots/declaration").json()
    assert next(x for x in r["boxes"] if x["box"] == "3VH")["amount"] == 26.25 and r["tax"] == 0
    assert w.put("/api/impots", json={"cost": {"id": "n'importe quoi", "amount": 1}}).status_code == 422 and w.put("/api/impots", json={"losses": -4}).status_code == 422
    # le calendrier de l'an prochain rappelle les formulaires, compte par compte
    keys = {x["key"].split(":")[1]: x for x in w.get("/api/impots").json()["items"] if x["key"].startswith(f"{Y + 1}:")}
    assert {"fr-3916t", "fr-2074", "fr-3916", "fr-2086"} <= set(keys) and "Interactive Brokers" in keys["fr-3916t"]["note"]


def test_lignes_a_la_main(app):
    w, today = TestClient(app), dt.date.today().isoformat()
    r = w.get("/api/impots/declaration").json()
    assert not r["broker"] and r["sales"] == [] and r["boxes"] == []
    for bad in ({"name": "", "date": today, "amount": 5, "cost": 1}, {"name": "A", "date": today, "amount": 5}, {"name": "A", "date": f"{Y + 1}-02-02", "amount": 5, "cost": 1}, {"name": "A", "date": "hier", "amount": 5, "cost": 1}):
        assert w.post("/api/impots/lignes", json=bad).status_code == 422
    r = w.post("/api/impots/lignes", json={"name": "Alpha", "date": today, "amount": "120,50", "cost": "100"}).json()
    assert (r["net"], r["sales"][0]["hand"]) == (20.5, True)
    r = w.post("/api/impots/lignes", json={"kind": "dividende", "name": "Alpha", "date": today, "amount": 10, "cost": 1.5}).json()
    assert r["dividends"]["withheld"] == 1.5 and r["dividends"]["hand"][0]["name"] == "Alpha"
    r = w.delete(f"/api/impots/lignes/{r['sales'][0]['id']}?annee={Y}").json()
    assert r["sales"] == [] and r["dividends"]["gross"] == 10 and w.delete("/api/impots/lignes/v0").status_code == 404


def test_autres_pays(app, monkeypatch):
    w = TestClient(app)
    _ops(app, [_op(1, "2024-05-02", "achat", 10, 10, cur="GBP", fx=1.0, base="GBP", fees_cur="GBP"), _op(2, "2024-06-03", "achat", 10, 30, cur="GBP", fx=1.0, base="GBP", fees_cur="GBP"),
               _op(3, "2025-04-04", "vente", 10, 50, cur="GBP", fx=1.0, base="GBP", fees_cur="GBP"), _op(4, "2025-04-07", "vente", 5, 50, cur="GBP", fx=1.0, base="GBP", fees_cur="GBP")], [])
    w.put("/api/profile", json={"country": "GB"})
    r = w.get("/api/impots/declaration?annee=2024").json()                                          # l'année fiscale britannique finit le 5 avril
    assert [x["date"] for x in r["sales"]] == ["2025-04-04"] and r["net"] == 300 and r["tax"] == 0 and 2025 in r["years"] and r["boxes"] == []
    w.put("/api/profile", json={"country": "ES"})
    # compte tenu en livres : converti en euros au cours de chaque jour ; premier acheté, premier vendu
    monkeypatch.setattr(app.state.sources, "rate_on", lambda day, frm, to: 1.2 if day < "2025" else 1.1)
    r = w.get("/api/impots/declaration?annee=2025").json()
    assert (r["sales"][-1]["cost"], r["net"], r["tax"]) == (120, round(550 - 120 + 275 - 180, 2), round(525 * .19, 2))
    w.put("/api/profile", json={"country": "CH"})
    r = w.get("/api/impots/declaration?annee=2025").json()
    assert r["method"] == "none" and r["tax"] is None and r["note"].startswith("Les plus-values privées")
    assert {k: v["gains"]["method"] for k, v in pays.rules()["countries"].items()}["IT"] == "lifo"


def test_cours_du_jour_introuvable(app, monkeypatch):
    from finanza.sources import SourceError
    def down(*a):
        raise SourceError("en panne")
    monkeypatch.setattr(app.state.sources, "rate_on", down)
    _ops(app, [_op(1, f"{Y}-01-02", "achat", 1, 10, base="USD", fx=1.0)], None)
    r = TestClient(app).get("/api/impots/declaration").json()
    assert [x["name"] for x in r["gaps"]] == ["Alpha"] and any("Cash Transactions" in n for n in r["notes"])


def test_anciennete_et_lignes_pour_le_pea(app):
    w, db, today = TestClient(app), app.state.alerts.db, dt.date.today()
    p = w.post("/api/accounts", json={"name": "Mon PEA", "type": "bourse", "balance": 1000}).json()
    base = {x["id"]: x["net"] for x in w.get("/api/impots/enveloppes?ans=2&taux=5").json()["rows"]}
    assert w.put(f"/api/accounts/{p['id']}", json={"opened": (today + dt.timedelta(days=3)).isoformat()}).status_code == 422
    opened = today.replace(year=today.year - 4, day=1)
    assert w.put(f"/api/accounts/{p['id']}", json={"opened": opened.isoformat()}).json()["opened"] == opened.isoformat()
    r = w.get("/api/impots/enveloppes?ans=2&taux=5").json()
    assert r["aged"] and next(x["net"] for x in r["rows"] if x["id"] == "pea") > base["pea"] and r["movable"] == []
    x = next(i for i in w.get("/api/impots").json()["items"] if i["key"].endswith(f"pea-{p['id']}"))
    assert x["text"] == "Mon PEA : 5 ans" and x["date"] == opened.replace(year=opened.year + 5).isoformat()
    w.post("/api/accounts", json={"name": "CTO", "type": "bourse", "balance": 1000})
    accs = db.kv_get("accounts")
    accs[1]["auto"] = {"at": 0, "lines": [{"kind": "bourse", "symbol": "A", "name": "Alpha SA", "isin": "FR0000000001", "qty": 1, "value": 100, "gain": 10}, {"kind": "bourse", "symbol": "B", "name": "Beta UCITS ETF", "isin": "IE0000000002", "qty": 1, "value": 50},
                                       {"kind": "bourse", "symbol": "C", "name": "Gamma Inc", "isin": "US0000000003", "qty": 1, "value": 70}]}
    db.kv_set("accounts", accs)
    assert w.get("/api/impots/enveloppes").json()["movable"] == [{"name": "Alpha SA", "account": "CTO", "value": 100, "gain": 10, "tax": 3.14}]
    assert w.put(f"/api/accounts/{p['id']}", json={"opened": ""}).json().get("opened") is None
