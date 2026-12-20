"""Import des positions exportées par un courtier."""
import base64

from finanza.brokers import read_positions
from tests.test_sources import _c

BOURSO = """Libellé;ISIN;Quantité;Cours;PRU;Valorisation;+/- value
AMUNDI MSCI WORLD;LU1681043599;12;706,88;520,00;8 482,56;2 242,56
AIR LIQUIDE;FR0000120073;4;182,18;168,50;728,72;54,72
Espèces;;1;;;153,20;
""".encode("cp1252")

DEGIRO = """Produit,Symbole/ISIN,Quantité,Clôture,Devise locale,Valeur en EUR
APPLE INC,US0378331005,3,"337,76",USD,"866,05"
CASH & CASH FUND & FTX CASH (EUR),,,,EUR,"12,40"
""".encode("utf-8")

IBKR = """Symbol,Description,Quantity,Cost Basis,Close Price
VWCE,VANGUARD FTSE ALL-WORLD,10,1050.00,140.2
""".encode("utf-8")


def test_formats():
    b = read_positions(BOURSO)
    assert b["rows"] == [{"name": "AMUNDI MSCI WORLD", "isin": "LU1681043599", "symbol": "", "qty": 12, "pru": 520.0},
                         {"name": "AIR LIQUIDE", "isin": "FR0000120073", "symbol": "", "qty": 4, "pru": 168.5}]
    d = read_positions(DEGIRO)["rows"]
    assert d == [{"name": "APPLE INC", "isin": "US0378331005", "symbol": "", "qty": 3, "pru": None}]
    i = read_positions(IBKR)["rows"]
    assert i[0]["symbol"] == "VWCE" and i[0]["pru"] == 105.0


def test_apercu(tmp_path):
    c = _c(tmp_path)
    c.post("/api/sources/yahoo")
    r = c.post("/api/positions/preview", json={"data": base64.b64encode(BOURSO).decode()}).json()
    assert r["rows"][0]["symbol"] == "CW8.PA" and r["rows"][0]["pru"] == 520
    assert c.post("/api/positions/preview", json={"data": base64.b64encode(b"rien;du;tout\n1;2;3").decode()}).status_code == 422
