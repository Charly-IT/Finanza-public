"""Traductions : chaque langue est complète, les nombres gardent leur place (ils sont replacés dans l'ordre du français), et
aucun texte de l'application ne reste en français dans une autre langue."""
import ast
import datetime as dt
import json
import random
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from finanza import langue
from finanza.analyse import avis, fonds
from finanza.analyse.models import Fundamentals, Prices, YearData
from finanza.classement import ITEMS

ROOT = Path(__file__).parents[1] / "src" / "finanza"
SRC = (ROOT / "web" / "i18n.js").read_text(encoding="utf-8").replace("\r\n", "\n")
LANGS = ("es", "de", "it", "pt", "nl")
NODE = shutil.which("node")
avec_node = pytest.mark.skipif(not NODE, reason="Node.js absent : l'interface ne peut pas être exécutée ici")


def _table(name: str, lang: str, part: str) -> dict:
    s = SRC[SRC.index(f"const {name} = {{"):]
    s = s[s.index(f'"{lang}": {{'):]
    s = s[s.index(f"{part}: {{") + len(part) + 2:]
    return json.JSONDecoder().raw_decode(re.sub(r",\s*\}", "}", s[:s.index("\n}")] + "\n}", count=1) if part != "P" else s)[0]


def test_meme_textes_dans_chaque_langue():
    for name, parts, langs in (("I18N_X", "TP", LANGS), ("I18N_Y", "TPMH", ("en", *LANGS))):
        for part in parts:
            ref = set(_table(name, langs[0], part))
            assert ref
            for lang in langs[1:]:
                assert set(_table(name, lang, part)) == ref, (name, part, lang)


def test_nombres_et_balises():
    for name, langs in (("I18N_X", LANGS), ("I18N_Y", ("en", *LANGS))):
        for lang in langs:
            for fr, tr in _table(name, lang, "T").items():
                assert tr.strip() and fr.count("#") == tr.count("#"), (lang, fr, tr)
                # « 5 % en 3 mois » ne doit jamais devenir « 3 % en 5 mois »
                pct = lambda s: [i for i, m in enumerate(re.finditer("#", s)) if s[m.end():m.end() + 2].lstrip("  ").startswith("%")]  # noqa: E731
                assert pct(fr) == pct(tr), (lang, fr, tr)
    for lang in ("en", *LANGS):
        for fr, tr in _table("I18N_Y", lang, "M").items():
            assert tr.strip() and re.findall(r"\{\d\}", fr) == sorted(re.findall(r"\{\d\}", tr)), (lang, fr, tr)
        for fr, tr in _table("I18N_Y", lang, "H").items():
            assert sorted(re.findall(r"<[^>]+>", fr)) == sorted(re.findall(r"<[^>]+>", tr)), (lang, fr)


def _node(tmp_path, rows, *mode) -> dict:
    f = tmp_path / "textes.json"
    f.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    r = subprocess.run([NODE, str(Path(__file__).with_name("textes.mjs")), str(ROOT / "web"), str(f), *mode], capture_output=True, timeout=120)
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")[-2000:]
    return json.loads(r.stdout.decode("utf-8"))


def _server_texts() -> list:
    """Chaînes du serveur, sans les commentaires ; chaque {…} d'un texte composé devient un trou."""
    out = []
    for f in sorted(ROOT.rglob("*.py")):
        tree, skip = ast.parse(f.read_text(encoding="utf-8")), set()
        for n in ast.walk(tree):
            body = getattr(n, "body", None)
            if isinstance(body, list) and body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
                skip.add(id(body[0].value))
            if isinstance(n, ast.JoinedStr):
                skip.update(map(id, n.values))
        name = f.relative_to(ROOT).as_posix()
        if name in ("releves.py", "brokers.py", "recurrents.py", "commerces.py", "prenoms.py", "classement.py"):      # colonnes et libellés des banques, enseignes, prénoms : jamais affichés
            skip.update(id(x) for n in tree.body if isinstance(n, ast.Assign) for x in ast.walk(n))
        shown = {id(x) for n in ast.walk(tree) if isinstance(n, ast.Raise) for x in ast.walk(n)}       # messages d'erreur : affichés tels quels
        for n in ast.walk(tree):
            if isinstance(n, ast.JoinedStr):
                out.append([name, "".join(v.value if isinstance(v, ast.Constant) else "\x01" for v in n.values), id(n) in shown])
            elif isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in skip and (" " in n.value.strip() or n.value[:1].isupper()):
                out.append([name, n.value, id(n) in shown or name == "pays.py"])
    return out + [["classement.py", i.name, True] for i in ITEMS.values()]


@avec_node
def test_aucun_texte_oublie(tmp_path):
    """Un texte ajouté en français doit être traduit (web/i18n.js), ou rangé dans textes_ignores.txt s'il n'est jamais montré."""
    lines = Path(__file__).with_name("textes_ignores.txt").read_text(encoding="utf-8").splitlines()
    skip = [tuple(x.split(" | ", 1)) for x in lines if x and not x.startswith("#")]
    # les phrases de l'analyse sont composées de morceaux : elles ont leur propre test, plus bas
    rows = [r for r in _server_texts() if r[0] not in ("analyse/avis.py", "analyse/fonds.py")]
    used, left = set(), {}
    for lang, found in _node(tmp_path, rows).items():
        for f, t, _ in found:
            hit = next((k for k in skip if k[0] == f and t.startswith(k[1])), None)
            used.add(hit) if hit else left.setdefault(f"{f} | {t}", []).append(lang)
    assert not left, "sans traduction :\n" + "\n".join(f"  {t}  ({', '.join(ls)})" for t, ls in left.items())
    assert not set(skip) - used, f"à retirer de textes_ignores.txt : {sorted(set(skip) - used)}"


NOTIFS = """Accord de Zorglub Banque à renouveler|Il a pris fin : tes comptes ne se mettent plus à jour.
Il prend fin aujourd'hui. Renouvelle-le pour que tes comptes restent à jour.|Il prend fin demain. Renouvelle-le pour que tes comptes restent à jour.
Il prend fin dans 3 jours. Renouvelle-le pour que tes comptes restent à jour.|Soldes à mettre à jour
Zorglub : pas de nouveau solde depuis plus de 30 jours.|Zorglub, Zut, Zaza et 2 autre(s) : pas de nouveau solde depuis plus de 30 jours.
Le cours est passé au-dessus de 120,50 EUR.|Le cours est passé en dessous de 50 000,00 EUR.|Budget atteint : Courses|Budget bientôt atteint : Zorglub
1 120,00 € dépensés ce mois-ci, pour un budget de 100,00 €.|Objectif atteint|Zorglub : 5 000,00 € réunis sur 5 000,00 €.|Impôts : aujourd'hui|Impôts : demain
Impôts : dans 3 jours|Date limite de la déclaration en ligne (date estimée).|Achat régulier aujourd'hui|Achat régulier demain|L'avis passe de « Attendre » à « Investir ».
Fiche de paye ajoutée|03/2026 : lue dans ton dossier.|Les notifications fonctionnent.|Banque reliée. Tu peux fermer cet onglet et revenir dans Finanza.
La banque n'a pas donné son accord.|Ouvrir Finanza|Paye du mois|À virer : Zorglub 100 €, Zut 20 €.|Dépense planifiée|Pneus zut, 5 janvier : 200 €, déjà de côté.
Zorglub, 1er mars 2028 : 1 200 €, il manque 300 €.|Bilan de la semaine|Patrimoine : 5 000 €, +200 € en 7 jours.|Patrimoine : 5 000 €.|Paye du mois : encore 200 € à mettre de côté.
Paye demain : 500 € à mettre de côté.|Paye dans 6 jours : 500 € à mettre de côté.|Zorglub : il reste 20 € pour 3 jours.|Zorglub : budget dépassé de 10 €.|Coussin de sécurité : 500 € sur 3 000 €.
Résultats de Zorglub : 5 août.|Patrimoine : 5 000 €, −200 € en 7 jours. Paye demain : 500 € à mettre de côté. Zut, 31 décembre : 80 €, déjà de côté. Résultats de Zorglub : 14 février.
Abonnement plus cher|Zorglub : 15,99 € au lieu de 13,49 €.|Liaison à vérifier : Zorglub|Cryptos reçues|Cryptos sorties""".replace("\n", "|").split("|")


@avec_node
def test_notifications_dans_la_langue_choisie(tmp_path):
    """Le serveur traduit ses notifications tout seul : mêmes mots que l'interface, qui les affiche aussi dans Réglages › Alertes."""
    plain = ["Zorglub : 50 EUR.", "ZZZ : 120,50 USD", "+3,2 %"]                                # rien à traduire : reste tel quel
    for lang, out in _node(tmp_path, NOTIFS + plain, "tr").items():
        for fr, js in zip(NOTIFS + plain, out):
            assert langue.tr(fr, lang) == js, (lang, fr)
            assert (js != fr) == (fr not in plain), (lang, fr)
    assert langue.tr(NOTIFS[0], "fr") == NOTIFS[0] and langue.tr("", "de") == ""


def _prices(rnd, n, mu, sg) -> Prices:
    p, c, d0 = Prices(), 100.0, dt.date(2026, 6, 1) - dt.timedelta(days=int(n * 1.45))
    for i in range(n):
        c = max(.5, c * (1 + rnd.gauss(mu, sg)))
        p.dates.append((d0 + dt.timedelta(days=int(i * 1.45))).isoformat())
        p.close.append(c); p.high.append(c); p.low.append(c)
    return p


@avec_node
def test_phrases_de_l_analyse(tmp_path):
    """Des centaines de sociétés et de fonds inventés : chaque phrase que l'avis peut écrire existe dans les six langues."""
    rnd, seen, num = random.Random(3), {}, re.compile(r"\d+(?:[  \u202f.,]\d+)*")
    r = lambda a, b: rnd.uniform(a, b) if rnd.random() < .92 else None  # noqa: E731
    bench = [_prices(rnd, 1300, rnd.uniform(-.0006, .0008), .01) for _ in range(6)]

    def keep(o):
        texts = [x["text"] for q in o["pillars"] for x in q["lines"]] + o["change_mind"] + [q["name"] for q in o["pillars"]]
        texts += o["thesis"].get("pourquoi", []) + o["thesis"].get("risques", []) + [o["decision"]]
        p = o["points"]
        if p:
            texts += [p["label"], *p["items"]]
        else:                                       # la réponse, sans son premier mot (« Non. », déjà donné par la pastille)
            texts += re.split(r"(?<=[.?]) (?=\S)", re.sub(r"^(Oui|Non|Pas maintenant)\. ", "", o["headline"]))
        if o["horizon"]:
            texts.append(f"horizon {o['horizon']}")
        for t in texts:
            seen.setdefault(num.sub("#", t), t)

    for _ in range(700):
        good = rnd.random() < .4
        p = _prices(rnd, rnd.choice((40, 180, 520, 1300)), rnd.uniform(.0003, .002) if good else rnd.uniform(-.0015, .0015), rnd.uniform(.008, .03))
        ys = [YearData(year=f"{2025 - i}-12", revenue=100 * (rnd.uniform(.7, .95) if good else rnd.uniform(.8, 1.2)) ** i, operating_income=r(5, 35) if good else r(-8, 30),
                       net_income=r(5, 25) if good else r(-10, 20), total_debt=r(0, 90), cash=r(0, 50), fcf=r(1, 20) if good else r(-5, 15)) for i in range(rnd.choice((1, 3, 4, 4)))]
        f = Fundamentals(ticker="ZZZ", name="Zorglub", price=p.close[-1], market_cap=rnd.choice((5e8, 1.6e9, 5e9, 5e10, 5e11, None)), years=ys)
        pro = {"forward_pe": r(3, 45), "growth_next_pct": r(8, 45) if good else r(-20, 40), "eps_chg_90d_1y": r(1, 12) if good else r(-12, 12), "rev_net_30d": r(-1, 1),
               "rev_up_30d": 4, "rev_down_30d": 2, "surprise_avg_pct": r(-8, 12), "bank_net": r(-1, 1), "bull_share": r(.2, .95), "short_pct": r(0, .2),
               "bank_actions_30d": {"upgrades": 1, "target_raises": 3, "downgrades": 0, "target_cuts": 2}, "days_to_earnings": rnd.choice((None, 0, 1, 3, 40))}
        keep(avis.judge(f, p, rnd.choice(bench), {"grade": rnd.choice(("solide", "correct", "fragile", "non évaluable"))}, pro,
                        ctx={"regime": {"state": rnd.choice(("Favorable", "Prudent", "Défensif"))}}))
    for _ in range(300):
        keep(fonds.judge_fund(rnd.choice(("ETF", "MUTUALFUND", "CRYPTOCURRENCY")), rnd.choice(("Zorglub World", "Zorglub 2x Leveraged")),
                              _prices(rnd, rnd.choice((90, 400, 800, 1300)), rnd.uniform(-.001, .0015), rnd.uniform(.004, .05)), rnd.choice(bench), r(.0005, .02),
                              {"state": rnd.choice(("Favorable", "Prudent", "Défensif"))}))
    texts = sorted(seen.values())
    assert len(texts) > 80
    fr = re.compile(r"[éèêàçùûôî]|\b(le|la|les|des|du|une|un|et|sur|pour|dans|avec|jours?|mois|est|pas|depuis|par|qui|que|ans?|sans|en|ou)\b", re.I)
    for lang, out in _node(tmp_path, texts, "tr").items():
        left = [t for t, x in zip(texts, out) if x == t and fr.search(t) or lang == "en" and re.search(r"[éèêàçùûôî]|\b(sur|par|les|des|une|pour)\b", x)]
        assert not left, (lang, left)


OBSERVE = r"""
const fs = require("fs"), vm = require("vm"), [web, lang] = process.argv.slice(2);
const file = [], nodes = JSON.parse(process.argv[4]).map((t) => ({ v: t, n: 0, nodeType: 3, parentNode: { nodeName: "P" }, parentElement: { closest: () => null, nodeName: "P" },
  get nodeValue() { return this.v; }, set nodeValue(x) { this.v = x; this.n++; file.push(this); } }));
let cb = null;
const ctx = { localStorage: { getItem: () => lang, setItem() {} }, NodeFilter: { SHOW_TEXT: 4, SHOW_ELEMENT: 1 }, Intl, Date, console,
  MutationObserver: class { constructor(f) { cb = f; } observe() {} },
  document: { title: "", documentElement: {}, addEventListener() {}, body: { nodeType: 1 }, createTreeWalker: () => { let i = 0; return { nextNode: () => nodes[i++] || null }; } } };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(web + "/i18n.js", "utf8"), ctx);
for (let i = 0; file.length && i < 200; i++) cb([{ type: "characterData", target: file.shift(), addedNodes: [] }]);
console.log(JSON.stringify(nodes.map((x) => [x.v, x.n])));
"""


@avec_node
def test_espaces_francais_sans_boucle(tmp_path):
    """Chaque réécriture d'un texte rappelle l'observateur : un texte déjà juste ne doit pas être réécrit, sinon la page se fige."""
    f = tmp_path / "observe.cjs"
    f.write_text(OBSERVE, encoding="utf-8")
    textes = ["•••• €", "Montant en €", "12,50 €", "Solde : 5 %", "« Bonjour » !", "Rien à faire"]
    r = subprocess.run([NODE, str(f), str(ROOT / "web"), "fr", json.dumps(textes)], capture_output=True, timeout=60)
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")[-1500:]
    out = json.loads(r.stdout.decode("utf-8"))
    assert [n for _, n in out] == [0, 0, 1, 1, 1, 0]
    assert [t for t, _ in out][2:5] == ["12,50\u00a0€", "Solde\u00a0: 5\u00a0%", "«\u00a0Bonjour\u00a0»\u00a0!"]
