from finanza.exchanges import Exchanges


def test_okx_kucoin_bitstamp():
    seen = {}

    def http(method, url, headers, body=None):
        seen[url.split("/")[2]] = headers
        if "okx" in url:
            return 200, {"code": "0", "data": [{"details": [{"ccy": "BTC", "cashBal": "0.5"}, {"ccy": "EUR", "cashBal": "100"}]}]}
        if "kucoin" in url:
            return 200, {"code": "200000", "data": [{"currency": "ETH", "balance": "2"}, {"currency": "ETH", "balance": "1"}]}
        if "bitstamp" in url:
            return 200, [{"currency": "xrp", "total": "50"}, {"currency": "btc", "total": "0"}]
        raise AssertionError(url)

    ex = Exchanges(http)
    c = {"key": "k", "secret": "s", "passphrase": "p"}
    assert ex.balances("okx", c) == [("BTC", 0.5), ("EUR", 100.0)]
    assert ex.balances("kucoin", c) == [("ETH", 3.0)]
    assert ex.balances("bitstamp", c) == [("XRP", 50.0)]
    assert seen["www.okx.com"]["OK-ACCESS-PASSPHRASE"] == "p"
    assert seen["api.kucoin.com"]["KC-API-PASSPHRASE"] != "p"          # phrase signée, jamais envoyée en clair
