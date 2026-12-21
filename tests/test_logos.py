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
