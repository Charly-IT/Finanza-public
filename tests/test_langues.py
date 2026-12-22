"""Traductions : chaque langue est complète, et les nombres gardent leur place (ils sont replacés dans l'ordre du français)."""
import json
import re
from pathlib import Path

SRC = (Path(__file__).parents[1] / "src" / "finanza" / "web" / "i18n.js").read_text(encoding="utf-8").replace("\r\n", "\n")
LANGS = ("es", "de", "it", "pt", "nl")


def _table(name: str, lang: str, part: str) -> dict:
    s = SRC[SRC.index(f"const {name} = {{"):]
    s = s[s.index(f'"{lang}": {{'):]
    s = s[s.index(f"{part}: {{") + len(part) + 2:]
    return json.JSONDecoder().raw_decode(re.sub(r",\s*\}", "}", s[:s.index("\n}")] + "\n}", count=1) if part != "P" else s)[0]


def test_meme_textes_dans_chaque_langue():
    for name, parts, langs in (("I18N_X", "TP", LANGS), ("I18N_Y", "TPH", ("en", *LANGS))):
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
        for fr, tr in _table("I18N_Y", lang, "H").items():
            assert sorted(re.findall(r"<[^>]+>", fr)) == sorted(re.findall(r"<[^>]+>", tr)), (lang, fr)
