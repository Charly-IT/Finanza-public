"""Expatriation : salaire net (pourcentages ou barème), dépenses sur place, somme à avoir et épargne prévue au départ."""
import datetime as dt

import pytest
from fastapi.testclient import TestClient

from finanza.api import create_app
from finanza.expat import income_tax, view
from finanza.prevues import idx, key
from tests.test_sources import fake

BASE = {"gross": 60000, "per": "an", "social": 10, "social_cap": None, "tax": 20, "scale": None, "rent": 1000, "upfront": 3, "costs": [{"name": "Courses", "amount": 500}], "setup": [{"name": "Voyage", "amount": 400}]}
SCALE = {"steps": [[50000, 2], [50000, 6], [None, 10]], "allow": 100000, "cap": 15}


def test_calculs():
    v = view(BASE)
    assert (v["gross_month"], v["social_month"], v["tax_month"], v["net"]) == (5000, 500, 1000, 3500)
    assert (v["spend"], v["save"], v["save_pct"], v["advance"], v["install"], v["least"], v["calm"]) == (1500, 2000, 57, 3000, 3400, 4900, 12400)
    assert view({**BASE, "gross": 5000, "per": "mois"})["net"] == 3500 and view({**BASE, "social_cap": 150})["social_month"] == 150
    assert view({**BASE, "gross": 0})["save"] is None                                                    # sans salaire : le budget seul
    assert income_tax(SCALE, 90000) == 0 and income_tax(SCALE, 240000) == 1000 + 3000 + 4000
    assert income_tax({"steps": [[None, 50]], "allow": 0, "cap": 15}, 100000) == 15000                    # plafonné à une part du revenu
    assert view({**BASE, "tax": None, "scale": SCALE, "gross": 20000, "per": "mois", "social": 0})["tax_month"] == round(8000 / 12, 2)


def test_destinations(tmp_path, monkeypatch):
    from finanza.sources import Sources
    monkeypatch.setattr(Sources, "cagr", lambda self, sym, years=10: 6.0)
    a = create_app(str(tmp_path / "f.db"), lock=False)
    a.state.sources.get = fake
    c, now = TestClient(a), dt.date.today().strftime("%Y-%m")
    s = c.get("/api/expatriation").json()
    assert s["items"] == [] and s["date"] is None and s["ready"] is None and s["best"] is None
    monkeypatch.setattr(Sources, "convert", lambda self, v, frm, to: v if frm == to else v / 2)          # 1 unité étrangère = 0,50 €
    r = c.post("/api/expatriation", json={**BASE, "name": "Ville A", "country": "CH", "currency": "CHF"})
    assert r.status_code == 200
    d = r.json()["items"][0]
    assert d["home"]["net"] == 1750 and d["home"]["calm"] == 6200 and "ready" not in d
    s = c.post("/api/expatriation", json={**BASE, "name": "Ville B", "currency": "EUR"}).json()
    assert s["best"] == {"name": "Ville B", "save": 2000}
    # l'épargne prévue au départ vient de la projection
    c.post("/api/accounts", json={"name": "Livret", "type": "livret", "balance": 7000})
    c.post("/api/accounts", json={"name": "Maison", "type": "immobilier", "balance": 90000})
    c.put("/api/projection", json={"rates": {"livret": 0}, "accounts": {}})
    s = c.put("/api/expatriation", json={"date": key(idx(now) + 14)}).json()
    assert (s["months"], s["ready"]) == (14, 7000)                                                       # une maison ne se dépense pas sur place
    by = {x["name"]: x["ready"] for x in s["items"]}
    assert by["Ville A"]["ok"] and by["Ville A"]["pct"] == 100 and by["Ville B"] == {"ok": False, "missing": 5400, "pct": 56}
    s = c.put(f"/api/expatriation/{d['id']}", json={"rent": 2000, "tax": ""}).json()
    x = next(i for i in s["items"] if i["id"] == d["id"])
    assert x["spend"] == 2500 and x["advance"] == 6000 and x["tax_month"] == 0 and x["name"] == "Ville A"
    assert c.put("/api/expatriation", json={"date": "2020-01"}).status_code == 422
    assert c.delete(f"/api/expatriation/{d['id']}").json()["best"] is None and c.delete("/api/expatriation/zz").status_code == 404


@pytest.mark.parametrize("bad", [{"name": ""}, {"currency": "franc"}, {"country": "Suisse"}, {"rent": -5}, {"social": 90}, {"costs": [{"name": "x", "amount": -1}]}])
def test_refus(tmp_path, bad):
    c = TestClient(create_app(str(tmp_path / "f.db"), lock=False, defaults=False))
    assert c.post("/api/expatriation", json={"name": "Ville", **bad}).status_code == 422
