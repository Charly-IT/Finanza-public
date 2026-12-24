import json
import time
import urllib.error
from concurrent.futures import ThreadPoolExecutor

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
    assert lg.get("stock", "OKLO") and "parqet" in calls[-1] and "OKLO" in calls[-1]        # logo périmé au premier service : on prend l'autre


def _coingecko(calls, busy, images):
    """Faux CoinGecko : l'API peut refuser (429), les images répondent toujours."""
    def fetch(url):
        calls.append(url)
        if "api.coingecko.com" in url:
            time.sleep(0.02)
            if busy[0]:
                raise urllib.error.HTTPError(url, 429, "trop de demandes", {}, None)
            return json.dumps([{"id": i, "image": u} for i, u in images.items()]).encode(), "application/json"
        return b"PNG", "image/png"
    return fetch


def test_grandes_cryptos_meme_quand_coingecko_refuse(tmp_path):
    from finanza.sources import COINS
    calls, img = [], (b"PNG", "image/png")
    lg = Logos(Database(str(tmp_path / "c.db")), _coingecko(calls, [True], {}))
    assert all(lg.get("crypto", c) == img for c in (*COINS, "dogecoin", "litecoin")) and lg.get("stock", "XRP-EUR") == img
    assert not [c for c in calls if "api.coingecko.com" in c]                                # aucune demande au service limité


def test_autres_cryptos_partagent_une_demande(tmp_path):
    ids = ["tron", "stellar", "monero", "near", "aptos", "sui"]
    calls, busy, img = [], [True], (b"PNG", "image/png")
    db = Database(str(tmp_path / "d.db"))
    lg = Logos(db, _coingecko(calls, busy, {i: f"https://coin-images.coingecko.com/coins/images/9/large/{i}.png" for i in ids} | {"pirate": "https://ailleurs.example/x.png"}))
    api = lambda: sum("api.coingecko.com" in c for c in calls)  # noqa: E731
    with ThreadPoolExecutor(6) as ex:
        assert list(ex.map(lambda i: lg.get("crypto", i), ids)) == [None] * 6 and api() == 1   # service saturé : une seule demande, puis on attend
    busy[0] = False
    db.cache_clear("coin_images:wait")                                                       # une minute plus tard
    with ThreadPoolExecutor(6) as ex:
        assert list(ex.map(lambda i: lg.get("crypto", i), ids)) == [img] * 6 and api() == 2    # l'absence n'a pas été retenue ; une demande pour les six
    assert lg.get("crypto", "pirate") is None and not [c for c in calls if "ailleurs" in c]   # une image hors de CoinGecko est refusée
