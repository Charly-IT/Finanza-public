"""Fiches de paye : lecture des PDF (France, Belgique, Luxembourg, Suisse, Allemagne, Autriche, Espagne, Italie, Portugal,
Pays-Bas, Royaume-Uni, Irlande, États-Unis, Canada) et suivi du salaire.

Le PDF est lu puis gardé sur ce PC, à côté de la base : seuls les montants suivent le compte. Une fiche scannée (image) n'a pas
de texte : ses montants se saisissent à la main.

Documents › Finanza › Fiches de paye : ce que l'utilisateur y dépose s'ajoute tout seul, et ce qui n'a pas pu être lu est dit sur
la page Paie. Un autre dossier peut être surveillé aussi (Téléchargements) ; là, les PDF qui ne sont pas des fiches de paye sont
ignorés et rien n'en est gardé. Finanza ne déplace, ne modifie et ne supprime jamais un fichier."""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import io
import re
import secrets
import threading
import time
import unicodedata
from itertools import islice
from pathlib import Path
from typing import Optional

from . import __version__
from .accounts import _amount, _name
from .db import atomic
from .langue import tr
from .watch import _folder, documents, downloads

KEY = "paie"
MAX_FILE = 8_000_000
MAX_SLIPS = 1200
FIELDS = ("gross", "net", "tax", "paid")         # brut, net avant impôt, impôt retenu, net versé
SOCIAL = "social"                                # France : montant net social, celui que retient la Caf
TWICE = "Cette fiche est déjà enregistrée."
TRIES = 3                                        # un fichier encore en cours de copie se lit au passage suivant
SKIP = (".ini", ".db", ".tmp", ".part", ".crdownload", ".lnk")

# Mots des fiches de paye, sans accents ni majuscules. L'ordre compte : du plus précis au plus vague.
WORDS = {
    "gross": (r"salaire brut", r"total brut", r"remuneration brute", r"brut total", r"gesamtbrutto", r"gesamt-?brutto", r"bruttolohn", r"bruttobezug", r"steuerbrutto",
              r"total devengad[oa]s?", r"total devengos", r"totale competenze", r"retribuzione lorda", r"total (?:de )?abonos", r"total iliquido", r"vencimento iliquido",
              r"bruto ?loon", r"bruto ?salaris", r"totaal bruto", r"total gross pay", r"gross pay", r"gross salary", r"gross earnings", r"total earnings", r"\bbrut\b", r"\bbrutto\b"),
    "net": (r"net a payer avant", r"net avant impot", r"net imposable avant", r"montant net social"),
    "social": (r"montant net social", r"net social"),
    "tax": (r"preleve a la source", r"prelevement a la source", r"precompte professionnel", r"bedrijfsvoorheffing", r"impot a la source", r"quellensteuer", r"lohnsteuer(?!klasse|bescheinigung)",
            r"retencion i\.?r\.?p\.?f", r"tributacion i\.?r\.?p\.?f", r"\bi\.?r\.?p\.?f\b", r"ritenut[ae] irpef", r"irpef nett[ao]", r"retencao irs", r"\birs\b", r"loonheffing", r"loonbelasting",
            r"\bpaye tax\b", r"\bpaye\b", r"income tax", r"federal (?:income )?(?:tax|withholding)", r"fed(?:eral)? withholding", r"impot federal"),
    "paid": (r"net paye", r"net a payer(?! avant)", r"net verse", r"a verser sur", r"auszahlungsbetrag", r"auszahlung", r"uberweisung", r"nettolohn", r"netto-?verdienst", r"nettobezug",
             r"liquido (?:total )?a percibir", r"total liquido", r"liquido a receber", r"valor liquido", r"netto (?:in busta|del mese|a pagare)", r"totale netto", r"netto da pagare",
             r"netto te betalen", r"uit te betalen", r"netto ?loon", r"netto ?salaris", r"take home pay", r"net pay", r"net salary", r"net payment", r"salaire net", r"paie nette", r"\bnetto\b"),
}
NOT = {"social": ("cumul", "annuel"), "gross": ("net ", "base", "taux", "cumul", "ytd", "year to date"), "net": ("cumul",), "tax": ("avant", "taux", "csg", "crds", "ytd", "base ", "imponibile", "number", "code"),
       "paid": ("avant", "social", "imposable", "cumul", "ytd", "year to date")}
PROOF = re.compile(r"bulletin de (?:paie|paye|salaire)|fiche de (?:paie|paye|salaire)|decompte de salaire|loonbrief|loonstrook|loonspecificatie|salarisstrook|salarisspecificatie|"
                   r"entgeltabrechnung|gehaltsabrechnung|lohnabrechnung|verdienstabrechnung|lohnausweis|nomina|recibo de salarios|recibo de vencimento|busta paga|cedolino|prospetto paga|"
                   r"pay ?slip|payroll|pay ?stub|pay statement|earnings statement|talon de paie|net a payer|cotisations salariales")
MONTHS = {n: i + 1 for names in (
    "janvier fevrier mars avril mai juin juillet aout septembre octobre novembre decembre",
    "january february march april may june july august september october november december",
    "januar februar marz april mai juni juli august september oktober november dezember",
    "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre",
    "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre",
    "janeiro fevereiro marco abril maio junho julho agosto setembro outubro novembro dezembro",
    "januari februari maart april mei juni juli augustus september oktober november december",
    "jan feb mar apr may jun jul aug sep oct nov dec") for i, n in enumerate(names.split())}
# « 1 190,51 », « 1.190,51 », « 1,190.51 », « 1'190.50 », « 1190.51 » ; les taux à 4 décimales sont ignorés
AMT = re.compile(r"(?<![\d.,'])-?\d{1,3}(?:[ .,'\u2019\u00a0\u202f]\d{3})*[.,]\d{2}(?!\d)|(?<![\d.,'])-?\d+[.,]\d{2}(?!\d)")


def _plain(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower().replace("’", "'").replace("ß", "ss"))
    return re.sub(r"\s+", " ", "".join(c for c in s if not unicodedata.combining(c)))


def _num(s: str) -> float:
    s = re.sub(r"[\s'\u2019\u00a0\u202f]", "", s)
    whole, dec = re.fullmatch(r"(-?[\d.,]*?)[.,](\d{2})", s).groups()
    return float(re.sub(r"[.,]", "", whole or "0") + "." + dec)


def pdf_text(raw: bytes) -> list[str]:
    if not raw.startswith(b"%PDF"):
        raise ValueError("Ce fichier n'est pas un PDF.")
    import logging
    import pypdf
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    try:
        r = pypdf.PdfReader(io.BytesIO(raw))
        if r.is_encrypted and not r.decrypt(""):
            raise ValueError("PDF protégé par un mot de passe : enregistre-le sans protection puis réessaie.")
        return [p.extract_text(extraction_mode="layout") or "" for p in r.pages[:12]]
    except ValueError:
        raise
    except Exception:                                    # noqa: BLE001  PDF abîmé
        raise ValueError("PDF illisible.")


def _all(lines: list[str], field: str) -> list[float]:
    """Tous les montants de la première ligne reconnue (base, taux, montant du mois, cumul de l'année…)."""
    for p in WORDS[field]:
        rx = re.compile(p)
        for i, ln in enumerate(lines):
            n = _plain(ln)
            m = rx.search(n)
            if m and not any(x in n[max(0, m.start() - 25):m.end() + 12] for x in NOT[field]):
                pos = AMT.findall(ln) or (AMT.findall(lines[i + 1]) if i + 1 < len(lines) else [])
                if pos:
                    return [round(abs(_num(x)), 2) for x in pos]
    return []


def _find(lines: list[str], field: str) -> Optional[float]:
    for p in WORDS[field]:
        rx = re.compile(p)
        for i, ln in enumerate(lines):
            n = _plain(ln)
            m = rx.search(n)
            if not m or any(x in n[max(0, m.start() - 25):m.end() + 12] for x in NOT[field]):
                continue
            pos = AMT.findall(ln)
            if not pos and i + 1 < len(lines):           # montant parfois sur la ligne du dessous
                pos = AMT.findall(lines[i + 1])
            vals = [abs(_num(x)) for x in pos]
            if field in ("gross", "paid") and re.search(r"gross|earnings|net pay|take home", n) and len(vals) > 1:
                vals = vals[:1]                          # fiches anglophones : montant du mois puis cumul de l'année
            if vals and (vals[-1] or field == "tax"):
                return round(vals[-1], 2)
    return None


def _month(text: str) -> Optional[str]:
    low = _plain(text)
    m = re.search(r"\b\d{1,2}[/.-](\d{1,2})[/.-](20\d{2})\s*(?:au|a|bis|al|t/m|tot|to|-|–)\s*\d{1,2}[/.-](\d{1,2})[/.-](20\d{2})", low)
    if m and 1 <= int(m.group(3)) <= 12:
        return f"{m.group(4)}-{int(m.group(3)):02d}"
    m = re.search(r"\b(" + "|".join(sorted(MONTHS, key=len, reverse=True)) + r")\.?,?(?: de| del)? (20\d{2})\b", low)
    if m:
        return f"{m.group(2)}-{MONTHS[m.group(1)]:02d}"
    m = re.search(r"(?<![\d/.-])(0?[1-9]|1[0-2])[/.-](20\d{2})\b", low)
    if m:
        return f"{m.group(2)}-{int(m.group(1)):02d}"
    m = re.search(r"\b(20\d{2})[-/](0[1-9]|1[0-2])\b", low)
    if m:
        return f"{m.group(1)}-{m.group(2)}"
    m = re.search(r"\b\d{1,2}[/.](\d{1,2})[/.](20\d{2})\b", low)
    return f"{m.group(2)}-{int(m.group(1)):02d}" if m and 1 <= int(m.group(1)) <= 12 else None


def _one(text: str) -> dict:
    lines = [x for x in text.splitlines() if x.strip()]
    out = {k: _find(lines, k) for k in FIELDS}
    # une fiche affiche souvent le cumul de l'année à côté du mois : les bons montants sont ceux qui se vérifient (net - impôt = versé)
    every = {k: _all(lines, k) for k in FIELDS}
    hit = next(((n, t, p) for p in every["paid"] for n in every["net"] for t in [*every["tax"], 0.0] if p and abs(n - t - p) < 0.02), None)
    if hit:
        out["net"], out["tax"], out["paid"] = hit[0], hit[1] if every["tax"] else out["tax"], hit[2]
    if out["paid"] and (g := [x for x in every["gross"] if x >= out["paid"]]):
        out["gross"] = min(g)
    out["month"] = _month(text)
    if (v := _find(lines, SOCIAL)):
        out[SOCIAL] = v
    if out["paid"] is None and out["net"] is not None:
        out["paid"] = round(out["net"] - (out["tax"] or 0), 2)
    if out["gross"] and out["paid"] and out["paid"] > out["gross"] * 1.5:            # colonnes mal lues : mieux vaut le dire
        out["doubt"] = True
    return out


def parse(pages: list[str]) -> dict:
    """Un PDF peut contenir plusieurs bulletins du même mois (un par page) : leurs montants s'additionnent."""
    text = "\n".join(pages)
    if len(text.strip()) < 40:
        raise ValueError("Cette fiche est une image : Finanza ne peut pas la lire. Saisis ses montants à la main.")
    if not PROOF.search(_plain(text)):
        raise ValueError("Ce PDF ne ressemble pas à une fiche de paye.")
    each = [x for x in (_one(p) for p in pages if p.strip()) if x["paid"] is not None and x["gross"] is not None]
    if len(each) > 1 and len({(x["paid"], x["gross"]) for x in each}) > 1 and len({x["month"] for x in each}) == 1:
        out = {k: (round(sum(x[k] or 0 for x in each), 2) if any(x[k] is not None for x in each) else None) for k in FIELDS}
        out["month"] = each[0]["month"]
        if all(x.get(SOCIAL) for x in each):
            out[SOCIAL] = round(sum(x[SOCIAL] for x in each), 2)
    else:
        out = _one(text)
    if out["paid"] is None:
        raise ValueError("Le net versé n'a pas été trouvé dans cette fiche : saisis ses montants à la main.")
    return out


def _decode(data) -> bytes:
    try:
        raw = base64.b64decode(data or "", validate=True)
    except Exception:                                    # noqa: BLE001
        raise ValueError("Fichier illisible.")
    if len(raw) > MAX_FILE:
        raise ValueError("Fichier trop gros (8 Mo au plus).")
    return raw


class Payroll:
    def __init__(self, db):
        self.db = db
        self.folder = None if db.path == ":memory:" else Path(db.path).parent / "fiches"
        self.lang = lambda: "fr"
        self.missed = 0                                  # fichiers du dossier que le dernier passage a renoncé à lire
        self._busy = threading.Lock()

    def _st(self) -> dict:
        return {"slips": self.db.kv_get(KEY, None) or []}

    def _watch(self) -> dict:                            # propre à ce PC : jamais synchronisé
        return self.db.kv_get("watch_paie", None) or {"on": False, "folder": ""}

    def _save(self, s: dict) -> None:
        self.db.kv_set(KEY, s["slips"])

    def last_net(self) -> Optional[float]:
        s = sorted((x for x in self._st()["slips"] if x.get("paid")), key=lambda x: x["month"])
        if not s:
            return None
        return round(sum(x["paid"] for x in s if x["month"] == s[-1]["month"]), 2)

    def nets(self) -> list[tuple[str, float]]:
        """(mois, net payé) : de quoi reconnaître la paye parmi les virements reçus. Deux fiches le même mois : chacune, et leur somme."""
        by: dict[str, list[float]] = {}
        for x in self._st()["slips"]:
            if x.get("paid"):
                by.setdefault(x["month"], []).append(x["paid"])
        return [(m, round(v, 2)) for m, l in by.items() for v in {*l, sum(l)}]

    # --- la fiche d'origine, sur ce PC seulement --------------------------------------------------------
    def _file(self, fid: str) -> Optional[Path]:
        return self.folder / f"{fid}.pdf" if self.folder and re.fullmatch(r"f[0-9a-f]{8}", fid or "") else None

    def pdf(self, fid: str) -> bytes:
        p = self._file(fid)
        if not p or not p.is_file():
            raise KeyError(fid)
        return p.read_bytes()

    def state(self) -> dict:
        kept = {p.stem for p in self.folder.glob("f*.pdf")} if self.folder and self.folder.is_dir() else set()
        slips = sorted(self._st()["slips"], key=lambda x: x["month"], reverse=True)
        months: dict = {}
        for x in slips:
            m = months.setdefault(x["month"], {k: 0.0 for k in FIELDS})
            for k in FIELDS:
                m[k] += x.get(k) or 0
        years: dict = {}
        for k, v in months.items():
            y = years.setdefault(k[:4], {"year": k[:4], "months": 0, **{f: 0.0 for f in FIELDS}})
            y["months"] += 1
            for f in FIELDS:
                y[f] = round(y[f] + v[f], 2)
        ser = [{"month": k, **{f: round(x, 2) for f, x in v.items()}} for k, v in sorted(months.items())]
        change = None
        if ser:
            y, m = ser[-1]["month"].split("-")
            old = next((x for x in ser if x["month"] == f"{int(y) - 1}-{m}"), None)
            if old and old["paid"]:
                change = round((ser[-1]["paid"] / old["paid"] - 1) * 100, 1)
        w = self._watch()
        return {"slips": [{**x, "pdf": x["id"] in kept} for x in slips], "series": ser[-60:], "years": sorted(years.values(), key=lambda y: y["year"], reverse=True),
                "last": ser[-1] if ser else None, "change_1y": change, "watch": {"on": w["on"], "folder": w["folder"] or downloads()}, "box": self.box()}

    def add(self, body: dict, auto: bool = False, raw: bytes = b"") -> dict:
        drop = str(body.get("file") or "")
        raw = raw or (self._raw(drop) if drop else _decode(body["data"]) if body.get("data") else b"")
        if raw and b"%PDF" not in raw[:1024]:
            raise ValueError("Fichier illisible.")
        try:
            f = self._file(self._add(body, auto))
        except ValueError as e:
            if drop and str(e) == TWICE:                 # rien à ajouter : le fichier n'attend plus
                self._mark(drop)
            raise
        if drop:
            self._mark(drop)
        if raw and f:
            try:
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_bytes(raw)
            except OSError as e:                         # les montants sont enregistrés : la fiche reste utilisable sans son PDF
                print("paie :", repr(e)[:200])
        return self.state()

    @atomic
    def _add(self, body: dict, auto: bool) -> str:
        m = str(body.get("month") or "")
        if not re.fullmatch(r"20\d{2}-(0[1-9]|1[0-2])", m):
            raise ValueError("Mois invalide (AAAA-MM).")
        if m > dt.date.today().strftime("%Y-%m"):
            raise ValueError("Le mois est dans le futur.")
        r = {"id": "f" + secrets.token_hex(4), "month": m, "employer": _name(body.get("employer")), "auto": auto}
        for k in FIELDS:
            v = body.get(k)
            r[k] = None if v in (None, "") else _amount(v)
            if r[k] is not None and r[k] < 0:
                raise ValueError("Les montants doivent être positifs.")
        if not r["paid"]:
            raise ValueError("Indique le net versé.")
        if body.get(SOCIAL) not in (None, ""):
            r[SOCIAL] = abs(_amount(body[SOCIAL]))
        s = self._st()
        if any(x["month"] == m and x.get("paid") == r["paid"] and x.get("gross") == r["gross"] for x in s["slips"]):
            raise ValueError(TWICE)
        if len(s["slips"]) >= MAX_SLIPS:
            raise ValueError("Trop de fiches enregistrées.")
        s["slips"].append(r)
        self._save(s)
        return r["id"]

    @atomic
    def update(self, fid: str, body: dict) -> dict:
        s = self._st()
        for x in s["slips"]:
            if x["id"] == fid:
                for k in FIELDS:
                    if k in body:
                        x[k] = None if body[k] in (None, "") else _amount(body[k])
                if SOCIAL in body:
                    x.pop(SOCIAL, None)
                    if body[SOCIAL] not in (None, ""):
                        x[SOCIAL] = abs(_amount(body[SOCIAL]))
                if "employer" in body:
                    x["employer"] = _name(body["employer"])
                self._save(s)
                return self.state()
        raise KeyError(fid)

    def delete(self, fid: str) -> dict:
        self._drop(fid)
        f = self._file(fid)
        if f:
            f.unlink(missing_ok=True)
        return self.state()

    @atomic
    def _drop(self, fid: str) -> None:
        s = self._st()
        rest = [x for x in s["slips"] if x["id"] != fid]
        if len(rest) == len(s["slips"]):
            raise KeyError(fid)
        s["slips"] = rest
        self._save(s)

    def read(self, body: dict) -> dict:
        """Lit une fiche sans l'enregistrer : l'utilisateur vérifie les montants, puis valide."""
        return parse(pdf_text(self._raw(str(body["file"])) if body.get("file") else _decode(body.get("data"))))

    # --- le dossier des fiches, dans Documents ------------------------------------------------------
    def box(self) -> dict:
        """Où déposer ses fiches, s'il existe, et les fichiers que Finanza n'a pas su lire."""
        kept = self._watch().get("box")
        p = Path(kept) if kept else documents() / "Finanza" / tr("Fiches de paye", self.lang())
        wait = (self.db.kv_get("watch_paie_box", None) or {}).get("wait", {})
        return {"path": str(p), "ready": bool(kept) and p.is_dir(), "wait": [{"id": k, "name": v["name"], "why": v["why"], "pdf": v["name"].lower().endswith(".pdf")} for k, v in wait.items()]}

    def open_box(self) -> dict:
        p = Path(self.box()["path"])
        try:
            p.mkdir(parents=True, exist_ok=True)
        except OSError:
            raise ValueError("Le dossier n'a pas pu être créé.")
        with self.db.lock:
            self.db.kv_set("watch_paie", {**self._watch(), "box": str(p)})
        self.scan()
        return self.state()

    @staticmethod
    def _drops(box: Path) -> dict[str, Path]:
        """Ce que contient le dossier, sous-dossiers compris : empreinte → fichier."""
        out = {}
        for f in islice(box.rglob("*"), 3000):
            try:
                if f.name.startswith((".", "~")) or f.suffix.lower() in SKIP or not f.is_file():
                    continue
                st = f.stat()
            except OSError:
                continue
            out[hashlib.sha256(f"{f.relative_to(box)}|{st.st_size}|{int(st.st_mtime)}".encode("utf-8", "replace")).hexdigest()[:24]] = f
        return out

    def _raw(self, k: str) -> bytes:
        """Un fichier du dossier, demandé par son empreinte : jamais par un chemin."""
        box = self.box()
        f = self._drops(Path(box["path"])).get(k) if box["ready"] else None
        try:
            if f and f.stat().st_size <= MAX_FILE:
                return f.read_bytes()
        except OSError:
            pass
        raise ValueError("Ce fichier n'est plus dans le dossier.")

    @atomic
    def _mark(self, k: str, wait: Optional[dict] = None, here: Optional[dict] = None) -> None:
        """Note un fichier traité, ou ce qui l'empêche d'être lu. `here` : le contenu du dossier, pour oublier ce qui n'y est plus."""
        b = self.db.kv_get("watch_paie_box", None) or {"seen": {}, "wait": {}}
        if here is not None:
            b = {x: {i: v for i, v in b[x].items() if i in here} for x in ("seen", "wait")}
        if k:
            b["seen"].pop(k, None)
            b["wait"].pop(k, None)
            b["wait" if wait else "seen"][k] = wait or int(time.time())
        self.db.kv_set("watch_paie_box", b)

    def _scan_box(self) -> list[dict]:
        w, added = self._watch(), []
        if "box" not in w and self._st()["slips"]:       # il suit déjà sa paye : son dossier l'attend. S'il le supprime, il ne revient pas
            p = Path(self.box()["path"])
            try:
                p.mkdir(parents=True, exist_ok=True)
            except OSError:
                return []
            with self.db.lock:
                self.db.kv_set("watch_paie", {**self._watch(), "box": str(p)})
        box = self.box()
        if not box["ready"]:
            return []
        files, st = self._drops(Path(box["path"])), self.db.kv_get("watch_paie_box", None) or {"seen": {}, "wait": {}}
        if {*st["seen"], *st["wait"]} - {*files}:
            self._mark("", here=files)
        for k, f in files.items():
            old = st["wait"].get(k) or {"n": 0, "v": __version__}
            if k in st["seen"] or old["n"] >= TRIES and old["v"] == __version__:      # une version plus récente saura peut-être la lire
                continue
            if len(added) >= 60:
                break                                    # la suite au prochain passage
            try:
                if f.suffix.lower() != ".pdf":
                    raise ValueError("Finanza ne lit que les PDF.")
                if f.stat().st_size > MAX_FILE:
                    raise ValueError("Fichier trop gros (8 Mo au plus).")
                raw = f.read_bytes()
                got = parse(pdf_text(raw))
                if not got["month"]:
                    raise ValueError("Le mois n'a pas été trouvé dans cette fiche.")
                if got.get("doubt"):
                    raise ValueError("Les montants lus semblent incohérents.")
                self.add(got, auto=True, raw=raw)
                added.append(got)
            except OSError:
                continue                                 # encore en cours de copie
            except ValueError as e:
                if str(e) != TWICE:
                    n = old["n"] + 1 if old["v"] == __version__ else TRIES
                    self.missed += n == TRIES and old["v"] == __version__
                    self._mark(k, {"name": f.name, "why": str(e), "n": n, "v": __version__})
                    continue
            self._mark(k)
        return added

    # --- dossier surveillé --------------------------------------------------------------------------
    def watch(self, body: dict) -> dict:
        if body.get("skip"):
            self._mark(str(body["skip"])[:24])
            return self.state()
        with self.db.lock:
            w = self._watch()
            if "folder" in body:
                w["folder"] = str(_folder(body["folder"])) if body["folder"] else ""
            if "on" in body:
                w["on"] = bool(body["on"])
            self.db.kv_set("watch_paie", w)
        if w["on"]:
            self.scan()
        return self.state()

    def scan(self) -> list[dict]:
        """Tâche de fond : lit les nouvelles fiches des dossiers. Renvoie celles qui ont été ajoutées."""
        with self._busy:                                 # un seul passage à la fois
            self.missed = 0
            return self._scan_box() + self._scan_other()

    def _scan_other(self) -> list[dict]:
        w = self._watch()
        if not w["on"]:
            return []
        try:
            files = [f for f in Path(w["folder"] or downloads()).iterdir() if f.suffix.lower() == ".pdf" and f.is_file()]
        except OSError:
            return []
        now, added = time.time(), []
        files = sorted((f for f in files if now - f.stat().st_mtime < 400 * 86400 and f.stat().st_size <= MAX_FILE),
                       key=lambda f: f.stat().st_mtime, reverse=True)[:300]
        seen, todo = self.db.kv_get("watch_paie_seen", None) or {}, []
        for f in files:
            st = f.stat()
            k = hashlib.sha256(f"{f.name}|{st.st_size}|{int(st.st_mtime)}".encode()).hexdigest()[:24]     # empreinte : aucun nom gardé
            if k not in seen and now - st.st_mtime > 5:       # laisse finir le téléchargement
                todo.append((k, f))
        for k, f in todo[:40]:
            with self.db.lock:
                seen = {**(self.db.kv_get("watch_paie_seen", None) or {}), k: int(now)}
                self.db.kv_set("watch_paie_seen", dict(sorted(seen.items(), key=lambda x: x[1])[-3000:]))
            try:
                raw = f.read_bytes()
                got = parse(pdf_text(raw))
                if got["month"] and not got.get("doubt"):
                    self.add(got, auto=True, raw=raw)
                    added.append(got)
            except (ValueError, OSError):
                continue                                  # pas une fiche de paye, ou déjà enregistrée
        return added
