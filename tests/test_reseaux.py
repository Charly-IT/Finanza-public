from finanza.db import Database
from finanza.sources import Sources, CHAINS
from finanza.accounts import _address


def test_nouveaux_reseaux(tmp_path):
    def get(url, body=None):
        if "base.org" in url:
            assert body["method"] == "eth_getBalance"
            return {"result": hex(int(1.5e18))}
        if "litecoinspace" in url:
            return {"chain_stats": {"funded_txo_sum": 300_000_000, "spent_txo_sum": 100_000_000}, "mempool_stats": {}}
        if "koios" in url:
            return [{"balance": "2500000"}]
        raise AssertionError(url)
    db = Database(str(tmp_path / "f.db"))
    db.kv_set("sources", {s: {"installed": 1} for s in ("evm", "litecoinspace", "koios")})
    s = Sources(db, get)
    a = "0x" + "ab" * 20
    assert s.evm_balance("base", a) == 1.5
    assert s.ltc_balance("ltc1q" + "a" * 38) == 2.0
    assert s.ada_balance("addr1" + "q" * 98) == 2.5
    assert _address({"chain": "base", "addr": a}) == {"chain": "base", "addr": a}
    assert _address({"addr": "addr1" + "q" * 98})["chain"] == "ada"
    assert {"base", "arbitrum", "bsc", "polygon", "ltc", "ada"} <= set(CHAINS)
