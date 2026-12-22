import urllib.error

from finanza.db import Database
from finanza.logos import Logos


def test_logo_garde_et_absent(tmp_path):
    calls = []

    def fetch(url):
        calls.append(url)
        if "ZZZ" in url:
            raise urllib.error.HTTPError(url, 404, "absent", {}, None)
        if "markets" in url:
            return b'[{"image": "https://img.example/btc.png"}]', "application/json"
        return b"PNG", "image/png"

    lg = Logos(Database(str(tmp_path / "f.db")), fetch)
    assert lg.get("stock", "AAPL") == (b"PNG", "image/png")
    assert lg.get("stock", "AAPL") == (b"PNG", "image/png") and len(calls) == 1      # gardé sur le PC
    assert lg.get("crypto", "bitcoin") == (b"PNG", "image/png")
    assert lg.get("stock", "ZZZ") is None and lg.get("stock", "ZZZ") is None
    assert sum("ZZZ" in c for c in calls) == 1                                           # absence retenue
    assert lg.get("stock", "../etc") is None and lg.get("crypto", "Bad Id") is None       # symboles refusés


def test_source_logos_et_mise_a_niveau(tmp_path):
    from finanza import defaults
    db = Database(str(tmp_path / "g.db"))
    lg = Logos(db, lambda url: (b"PNG", "image/png"), enabled=lambda: False)
    assert lg.get("stock", "AAPL") is None                                              # source désinstallée : rien n'est demandé
    lg2 = Logos(db, lambda url: (b"PNG", "image/png"))
    assert lg2.get("isin", "IE00B4L5Y983") == (b"PNG", "image/png")
    db.kv_set("sources", {"yahoo": {"installed": 1}, "koios": {}})
    defaults.upgrade(db)
    st = db.kv_get("sources")
    assert st["logos"]["installed"] and "installed" not in st["koios"]                   # désinstallée reste désinstallée


def test_indices_prennent_le_logo_de_leur_editeur(tmp_path):
    calls = []
    lg = Logos(Database(str(tmp_path / "i.db")), lambda url: (calls.append(url), (b"PNG", "image/png"))[1])
    for idx, co in (("^FCHI", "ENX.PA"), ("CW8.PA", "MSCI"), ("^IXIC", "NDAQ")):
        assert lg.get("stock", idx) == (b"PNG", "image/png") and calls[-1].endswith(f"/{co}.png")
    assert lg.get("stock", "^INCONNU") is None and len(calls) == 3                        # rien n'est demandé pour un indice sans logo connu
