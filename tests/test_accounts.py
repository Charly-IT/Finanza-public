"""Comptes, soldes, patrimoine, cartes des pages."""
import datetime as dt

from fastapi.testclient import TestClient

from finanza.api import create_app


def _c(tmp_path):
    return TestClient(create_app(tmp_path / "f.db", lock=False))


def _d(days):
    return (dt.date.today() - dt.timedelta(days=days)).isoformat()


def test_comptes_et_patrimoine(tmp_path):
    c = _c(tmp_path)
    assert c.get("/api/accounts").json() == []
    a = c.post("/api/accounts", json={"name": "Compte joint", "type": "courant", "balance": "1 200,50"}).json()
    assert a["balance"] == 1200.5 and a["group"] == "liquidites" and not a["stale"]
    l = c.post("/api/accounts", json={"name": "Livret A", "type": "livret"}).json()
    assert l["balance"] is None and l["stale"]
    c.post(f"/api/accounts/{l['id']}/balance", json={"amount": 5000, "date": _d(60)})
    c.post(f"/api/accounts/{l['id']}/balance", json={"amount": 5300, "date": _d(1)})
    e = c.post("/api/accounts", json={"name": "Prêt auto", "type": "emprunt", "balance": 3000}).json()
    w = c.get("/api/wealth").json()
    assert w["total"] == 1200.5 + 5300 - 3000 and w["debts"] == 3000
    assert {g["id"] for g in w["groups"]} == {"liquidites", "epargne", "dettes"}
    assert w["series"][0] == {"date": _d(60), "value": 5000}
    assert w["change_30d"] == 300                    # le compte joint et le prêt viennent d'être ajoutés : ce ne sont ni un gain ni une perte
    h = c.get(f"/api/accounts/{l['id']}").json()
    assert [x["amount"] for x in h["history"]] == [5300, 5000] and h["change_30d"] == 300
    c.delete(f"/api/accounts/{l['id']}/balance/{_d(1)}")
    assert c.get(f"/api/accounts/{l['id']}").json()["balance"] == 5000
    c.put(f"/api/accounts/{e['id']}", json={"archived": True})
    assert len(c.get("/api/accounts").json()) == 2 and len(c.get("/api/accounts?archived=true").json()) == 3
    assert len(c.delete(f"/api/accounts/{a['id']}").json()) == 1


def test_erreurs(tmp_path):
    c = _c(tmp_path)
    assert c.post("/api/accounts", json={"name": "", "type": "courant"}).status_code == 422
    assert c.post("/api/accounts", json={"name": "X", "type": "inconnu"}).status_code == 422
    a = c.post("/api/accounts", json={"name": "X", "type": "courant"}).json()
    futur = (dt.date.today() + dt.timedelta(days=2)).isoformat()
    assert c.post(f"/api/accounts/{a['id']}/balance", json={"amount": 1, "date": futur}).status_code == 422
    assert c.post(f"/api/accounts/{a['id']}/balance", json={"amount": "abc"}).status_code == 422
    assert c.post("/api/accounts/nope/balance", json={"amount": 1}).status_code == 404
    assert c.post("/api/accounts", json={"name": "<b>Ok</b>", "type": "courant"}).json()["name"] == "bOk/b"


def test_cartes(tmp_path):
    c = _c(tmp_path)
    pid = c.post("/api/pages", json={"name": "Vide", "icon": "grid"}).json()["id"]
    assert c.post(f"/api/cards/{pid}", json={"type": "patrimoine"}).status_code == 200
    k = c.post(f"/api/cards/{pid}", json={"type": "comptes"}).json()
    assert [x["type"] for x in k] == ["patrimoine", "comptes"]
    assert c.post(f"/api/cards/{pid}", json={"type": "inconnue"}).status_code == 422
    assert c.post("/api/cards/pasdepage", json={"type": "patrimoine"}).status_code == 404
    assert len(c.delete(f"/api/cards/{pid}/{k[0]['id']}").json()) == 1
    p2 = c.post("/api/pages", json={"name": "Autre", "icon": "grid"}).json()
    p2id = p2[-1]["id"] if isinstance(p2, list) else p2["id"]
    c.post(f"/api/cards/{p2id}", json={"type": "evolution"})
    c.delete(f"/api/pages/{p2id}")
    assert c.get(f"/api/cards/{p2id}").json() == []


def test_mise_en_route_nouvelles_etapes(tmp_path):
    c = _c(tmp_path)
    for sid in ("profil", "securite", "finanza", "comptes", "auto"):
        o = c.post(f"/api/onboarding/{sid}", json={"action": "done"}).json()
    assert o["finished"] and o["total"] == 5
    pid = c.get("/api/pages").json()[0]["id"]
    c2 = _c(tmp_path / "b") if False else c
    o = c2.post("/api/onboarding/comptes", json={"action": "undo"}).json()
    assert not o["finished"] and o["finished_at"] is None
    c.post("/api/accounts", json={"name": "Courant", "type": "courant"})
    o = c.get("/api/onboarding").json()
    assert o["finished"] and next(s for s in o["steps"] if s["id"] == "comptes")["auto"]
    assert pid


def test_un_compte_ajoute_n_est_pas_un_gain(tmp_path):
    c = _c(tmp_path)
    new = lambda name, typ, **pts: c.post("/api/accounts", json={"name": name, "type": typ}).json()["id"]               # noqa: E731
    put = lambda a, v, n: c.post(f"/api/accounts/{a}/balance", json={"amount": v, "date": _d(n)})                       # noqa: E731
    moves = lambda k="moves": c.get("/api/wealth").json()[k]                                                            # noqa: E731
    livret = new("Livret A", "livret")
    put(livret, 5000, 20)
    assert moves() == []
    put(livret, 5300, 0)
    assert moves() == [{"since": _d(20), "value": 300}]                 # rien d'hier : l'écart porte la date du solde précédent
    put(livret, 5290, 1)
    pea = new("PEA", "bourse")
    put(pea, 10000, 0)
    w = c.get("/api/wealth").json()
    assert w["total"] == 15300 and w["moves"] == [{"days": 1, "value": 10}]          # le PEA vient d'être ajouté : il ne compte pas
    assert w["moves_by"]["epargne"] == [{"days": 1, "value": 10}] and w["moves_by"]["placements"] == []
    put(pea, 9900, 35)
    put(livret, 4000, 400)
    assert moves() == [{"days": 1, "value": 110}, {"days": 30, "value": 1400}, {"days": 365, "value": 1400}][:2]        # deux fois le même écart : dit une fois


def test_ecart_d_un_placement_suivi_apres_un_trou(tmp_path):
    acc = create_app(tmp_path / "f.db", lock=False, background=False).state.finary.acc
    livret, pea, btc = (acc.add({"name": n, "type": t})["id"] for n, t in (("Livret A", "livret"), ("PEA", "bourse"), ("Bitcoin", "crypto")))
    for a, v, n in ((livret, 2000, 60), (pea, 900, 55), (pea, 1000, 0), (btc, 200, 0)):
        acc.set_balance(a, {"amount": v, "date": _d(n)})
    acc.feed(pea, [{"kind": "bourse", "symbol": "CW8.PA", "qty": 2}], {})
    acc.set_balance(livret, {"amount": 2000, "date": _d(1)})
    w = acc.wealth()
    assert w["moves"] == [] and w["moves_by"]["placements"] == []          # le PEA n'a rien noté depuis 55 jours : ses 100 € ne datent pas d'hier
    # le passé donné par un service pour l'ensemble de ses comptes : l'écart se lit dessus, sans le bitcoin qu'il ne connaît pas
    acc.set_past({_d(300): 1000.0, _d(31): 2700.0, _d(1): 2985.0}, [livret, pea])
    w = acc.wealth()
    assert w["total"] == 3200 and w["moves"] == [{"days": 1, "value": 15}, {"days": 30, "value": 300}] and w["change_30d"] == 300
    assert acc.since(_d(7)) == 300
