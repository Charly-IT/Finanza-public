"""1.11 : plan du mois, impôts, fiches de paye, veille, IA locale, achats réguliers, téléphone, synchronisation. Tout sans réseau."""
import base64
import datetime as dt
import io
import json

import pytest
from fastapi.testclient import TestClient

from finanza import impots, paie, pays, veille
from finanza.api import create_app
from finanza.db import Database


def _client(p, name="t.db"):
    return TestClient(create_app(str(p / name), lock=False, defaults=False))


def _month(n):
    t = dt.date.today().replace(day=1)
    for _ in range(n):
        t = (t - dt.timedelta(days=1)).replace(day=1)
    return t


# --- plan du mois ---------------------------------------------------------------------------------
def test_plan_du_mois(tmp_path):
    c = _client(tmp_path)
    p = c.get("/api/plan").json()
    assert p["capacity"] is None and p["need"] == ["revenus", "dépenses"] and p["steps"] == []
    old = _month(2).isoformat()
    liv = c.post("/api/accounts", json={"name": "Livret A", "type": "livret", "balance": 500, "date": old}).json()
    pea = c.post("/api/accounts", json={"name": "PEA", "type": "bourse", "balance": 1000, "date": old}).json()
    for n in (1, 2):
        d = _month(n).replace(day=5).isoformat()
        c.post("/api/budget/tx", json={"date": d, "label": "PAIE", "amount": 2000})
        c.post("/api/budget/tx", json={"date": d, "label": "LOYER", "amount": -1500})
    p = c.get("/api/plan").json()
    assert p["income"] == 2000 and p["spent"] == 1500 and p["capacity"] == 500 and p["cushion_target"] == 4500
    assert [s["title"] for s in p["steps"]] == ["Virer vers Livret A"] and p["steps"][0]["amount"] == 500      # moins d'un mois devant soi
    assert not p["steps"][0]["done"]
    # le virement apparaît dans le solde : la ligne se coche seule, et le plan ne change pas
    c.post(f"/api/accounts/{liv['id']}/balance", json={"amount": 1000, "date": dt.date.today().isoformat()})
    p2 = c.get("/api/plan").json()
    assert p2["steps"][0]["done"] and p2["steps"][0]["auto"] and p2["steps"][0]["amount"] == 500 and p2["done"] == 500
    # coussin suffisant : le reste part sur le placement
    p3 = c.put("/api/plan", json={"cushion_months": 0, "amount": 300}).json()
    assert [(s["account"], s["amount"]) for s in p3["steps"]] == [(pea["id"], 300)]
    assert c.put(f"/api/plan/{p3['steps'][0]['id']}", json={"done": True}).json()["done"] == 300
    assert c.put("/api/plan", json={"amount": -1}).status_code == 422


def test_plan_plafond_livret(tmp_path):
    c = _client(tmp_path)
    old = _month(2).isoformat()
    c.post("/api/accounts", json={"name": "Livret A", "type": "livret", "balance": 22950, "date": old})
    c.post("/api/accounts", json={"name": "LDDS", "type": "livret", "balance": 100, "date": old})
    d = _month(1).replace(day=5).isoformat()
    c.post("/api/budget/tx", json={"date": d, "label": "PAIE", "amount": 30000})
    c.post("/api/budget/tx", json={"date": d, "label": "LOYER", "amount": -20000})
    p = c.get("/api/plan").json()
    assert p["steps"][0]["title"] == "Virer vers LDDS" and "plafond" in p["warnings"][0]


# --- impôts -------------------------------------------------------------------------------------------
def test_regles_valides_pour_chaque_pays(tmp_path):
    pays.validate(pays._BUNDLED)
    c = _client(tmp_path)
    for code in pays._BUNDLED["countries"]:
        c.put("/api/profile", json={"country": code})
        cal = c.get("/api/impots").json()
        assert cal["items"] and cal["next"], code
        assert all(-20 <= x["days"] <= 400 for x in cal["items"])
        cmp_ = c.get("/api/impots/enveloppes?depart=1000&mois=100&ans=12&taux=6").json()
        assert cmp_["rows"] and all(r["net"] <= r["gross"] + 0.01 for r in cmp_["rows"] if not r["info"]), code
    with pytest.raises(ValueError):
        pays.validate({"version": "2030-01-01", "countries": {"FR": {"calendar": [{"id": "x", "md": "02-30", "text": "x"}]}}})


def test_calendrier_francais(tmp_path):
    assert impots.zone_fr("13") == 1 and impots.zone_fr("2A") == 2 and impots.zone_fr("75") == 3 and impots.zone_fr("974") == 3 and impots.zone_fr("99") is None
    d = impots._shift(dt.date(2026, 5, 21), 2027)
    assert d.weekday() == 3 and d == dt.date(2027, 5, 20)
    c = _client(tmp_path)
    assert c.put("/api/impots", json={"dep": "00"}).status_code == 422
    cal = c.put("/api/impots", json={"dep": "13"}).json()
    lim = next(x for x in cal["items"] if x["key"].endswith("fr-limit"))
    assert lim["note"] == "Zone 1." and not any("3916" in x["key"] for x in cal["items"])
    c.post("/api/accounts", json={"name": "BTC", "type": "crypto", "balance": 10})
    assert any("3916" in x["key"] for x in c.get("/api/impots").json()["items"])
    cal = c.put("/api/impots", json={"key": lim["key"], "done": True}).json()
    assert next(x for x in cal["items"] if x["key"] == lim["key"])["done"]
    cal = c.put("/api/impots", json={"add": {"date": (dt.date.today() + dt.timedelta(days=3)).isoformat(), "text": "Payer <b>"}}).json()
    mine = next(x for x in cal["items"] if x["custom"])
    assert mine["text"] == "Payer b" and mine["days"] == 3
    assert not any(x["custom"] for x in c.put("/api/impots", json={"remove": mine["key"]}).json()["items"])


def test_enveloppes():
    pea = {"rate": 18.6, "early": [5, 31.4], "cap": 150000}
    r = impots.after_tax(pea, 1000, 0, 10, 7)
    assert abs(r["gross"] - 1000 * 1.07 ** 10) < 0.1 and abs(r["tax"] - (r["gross"] - 1000) * 0.186) < 0.02
    assert abs(impots.after_tax(pea, 1000, 0, 4, 7)["tax"] - (1000 * 1.07 ** 4 - 1000) * 0.314) < 0.02
    assert impots.after_tax(pea, 200000, 0, 1, 0) == {"paid": 150000, "gross": 150000, "tax": 0, "net": 150000, "capped": True}
    es = {"rate": 19, "brackets": [[6000, 19], [50000, 21], [None, 23]]}
    assert impots.after_tax(es, 10000, 0, 1, 100)["tax"] == pytest.approx(6000 * .19 + 4000 * .21, abs=0.1)
    assert impots.after_tax(pea, 1000, 0, 10, -5)["tax"] == 0                    # une perte n'est pas imposée


# --- fiches de paye --------------------------------------------------------------------------------------
SLIPS = [
    ("""BULLETIN DE PAIE   Période du 01/11/2026 au 30/11/2026
Salaire de base 151,67 13,1900 2 000,55
Salaire brut                                2 100,55
Montant net social                          1 650,20
Net à payer avant impôt sur le revenu       1 640,10
Impôt sur le revenu prélevé à la source  1 700,00  3,50 %   59,50
Net payé                                    1 580,60""", "2026-11", 2100.55, 1580.60, 59.50),
    ("""Entgeltabrechnung  Oktober 2026
Gesamt-Brutto            3.500,00
Lohnsteuer      3.500,00   420,33
Netto-Verdienst          2.310,45
Auszahlungsbetrag        2.310,45""", "2026-10", 3500.00, 2310.45, 420.33),
    ("""Pay statement   Pay period 09/01/2026 to 09/30/2026  September 2026
Gross pay      5,250.00    47,250.00
Federal withholding   610.10
Net pay        4,010.25    36,092.25""", "2026-09", 5250.00, 4010.25, 610.10),
    ("""NÓMINA  Periodo: Octubre 2026
Total devengado  2.150,00
Retención I.R.P.F. 12,00 %  258,00
Líquido total a percibir  1.755,30""", "2026-10", 2150.00, 1755.30, 258.00),
    ("""BUSTA PAGA  Novembre 2026
Totale competenze  2.480,00
Netto del mese  1.790,00""", "2026-11", 2480.00, 1790.00, None),
    ("""RECIBO DE VENCIMENTO  Novembro 2026
Total ilíquido  1.500,00
Retenção IRS  120,00
Líquido a receber  1.215,00""", "2026-11", 1500.00, 1215.00, 120.00),
    ("""LOONSTROOK  november 2026
Bruto loon  3.000,00
Loonheffing  540,00
Netto te betalen  2.350,00""", "2026-11", 3000.00, 2350.00, 540.00),
    ("""Décompte de salaire  novembre 2026
Salaire brut  6'200.00
Salaire net  5'310.45""", "2026-11", 6200.00, 5310.45, None),
]


@pytest.mark.parametrize("text,month,gross,paid,tax", SLIPS)
def test_lecture_fiche_de_paye(text, month, gross, paid, tax):
    r = paie.parse([text])
    assert (r["month"], r["gross"], r["paid"], r["tax"]) == (month, gross, paid, tax)


def _pdf(text):
    """Petit PDF valide avec du vrai texte."""
    lines = "".join(f"({ln.encode('latin-1', 'replace').decode('latin-1')}) Tj T*\n" for ln in text.replace("(", "").replace(")", "").splitlines())
    body = f"BT /F1 10 Tf 12 TL 40 800 Td\n{lines}ET".encode("latin-1")
    objs = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
            b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
            b"<</Length %d>>stream\n" % len(body) + body + b"\nendstream", b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>"]
    out, off = io.BytesIO(b"%PDF-1.4\n"), []
    out.seek(0, 2)
    for i, o in enumerate(objs, 1):
        off.append(out.tell())
        out.write(b"%d 0 obj" % i + o + b"endobj\n")
    x = out.tell()
    out.write(b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % o for o in off) + b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % x)
    return out.getvalue()


def test_fiches_api_et_dossier(tmp_path):
    import os
    import time
    c = _client(tmp_path)
    raw = _pdf(SLIPS[0][0])
    got = c.post("/api/paie/lire", json={"data": base64.b64encode(raw).decode()}).json()
    assert got["paid"] == 1580.60 and got["month"] == "2026-11"
    assert c.get("/api/paie").json()["slips"] == []                                 # lire n'enregistre rien
    st = c.post("/api/paie", json=got).json()
    assert st["last"]["paid"] == 1580.60 and c.post("/api/paie", json=got).status_code == 422
    assert st["slips"][0]["pdf"] is False and c.get(f"/api/paie/{st['slips'][0]['id']}/pdf").status_code == 404      # saisie à la main
    assert c.get("/api/plan").json()["income"] == 1580.60                              # le plan s'en sert
    assert c.post("/api/paie/lire", json={"data": base64.b64encode(_pdf("Facture d'électricité\nTotal à payer 80,00\nMerci de votre confiance, à bientôt")).decode()}).status_code == 422
    box = tmp_path / "recus"
    box.mkdir()
    for n, txt in (("a.pdf", SLIPS[1][0]), ("facture.pdf", "Facture numéro 12\nTotal 50,00 euros\nMerci de votre confiance et à bientôt")):
        (box / n).write_bytes(_pdf(txt))
        os.utime(box / n, (time.time() - 60,) * 2)
    st = c.put("/api/paie/dossier", json={"on": True, "folder": str(box)}).json()
    assert len(st["slips"]) == 2 and any(s["auto"] and s["paid"] == 2310.45 for s in st["slips"])
    fid = next(s["id"] for s in st["slips"] if s["auto"])
    r = c.get(f"/api/paie/{fid}/pdf")
    assert r.content == (box / "a.pdf").read_bytes() and r.headers["content-type"] == "application/pdf"
    assert "frame-ancestors 'self'" in r.headers["content-security-policy"] and r.headers["x-frame-options"] == "SAMEORIGIN" and r.headers["cache-control"] == "no-store"
    assert c.get("/api/paie/..%2Ff.db/pdf").status_code == 404 and c.get("/api/paie/f00000000/pdf").status_code == 404
    assert (tmp_path / "fiches" / f"{fid}.pdf").is_file()
    c.delete(f"/api/paie/{fid}")
    assert not list((tmp_path / "fiches").iterdir())                                 # supprimée avec sa fiche
    assert len(c.put("/api/paie/dossier", json={"on": True}).json()["slips"]) == 1      # supprimée : pas relue


def test_pdf_garde_avec_la_fiche(tmp_path):
    c, raw = _client(tmp_path), _pdf(SLIPS[0][0])
    data = base64.b64encode(raw).decode()
    got = c.post("/api/paie/lire", json={"data": data}).json()
    assert not (tmp_path / "fiches").exists()                                        # lire n'enregistre rien
    assert c.post("/api/paie", json={**got, "data": base64.b64encode(b"<html>").decode()}).status_code == 422
    assert c.get("/api/paie").json()["slips"] == []
    s = c.post("/api/paie", json={**got, "data": data}).json()["slips"][0]
    assert s["pdf"] is True and c.get(f"/api/paie/{s['id']}/pdf").content == raw
    assert c.put(f"/api/paie/{s['id']}", json={"employer": "Atelier"}).json()["slips"][0]["pdf"] is True
    assert data[:200] not in json.dumps(c.app.state.backups.export())                # ni l'export ni le compte n'emportent le PDF


# --- veille et IA locale --------------------------------------------------------------------------------------
def _rss(*titles):
    now = dt.datetime.now(dt.timezone.utc).strftime("%a, %d %b %Y %H:%M:%S GMT")
    return "<rss><channel>" + "".join(f"<item><title>{t} - Journal</title><link>https://news.google.com/x{i}</link><pubDate>{now}</pubDate><source>Journal</source></item>" for i, t in enumerate(titles)) + "</channel></rss>"


def test_veille(tmp_path):
    assert veille.tone("LVMH chute en Bourse") == "bad" and veille.tone("Résultats record pour Airbus") == "good" and veille.tone("Banque : réunion") == ""
    assert veille.short_name("LVMH Moët Hennessy - Louis Vuitton, S.E.").startswith("LVMH")
    assert veille.short_name("Reddit Inc-Cl A") == "Reddit" and veille.short_name("Alphabet Inc. Class C") == "Alphabet"
    app = create_app(str(tmp_path / "t.db"), lock=False, defaults=False)
    c, src, urls = TestClient(app), app.state.sources, []
    assert c.get("/api/veille").status_code == 502                               # source non installée : rien n'est contacté
    src.db.kv_set("sources", {"news": {"installed": 1}})
    src.db.kv_set("suivi", [{"ticker": "AIR.PA", "name": "Airbus SE"}, {"ticker": "CW8.PA", "name": "Amundi MSCI World UCITS ETF"}])

    def get(url, body=None, text=False):
        urls.append(url)
        assert text
        return _rss("Airbus décroche un contrat") if "search" in url else _rss("Les taux baissent", "Airbus décroche un contrat")
    src.get = get
    r = c.get("/api/veille").json()
    assert len(urls) == 2 and [x["title"] for x in r["items"]].count("Airbus décroche un contrat") == 1
    assert [x["ticker"] for x in r["companies"]] == ["AIR.PA"]                       # un ETF n'a pas d'actualité utile
    assert "montant" not in " ".join(urls)


class FakeHttp:
    def __init__(self, reply, models=("qwen2.5:3b",)):
        self.reply, self.m, self.sent = reply, models, []

    def __call__(self, path, body=None, timeout=3):
        self.sent.append((path, body))
        out = {"models": [{"name": n} for n in self.m]} if path == "/api/tags" else {"response": self.reply}
        return io.BytesIO(json.dumps(out).encode())


def test_ia_locale(tmp_path, monkeypatch):
    from finanza.budget import Budget
    from finanza.ia import LocalAI, pick_model
    monkeypatch.delenv("FINANZA_IA", raising=False)
    assert pick_model(4) == "qwen2.5:1.5b" and pick_model(16) == "qwen2.5:3b" and pick_model(64) == "qwen2.5:7b"
    db = Database(tmp_path / "t.db")
    bud = Budget(db)
    bud.cat_add({"name": "Courses", "kind": "depense"})
    ids = {x: bud.add({"date": "2026-12-01", "label": x, "amount": -20})["id"] for x in ("CB BIOVRAC 12", "XZQ 99", "CB ZIGOTO", "CB PLOUF", "CB TRUC DIVERS")}
    bud.add({"date": "2026-12-05", "label": "CB BIOVRAC 31", "amount": -9})
    said = {"BIOVRAC": ("alimentation bio", "Courses"), "ZIGOTO": ("magasin de jouets", "Courses"), "PLOUF": ("vente en gros", "Courses"), "TRUC": ("activité diverse", "Divers")}
    class Http(FakeHttp):
        def __call__(self, path, body=None, timeout=3):
            asked = (body or {}).get("prompt", "").split("Opération : «")[-1]
            act, cat = next((v for k, v in said.items() if k in asked), ("inconnue", "Courses"))
            if "PLOUF" in asked and "- Divers" in body["prompt"].split("Catégories :\n")[1][:12]:
                act, cat = "vente en gros", "Shopping"                                                # seconde question, autre réponse : elle inventait
            self.reply = json.dumps({"activite": act, "categorie": cat})
            return super().__call__(path, body, timeout)
    http = Http("")
    ai = LocalAI(db, http)
    assert ai.categorize(bud) == 2                                                                    # les deux opérations du même commerçant, une seule fois demandé
    names = {c["id"]: c["name"] for c in bud.categories()}
    got = {t["id"]: names.get(t["cat"]) for t in bud._tx()}
    assert got[ids["CB BIOVRAC 12"]] == "Supermarché" and not any(got[ids[x]] for x in list(ids)[1:])
    assert sum("BIOVRAC" in (b or {}).get("prompt", "") for _, b in http.sent) == 2                   # la question et sa contre-épreuve
    n = len(http.sent)
    assert ai.categorize(bud) == 0 and not any(p == "/api/generate" for p, _ in http.sent[n:])      # un doute n'est pas redemandé
    # une liste qui a déjà « Autres » : ce que rien n'a reconnu y est rangé, l'IA le relit ; un choix de l'utilisateur ne bouge pas
    bud.cat_add({"name": "Autres", "kind": "depense"})
    rest = next(c["id"] for c in bud.categories() if c["name"] == "Autres")
    more = {x: bud.add({"date": "2026-12-08", "label": x, "amount": -7})["id"] for x in ("CB BIOVRAC SUD", "CB BIOVRAC NORD", "CB GELATERIA BIOVRAC", "CB MACHIN")}
    txs = bud._tx()
    for t in txs:
        if t["id"] in more.values():
            t["cat"], t["manual"] = rest, t["id"] == more["CB BIOVRAC NORD"]
    db.kv_set("tx", txs)
    bud.rule_add({"contains": "gelateria", "cat": rest})
    assert {t["id"] for t in bud.unknown()} >= {more["CB BIOVRAC SUD"], more["CB MACHIN"]} and not {more["CB BIOVRAC NORD"], more["CB GELATERIA BIOVRAC"]} & {t["id"] for t in bud.unknown()}
    db.kv_set("ia_tried", [])
    assert ai.categorize(bud) == 1
    names, got = {c["id"]: c["name"] for c in bud.categories()}, {t["id"]: t for t in bud._tx()}
    assert names[got[more["CB BIOVRAC SUD"]]["cat"]] == "Supermarché" and got[more["CB BIOVRAC SUD"]]["ia"]
    assert all(got[more[x]]["cat"] == rest for x in ("CB BIOVRAC NORD", "CB GELATERIA BIOVRAC", "CB MACHIN"))
    ai._up({"model": "qwen3.5:4b"})
    assert db.kv_get("ia_tried") == []                                                                # un autre modèle a droit à son essai
    assert LocalAI(db, FakeHttp("", ("qwen2.5:3b",))).model() == "qwen2.5:3b" and LocalAI(db, FakeHttp("", ("qwen2.5:3b", "qwen3.5:4b"))).model() == "qwen3.5:4b"
    assert not LocalAI(db, FakeHttp("", ())).usable()
    ai.save({"enabled": False})
    assert not ai.usable()


def test_installation_ia_depuis_le_pc_seulement(tmp_path):
    c = _client(tmp_path)
    assert c.post("/api/ia/installer", headers={"x-forwarded-for": "1.2.3.4"}).status_code == 403


# --- achats réguliers -------------------------------------------------------------------------------------------
class FakePrices:
    def __init__(self, px=lambda i: 100.0):
        days = [dt.date.today() - dt.timedelta(days=i) for i in range(900, -1, -1)]
        self.dates, self.close = [d.isoformat() for d in days], [px(i) for i in range(len(days))]


def _dca(tmp_path, px=lambda i: 100.0):
    app = create_app(str(tmp_path / "t.db"), lock=False, defaults=False)
    from finanza.analyse.yahoo import Yahoo
    from finanza.sources import Sources
    app.state.sources.quote = lambda s: {"symbol": s, "name": "ETF test", "price": FakePrices(px).close[-1], "currency": "EUR"}
    return app, TestClient(app), Yahoo, Sources


def test_achats_reguliers(tmp_path, monkeypatch):
    from finanza import dca
    assert dca.due_dates(dt.date(2026, 1, 31), "mois", dt.date(2026, 4, 30)) == [dt.date(2026, 1, 31), dt.date(2026, 2, 28), dt.date(2026, 3, 31), dt.date(2026, 4, 30)]
    assert dca.next_date(dt.date(2026, 12, 15), "mois", dt.date(2026, 12, 21)) == dt.date(2027, 1, 15)
    app, c, Yahoo, _ = _dca(tmp_path)
    monkeypatch.setattr(Yahoo, "prices", lambda self, t, rng="2y", scale=1.0: FakePrices())
    start = (dt.date.today() - dt.timedelta(days=21)).isoformat()
    p = c.post("/api/dca", json={"ticker": "cw8.pa", "amount": 50, "every": "semaine", "start": start}).json()[0]
    assert p["count"] == 4 and p["invested"] == 200 and p["avg"] == 100 and p["gain"] == 0
    p = c.put(f"/api/dca/{p['id']}", json={"skip": p["buys"][0]["d"]}).json()[0]
    assert p["count"] == 3
    app.state.tasks and next(f for f, _ in app.state.tasks if f.__name__ == "record")()
    assert c.get("/api/dca").json()[0]["count"] == 3                                   # un achat retiré ne revient pas
    s = c.get("/api/dca/simuler?ticker=CW8.PA&montant=100&ans=2").json()
    assert s["paid"] == s["value"] == s["lump"] and s["count"] in (24, 25) and abs(s["year_pct"]) < 0.1
    assert c.post("/api/dca", json={"ticker": "CW8.PA", "amount": 0, "every": "mois"}).status_code == 422
    assert c.delete(f"/api/dca/{p['id']}").json() == []


def test_et_si_j_achete(tmp_path, monkeypatch):
    app, c, Yahoo, _ = _dca(tmp_path, lambda i: 100.0 if i < 450 else 50.0 if i < 500 else 80.0)
    monkeypatch.setattr(Yahoo, "prices", lambda self, t, rng="2y", scale=1.0: FakePrices(lambda i: 100.0 if i < 450 else 50.0 if i < 500 else 80.0))
    from finanza.analyse.service import Analyse
    from finanza.sources import SourceError

    def boom(self, t, refresh=False):
        raise SourceError("hors ligne")
    monkeypatch.setattr(Analyse, "avis", boom)
    c.post("/api/accounts", json={"name": "PEA", "type": "bourse", "balance": 1000})
    c.post("/api/accounts", json={"name": "Courant", "type": "courant", "balance": 300})
    r = c.get("/api/achat/MC.PA?montant=500").json()
    assert r["weight"] == 33.3 and r["worst_pct"] == -50 and r["worst_loss"] == 250 and r["cash_after"] == -200
    assert any("liquidités" in w for w in r["warnings"]) and any("33 %" in w for w in r["warnings"]) and r["fees"] > 0
    assert r["net_if_10"] == pytest.approx(50 * (1 - .314), abs=0.01)
    assert c.get("/api/achat/MC.PA?montant=0").status_code == 422


# --- téléphone --------------------------------------------------------------------------------------------------------
def test_notifications_telephone(tmp_path):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    from finanza.mobile import Mobile, _b64, _raw
    db, sent = Database(tmp_path / "t.db"), []

    def post(url, data, headers):
        sent.append((url, data, headers))
        return 410 if "mort" in url else 201
    m = Mobile(db, post)
    key, auth = ec.generate_private_key(ec.SECP256R1()), b"0123456789abcdef"
    pub = _raw(key.public_key())
    sub = lambda ep: {"subscription": {"endpoint": ep, "keys": {"p256dh": _b64(pub), "auth": _b64(auth)}}}  # noqa: E731
    with pytest.raises(ValueError):
        m.subscribe(sub("https://pirate.example.com/x"), "x")
    m.subscribe(sub("https://web.push.apple.com/vif"), "iPhone")
    m.subscribe(sub("https://web.push.apple.com/mort"), "Vieux")
    assert m.send("Budget", "Il reste 1 234,56 €.", "#/budget") == 1 and len(m.state()["devices"]) == 1        # l'appareil disparu est oublié
    raw = next(d for u, d, _ in sent if "vif" in u)                       # le téléphone sait déchiffrer
    salt, mine, box = raw[:16], raw[21:86], raw[86:]
    hk = lambda n, s, i, k: HKDF(algorithm=hashes.SHA256(), length=n, salt=s, info=i).derive(k)  # noqa: E731
    ikm = hk(32, auth, b"WebPush: info\0" + pub + mine, key.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), mine)))
    clear = AESGCM(hk(16, salt, b"Content-Encoding: aes128gcm\0", ikm)).decrypt(hk(12, salt, b"Content-Encoding: nonce\0", ikm), box, None)
    assert json.loads(clear[:-1])["body"] == "Il reste 1 234,56 €." and clear[-1] == 2
    m.settings({"ntfy": True})
    sent.clear()
    m.send("Budget", "Il reste 1 234,56 € sur 2 000 €.")
    ntfy = json.loads(next(d for u, d, _ in sent if "ntfy.sh" in u))
    assert "234" not in ntfy["message"] and "•••" in ntfy["message"] and len(ntfy["topic"]) > 25
    assert "click" not in ntfy
    db.kv_set("sec_devices", [{"id": "x"}])                                # app iPhone reliée : la notification l'ouvre à la bonne page
    sent.clear()
    m.send("Budget", "Dépassé.", "#/budget")
    assert json.loads(next(d for u, d, _ in sent if "ntfy.sh" in u))["click"] == "finanza://app/#/budget"
    from finanza.backups import _private
    assert _private("sync_conf") and _private("sync_meta")
    assert _private("sec_mobile")                                       # jamais exporté


# --- synchronisation ------------------------------------------------------------------------------------------------------
def test_synchro_deux_pc(tmp_path):
    share = tmp_path / "partage"
    share.mkdir()
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    a, b = _client(tmp_path / "a"), _client(tmp_path / "b")
    liv = a.post("/api/accounts", json={"name": "Livret", "type": "livret", "balance": 100}).json()
    a.post("/api/goals", json={"name": "Voyage", "target": 900})
    b.post("/api/accounts", json={"name": "Essai", "type": "courant", "balance": 1})
    phrase = {"folder": str(share), "phrase": "une phrase bien longue"}
    assert a.post("/api/synchro", json={**phrase, "phrase": "court"}).status_code == 422
    assert a.post("/api/synchro", json=phrase).json()["on"]
    f = next((share / "Finanza-synchro").glob("*.finanza"))
    assert b"Livret" not in f.read_bytes()
    assert b.post("/api/synchro/dossier", json={"folder": str(share)}).json()["existing"] == 1
    assert b.post("/api/synchro", json={**phrase, "phrase": "une autre phrase longue"}).status_code == 422
    assert [x["name"] for x in b.get("/api/accounts").json()] == ["Essai"]                         # mauvaise phrase : rien n'a bougé
    assert b.post("/api/synchro", json=phrase).json()["error"] is None
    assert [x["name"] for x in b.get("/api/accounts").json()] == ["Livret"] and b.get("/api/goals").json()[0]["name"] == "Voyage"
    # chacun modifie de son côté
    import time
    time.sleep(1.1)
    a.post("/api/accounts", json={"name": "PEA", "type": "bourse", "balance": 50})
    b.post("/api/accounts", json={"name": "Crypto", "type": "crypto", "balance": 7})
    b.put(f"/api/accounts/{liv['id']}", json={"name": "Livret A"})
    gid = b.get("/api/goals").json()[0]["id"]
    b.delete(f"/api/goals/{gid}")
    b.post("/api/synchro/maintenant")
    assert a.post("/api/synchro/maintenant").json()["taken"] > 0
    b.post("/api/synchro/maintenant")
    names = lambda c: sorted(x["name"] for x in c.get("/api/accounts").json())  # noqa: E731
    assert names(a) == names(b) == ["Crypto", "Livret A", "PEA"] and a.get("/api/goals").json() == b.get("/api/goals").json() == []
    assert a.get("/api/wealth").json()["total"] == b.get("/api/wealth").json()["total"] == 157
    assert a.post("/api/synchro/maintenant").json()["taken"] == 0                                      # plus rien à échanger
    assert not b.delete("/api/synchro").json()["on"] and names(b) == names(a)


def test_synchro_decoupage():
    from finanza.synchro import _is_local, join, split
    d = {"accounts": [{"id": "a", "name": "x"}, {"id": "b", "name": "y"}], "balances": {"a": [["2026-01-01", 1.0], ["2026-02-01", 2.0]]}, "suivi": [], "profile": {"name": "Z"},
         "versements": {"a": [["2026-01-01", 5]]}, "tx": [{"id": "t2", "date": "2026-02-01"}, {"id": "t1", "date": "2026-01-01"}], "alerts_x": 3}
    assert join(split(d)) == d
    assert all(_is_local(k) for k in ("sec_pin", "sec_vault", "sync_conf", "watch", "watch_paie", "sources", "bank", "sec_mobile"))


# --- automatismes ----------------------------------------------------------------------------------------------------------
def test_mise_a_jour_automatique(tmp_path, monkeypatch):
    import time
    from finanza import updater
    ran, ia = [], [False]
    u = updater.Updater(Database(tmp_path / "t.db"), busy=lambda: ia[0])
    monkeypatch.setattr(updater, "installed", lambda: True)
    monkeypatch.setattr(u, "prepare", lambda: {"version": "9.9.9"})
    monkeypatch.setattr(u, "apply", lambda ready, after="fond": ran.append(ready["version"]) or "relais")
    monkeypatch.setattr(u, "_go", lambda how: None)
    assert not u.tick()                                                   # Finanza vient de servir
    u.last_use = time.time() - 4000
    u.auto(False)
    assert not u.tick()
    u.auto(True)
    ia[0] = True
    assert not u.tick()                                                   # l'IA locale est en train de s'installer
    ia[0] = False
    assert u.tick() and ran == ["9.9.9"]
    u.db.kv_set("update_started", {"to": "9.9.9", "at": time.time()})
    assert not u.tick()                                                   # échec : pas de boucle


def test_alertes_impots_et_achats(tmp_path):
    c = _client(tmp_path)
    c.put("/api/alerts", json={"windows": False})
    c.put("/api/impots", json={"add": {"date": (dt.date.today() + dt.timedelta(days=2)).isoformat(), "text": "Payer la taxe"}})
    c.post("/api/alerts", json={"kind": "fiscal", "days": 7})
    log = c.post("/api/alerts/check").json()["log"]
    assert any(x["title"] == "Impôts : dans 2 jours" and "taxe" in x["body"] for x in log)
    assert c.post("/api/alerts/check").json()["fired"] == 0


def test_cartes_et_outils(tmp_path):
    c = _client(tmp_path)
    pid = c.get("/api/pages").json()[0]["id"]
    for t in ("suivi", "etf-monde", "plan", "impots", "paie", "veille", "dca"):
        assert c.post(f"/api/cards/{pid}", json={"type": t}).status_code == 200, t
    assert c.put("/api/outils", json={"crypto": True}).json() == {"crypto": True}


# --- 1.11.1 -------------------------------------------------------------------------------------------------------------------
def test_montant_absurde_ne_bloque_rien(tmp_path):
    c = _client(tmp_path)
    for bad in ("9" * 400, 1e308, "NaN"):
        assert c.post("/api/budget/tx", json={"label": "x", "amount": bad}).status_code == 422
    assert c.post("/api/budget/tx", json={"label": "x", "amount": 5, "cat": {"a": 1}}).status_code == 422
    assert c.post("/api/budget/tx", json={"label": "x", "amount": 5, "cat": "inconnue"}).status_code == 422
    assert c.put("/api/projection", json={"rates": "abc"}).status_code == 422 and c.put("/api/impots", json={"add": "abc"}).status_code == 422
    assert c.get("/api/budget/tx").status_code == c.get("/api/plan").status_code == 200


def test_fiche_avec_cumul_annuel():
    r = paie.parse(["""BULLETIN DE PAIE  novembre 2026
Salaire brut                      2 100,55        23 106,05
Net à payer avant impôt           1 640,10        18 041,10
Impôt sur le revenu prélevé à la source   1 700,00   3,50   59,50   654,50
Net payé                          1 580,60        17 386,60"""])
    assert (r["gross"], r["net"], r["tax"], r["paid"]) == (2100.55, 1640.10, 59.50, 1580.60)


def test_devises_sans_bce(tmp_path):
    """Maroc, Sénégal, Côte d'Ivoire : ni la BCE ni CoinGecko ne publient leur monnaie."""
    from finanza.sources import Sources
    db = Database(tmp_path / "t.db")
    db.kv_set("sources", {k: {"installed": 1} for k in ("yahoo", "coingecko", "frankfurter")})

    def get(url, body=None):
        if "frankfurter" in url:
            assert "base=EUR" in url
            return {"base": "EUR", "date": "2026-12-21", "rates": {"USD": 1.1}}
        if "coingecko" in url:
            assert "vs_currencies=eur" in url
            return {"bitcoin": {"eur": 40000, "eur_24h_change": 1}}
        return {"chart": {"result": [{"meta": {"regularMarketPrice": 10.8, "currency": "MAD"}, "indicators": {"quote": [{}]}}]}}
    s = Sources(db, get)
    assert s.coins(["bitcoin"], "XOF")["bitcoin"]["price"] == pytest.approx(40000 * 655.957)
    assert s.convert(655.957, "XOF", "EUR") == pytest.approx(1) and s.convert(1, "EUR", "MAD") == pytest.approx(10.8)
    assert s.convert(1.1, "USD", "XOF") == pytest.approx(655.957) and s.rates("MAD")["rates"]["USD"] == pytest.approx(1.1 / 10.8)


def test_logo_crypto_suivie_par_yahoo(tmp_path):
    from finanza.logos import Logos
    db, urls = Database(tmp_path / "t.db"), []
    db.cache_set("logo:stock:BTC-EUR:miss", 1)                           # ancien échec : ne bloque plus
    db.cache_set("coin_images", {"bitcoin": "https://coin-images.coingecko.com/coins/images/1/small/bitcoin.png"})
    lg = Logos(db, lambda u: urls.append(u) or (b"png", "image/png"))
    assert lg.get("stock", "BTC-EUR") == (b"png", "image/png") and "bitcoin.png" in urls[0]


def test_service_sature_garde_la_derniere_reponse(tmp_path):
    from finanza.sources import SourceError, Sources
    db = Database(tmp_path / "t.db")
    db.kv_set("sources", {"frankfurter": {"installed": 1}})
    s = Sources(db, lambda u: {"base": "EUR", "date": "2026-12-21", "rates": {"USD": 1.1}})
    s.rates("EUR")

    def down(u):
        raise SourceError("Le service a répondu 429")
    s.get = down
    for age, ok in ((2 * 3600, True), (7 * 3600, False)):
        with db._tx() as c:
            c.execute("UPDATE cache SET stored_at = ?", (__import__("time").time() - age,))
        if ok:
            assert s.rates("EUR")["rates"]["USD"] == 1.1
        else:
            with pytest.raises(SourceError):
                s.rates("EUR")


def test_veille_ne_garde_que_les_titres_sur_la_societe():
    assert veille.search_name("LVMH Moët Hennessy") == "LVMH" and veille.search_name("Air Liquide") == "Air Liquide"
    assert veille.search_name("Société Générale") == "Société Générale" and veille.search_name("") == ""
    assert veille.about("Le luxe recule, LVMH en tête", "LVMH Moët Hennessy") and veille.about("Airbus : contrat record", "Airbus")
    assert not veille.about("Les Bourses européennes terminent en hausse", "LVMH Moët Hennessy")
    assert not veille.about("Un ananas chez Applebee", "Apple") and not veille.about("L'air du temps", "Air Liquide")


def test_cryptos_quand_coingecko_sature(tmp_path):
    from finanza.sources import SourceError, Sources
    db = Database(tmp_path / "t.db")
    db.kv_set("sources", {"coingecko": {"installed": 1}, "yahoo": {"installed": 1}})

    def get(u, *a):
        if "coingecko" in u:
            raise SourceError("Le service reçoit trop de demandes.")
        return {"chart": {"result": [{"meta": {"regularMarketPrice": 100.0, "chartPreviousClose": 80.0, "currency": "EUR"}}]}}
    s = Sources(db, get)
    b = s.crypto_board("EUR")
    assert len(b) == 6 and b[0] == {"symbol": "bitcoin", "code": "BTC", "name": "Bitcoin", "price": 100.0, "change_pct": 25.0}
    for ids, cur in ((["bitcoin", "dogecoin"], "EUR"), (["bitcoin"], "GBP")):      # crypto inconnue de Yahoo, ou autre devise : pas de faux prix
        try:
            s.coins(ids, cur)
            raise AssertionError("aurait dû échouer")
        except SourceError:
            pass
