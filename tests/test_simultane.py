"""Une page ouverte et une tâche de fond écrivent en même temps : aucun des deux changements ne doit se perdre."""
import ast
import base64
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import finanza
from finanza.accounts import Accounts
from finanza.alerts import Alerts
from finanza.budget import Budget
from finanza.db import Database
from finanza.goals import Goals
from finanza.sources import Sources
from finanza.watch import Watch
from finanza.workspace import Workspace

POS = [{"kind": "bourse", "symbol": "CW8.PA", "qty": 2, "name": "Amundi", "pru": 400}]


def _db(tmp_path):
    return Database(str(tmp_path / "f.db"))


def test_comptes_pendant_la_mise_a_jour_des_cours(tmp_path):
    """La lecture des cours prend plusieurs secondes : ce que l'utilisateur fait pendant ce temps reste."""
    acc = Accounts(_db(tmp_path))
    ids = {n: acc.add({"name": n, "type": "bourse"})["id"] for n in ("PEA", "CTO", "Vieux", "Modifié")}
    for i in ids.values():
        acc.update(i, {"positions": POS})

    class Src:
        n = 0

        def value_account(self, a, cur):
            Src.n += 1
            if Src.n == 1:
                acc.add({"name": "Livret A", "type": "livret", "balance": 500})
                acc.update(ids["CTO"], {"name": "Compte-titres"})
                acc.delete(ids["Vieux"])
                acc.update(ids["Modifié"], {"positions": [{**POS[0], "qty": 9}]})
            return 1000.0, [{"symbol": "CW8.PA", "value": 1000.0}]
    acc.refresh(Src(), "EUR", force=True)
    got = {a["name"]: a for a in acc.list()}
    assert set(got) == {"PEA", "Compte-titres", "Modifié", "Livret A"}
    assert got["Livret A"]["balance"] == 500 and got["PEA"]["balance"] == 1000 and got["Compte-titres"]["balance"] == 1000
    assert got["Modifié"]["balance"] is None and got["Modifié"]["positions"][0]["qty"] == 9       # calculé sur l'ancienne position : écarté
    assert acc.refresh(Src(), "EUR", force=True) == 3 and {a["name"]: a for a in acc.list()}["Modifié"]["balance"] == 1000


def test_alertes_pendant_la_surveillance(tmp_path):
    db = _db(tmp_path)
    acc, bud, sent, old = Accounts(db), Budget(db), [], []

    class Src:
        def quote(self, s):
            if s == "AAA" and old:                                    # pendant la lecture du cours
                al.add({"kind": "cours", "symbol": "NEW", "dir": "above", "price": 5})
                al.delete(old.pop())
            return {"price": 100, "currency": "EUR"}
    al = Alerts(db, acc, Src(), bud, Goals(db, acc), Workspace(db), lambda t, b: sent.append(t))
    al.add({"kind": "cours", "symbol": "AAA", "dir": "above", "price": 50})
    old.append(al.add({"kind": "cours", "symbol": "BBB", "dir": "below", "price": 1})["rules"][-1]["id"])
    assert al.check() == 1
    st = al.state()
    assert [r["symbol"] for r in st["rules"]] == ["AAA", "NEW"] and len(st["log"]) == 1 == len(sent)
    assert st["rules"][0]["armed"] is False and st["rules"][0]["last_price"] == 100
    assert al.check() == 1 and al.check() == 0                        # la nouvelle alerte sonne à son tour, une seule fois


def test_source_retiree_pendant_une_lecture(tmp_path):
    db = _db(tmp_path)

    def get(url, *_):
        src.uninstall("coingecko")                                    # l'utilisateur la retire pendant que Yahoo répond
        return {"ok": 1}
    src = Sources(db, get)
    db.kv_set("sources", {"yahoo": {"installed": 1}, "coingecko": {"installed": 1}})
    assert src._call("yahoo", "https://example.org/x", 60) == {"ok": 1}
    assert not src.installed("coingecko") and src.installed("yahoo")
    assert next(s for s in src.list() if s["id"] == "yahoo")["calls"] == 1


def test_double_clic_sur_importer(tmp_path):
    bud = Budget(_db(tmp_path))
    csv = "Date;Libellé;Montant\n" + "\n".join(f"{d:02d}/11/2026;ACHAT {d};-{d},50" for d in range(1, 29))
    body = {"data": base64.b64encode(csv.encode()).decode(), "account": ""}
    with ThreadPoolExecutor(6) as ex:
        res = list(ex.map(lambda _: bud.import_(body)["added"], range(6)))
    assert sum(res) == 28 == len(bud._tx())


def test_ajouts_en_parallele(tmp_path):
    db = _db(tmp_path)
    bud, ws, acc = Budget(db), Workspace(db), Accounts(db)
    a = acc.add({"name": "Livret", "type": "livret"})["id"]
    n0 = ws.data_rev()
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(lambda i: (bud.add({"date": "2026-11-05", "label": f"Achat {i}", "amount": -1}), ws.bump_rev(),
                               acc.set_balance(a, {"date": f"2026-{i % 12 + 1:02d}-{i % 28 + 1:02d}" if i % 12 < 11 else f"2025-12-{i % 28 + 1:02d}", "amount": i})), range(80)))
    assert len(bud._tx()) == 80 and ws.data_rev() - n0 >= 160 and len(acc._bal()[a]) == len({(i % 12, i % 28) for i in range(80)})


def test_dossier_surveille_pendant_la_lecture(tmp_path):
    db = _db(tmp_path)
    acc, bud = Accounts(db), Budget(db)
    aid = acc.add({"name": "Courant", "type": "courant"})["id"]
    d = tmp_path / "releves"
    d.mkdir()
    w = Watch(db, bud, acc)
    w.add({"folder": str(d), "pattern": "compte", "account": aid})
    (d / "compte1.csv").write_text("Date;Libellé;Montant\n05/11/2026;ACHAT;-3,50\n", encoding="utf-8")
    real = bud.import_

    def slow(body):
        w.delete(w.state()["rules"][0]["id"])                          # règle supprimée pendant l'import
        return real(body)
    bud.import_ = slow
    assert w.scan() == 1 and w.state()["rules"] == [] and len(w.state()["log"]) == 1


# Une méthode qui écrit dans la base lit d'abord : elle doit être d'un seul tenant (@atomic, ou « with …lock »).
LIBRES = {
    ("db", "kv_set"), ("security", "set_pin"), ("security", "_ok"), ("security", "reset"), ("security", "_save"), ("updater", "auto"), ("updater", "install"), ("updater", "apply"),
    ("veille", "brief"),
    ("defaults", "upgrade_alerts"), ("defaults", "upgrade"), ("defaults", "seed"),        # au démarrage, avant toute page et toute tâche de fond
}


def test_toute_ecriture_est_dun_seul_tenant():
    bad = []
    for f in Path(finanza.__file__).parent.rglob("*.py"):
        tree = ast.parse(f.read_text(encoding="utf-8"))
        for fn in (n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)):
            if fn.name == "_save" or (f.stem, fn.name) in LIBRES or any(getattr(d, "id", "") == "atomic" for d in fn.decorator_list):
                continue
            held = {id(x) for w in ast.walk(fn) if isinstance(w, ast.With) and any(getattr(i.context_expr, "attr", "") in ("lock", "_lock") for i in w.items) for x in ast.walk(w)}
            own = {id(x) for g in ast.walk(fn) if isinstance(g, ast.FunctionDef) and g is not fn for x in ast.walk(g)}
            for c in ast.walk(fn):
                if isinstance(c, ast.Call) and getattr(c.func, "attr", "") in ("kv_set", "_save") and id(c) not in held and id(c) not in own:
                    bad.append(f"{f.stem}.{fn.name}, ligne {c.lineno}")
    assert not bad, "écriture sans verrou : " + " ; ".join(sorted(set(bad)))
