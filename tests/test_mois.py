"""Analyse du mois : des chiffres comptés à partir des opérations, comparés aux mois d'avant (données inventées)."""
import datetime as dt

import pytest

from finanza.budget import Budget
from finanza.db import Database
from finanza.mois import Month
from finanza.recurrents import Subs

DAY = dt.date(2026, 11, 20)


@pytest.fixture
def bud(tmp_path):
    return Budget(Database(str(tmp_path / "t.db")))


def put(bud, *rows):
    """rows : (date, libellé, montant, catégorie)"""
    bud.db.kv_set("tx", [{"id": f"t{i}", "date": d, "label": n, "amount": a, "cat": c, "account": "banque"} for i, (d, n, a, c) in enumerate(rows)])


def cat(bud, name, **kw):
    return next(c["id"] for c in bud.cat_add({"name": name, "kind": "depense", **kw}) if c["name"] == name)


def months(bud, food, *extra):
    rows = []
    for m in ("2026-07", "2026-08", "2026-09", "2026-10"):
        rows += [(f"{m}-02", "CB MARCHE DEMO", -100, food), (f"{m}-12", "CB MARCHE DEMO", -60, food), (f"{m}-27", "CB MARCHE DEMO", -40, food)]
    put(bud, *rows, *extra)


def test_rythme_et_fin_de_mois(bud):
    food = cat(bud, "Marché de test")
    months(bud, food, ("2026-11-03", "CB MARCHE DEMO", -100, food), ("2026-11-15", "CB BOUTIQUE DEMO", -90, food))
    d = Month(bud, Subs(bud.db, bud)).facts("", DAY)
    assert (d["month"], d["now"], d["day"], d["days"], d["base"]) == ("2026-11", True, 20, 30, 4)
    assert (d["spent"], d["usual_now"], d["gap"], d["end"]) == (190, 160, 30, 230)      # il reste d'habitude 40 à dépenser après le 20
    assert len(d["curve"]) == 20 and d["curve"][-1] == 190 and len(d["usual"]) == 30 and d["usual"][-1] == 200


def test_mois_exceptionnel_ne_change_pas_l_habitude(bud):
    food = cat(bud, "Marché de test")
    months(bud, food, ("2026-09-05", "CB VOYAGE DEMO", -5000, food), ("2026-11-03", "CB MARCHE DEMO", -100, food))
    assert Month(bud, Subs(bud.db, bud)).facts("", DAY)["usual_now"] == 160


def test_ce_qui_change(bud):
    food, fun, rent = cat(bud, "Marché de test"), cat(bud, "Sorties de test"), cat(bud, "Toit de test")
    rows = [(f"2026-{m:02d}-28", "PRLV TOIT DEMO", -500, rent) for m in (7, 8, 9, 10)]
    months(bud, food, *rows, ("2026-11-03", "CB MARCHE DEMO", -165, food), ("2026-11-08", "CB SORTIE DEMO", -80, fun))
    d = Month(bud, Subs(bud.db, bud)).facts("", DAY)
    assert [(x["name"], x["spent"], x["usual"], x["gap"]) for x in d["moves"]] == [("Sorties de test", 80, 0, 80)]      # le loyer n'est pas en baisse, il n'est pas encore passé
    done = Month(bud, Subs(bud.db, bud)).facts("2026-11", dt.date(2026, 12, 5))
    assert ("Toit de test", -500) in [(x["name"], x["gap"]) for x in done["moves"]]                                     # le mois fini, son absence compte


def test_depenses_planifiees_a_part(bud):
    food, plan = cat(bud, "Marché de test"), bud._ensure("prevue", True)
    months(bud, food, ("2026-11-03", "CB MARCHE DEMO", -100, food), ("2026-11-04", "VIR ACOMPTE DEMO", -300, plan))
    d = Month(bud, Subs(bud.db, bud)).facts("", DAY)
    assert (d["spent"], d["planned"], d["gap"]) == (400, 300, -60)
    assert plan not in {x["id"] for x in d["moves"]}


def test_budgets_commerces_et_petites_sommes(bud):
    food = cat(bud, "Marché de test", budget=150)
    few = [(f"2026-11-{j:02d}", "CB CAFE DEMO", -3, food) for j in range(4, 9)]
    months(bud, food, ("2026-11-03", "CB MARCHE DEMO", -120, food), *few)
    d = Month(bud, Subs(bud.db, bud)).facts("", DAY)
    b = d["budgets"][0]
    assert (b["spent"], b["budget"], b["end"]) == (135, 150, 175)
    assert d["shops"][0]["n"] == 5 and d["shops"][0]["amount"] == 15 and d["small"] == {"n": 5, "amount": 15, "under": 10}
    assert d["top"][0]["amount"] == 120


def test_debut_sans_recul(bud):
    food = cat(bud, "Marché de test")
    put(bud, ("2026-10-15", "CB MARCHE DEMO", -50, food), ("2026-11-03", "CB MARCHE DEMO", -100, food))
    d = Month(bud, Subs(bud.db, bud)).facts("", DAY)
    assert (d["base"], d["usual"], d["gap"], d["end"], d["moves"]) == (0, [], None, None, [])       # un relevé commencé le 15 ne dit rien de l'habitude
    put(bud)
    assert Month(bud, Subs(bud.db, bud)).facts("", DAY)["months"] == []


@pytest.mark.parametrize("bad", ["2026-13", "novembre", "2026-1", "../.."])
def test_mois_invalide(bud, bad):
    with pytest.raises(ValueError):
        Month(bud, Subs(bud.db, bud)).facts(bad, DAY)
