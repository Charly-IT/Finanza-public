"""Sources de données : un catalogue d'API gratuites, sans clé, que l'utilisateur active ou coupe à son gré.

Rien n'est contacté tant qu'une source n'est pas activée. Chaque source dit ce qu'elle apporte et ce qui part de
l'ordinateur (jamais de montant ni de nom). Activer une source fait un premier appel pour vérifier qu'elle répond ;
le suivi (dernier appel réussi, dernière erreur, nombre d'appels) est gardé pour chacune.

Les comptes peuvent être reliés à une source : positions (titre ou crypto + quantité) ou adresse publique suivie en
lecture seule. Leur solde se calcule alors tout seul et s'inscrit dans l'historique."""
from __future__ import annotations

import datetime as dt
import http.client
import json
import re
import socket
import ssl
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Optional

from .db import Database, atomic

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Finanza"
TIMEOUT = 12

CATALOG = (
    {"id": "yahoo", "name": "Yahoo Finance", "category": "Bourse", "site": "finance.yahoo.com",
     "desc": "Cours des actions, ETF, indices et matières premières, partout dans le monde.",
     "gives": ["Valeur de tes PEA et comptes-titres d'après tes positions", "Cours en direct, carte Marchés"],
     "sends": "Les codes des titres et cryptos affichés (ex. CW8.PA)."},
    {"id": "coingecko", "name": "CoinGecko", "category": "Crypto", "site": "coingecko.com",
     "desc": "Cours de plus de 10 000 cryptomonnaies.",
     "gives": ["Valeur de tes portefeuilles crypto d'après tes positions", "Carte Cryptos"],
     "sends": "Les noms des cryptos suivies (ex. bitcoin)."},
    {"id": "hyperliquid", "name": "Hyperliquid", "category": "Crypto", "site": "hyperliquid.xyz",
     "desc": "Cours publics de 30 cryptos, minute par minute. Lecture seule, sans compte.",
     "gives": ["Simulateur crypto, avec de l'argent fictif"], "sends": "Rien de personnel (les cryptos demandées)."},
    {"id": "frankfurter", "name": "Frankfurter", "category": "Devises", "site": "frankfurter.dev",
     "desc": "Taux de change de référence publiés chaque jour par la Banque centrale européenne.",
     "gives": ["Conversion des titres cotés dans une autre devise", "Carte Devises"],
     "sends": "Rien de personnel (les devises demandées)."},
    {"id": "mempool", "name": "mempool.space", "category": "Blockchain", "site": "mempool.space",
     "desc": "Solde d'une adresse Bitcoin publique, en lecture seule.",
     "gives": ["Solde d'un portefeuille Bitcoin suivi automatiquement"], "needs": ["coingecko"],
     "sends": "L'adresse publique suivie. Jamais de clé privée ni de phrase de récupération."},
    {"id": "blockscout", "name": "Blockscout", "category": "Blockchain", "site": "eth.blockscout.com",
     "desc": "Solde d'une adresse Ethereum publique, en lecture seule.",
     "gives": ["Solde d'un portefeuille Ethereum suivi automatiquement"], "needs": ["coingecko"],
     "sends": "L'adresse publique suivie. Jamais de clé privée ni de phrase de récupération."},
    {"id": "solana", "name": "Solana", "category": "Blockchain", "site": "solana.com",
     "desc": "Solde d'une adresse Solana publique (Phantom, Solflare…), en lecture seule.",
     "gives": ["Solde d'un portefeuille Solana suivi automatiquement"], "needs": ["coingecko"],
     "sends": "L'adresse publique suivie. Jamais de clé privée ni de phrase de récupération."},
    {"id": "evm", "name": "Réseaux compatibles Ethereum", "category": "Blockchain", "site": "nœuds publics officiels",
     "desc": "Solde d'une adresse publique sur Base, Arbitrum, Optimism, BNB Chain, Polygon, Avalanche ou Gnosis, en lecture seule.",
     "gives": ["Solde d'un portefeuille MetaMask, Rabby, Trust… suivi automatiquement"], "needs": ["coingecko"],
     "sends": "L'adresse publique suivie. Jamais de clé privée ni de phrase de récupération."},
    {"id": "litecoinspace", "name": "litecoinspace.org", "category": "Blockchain", "site": "litecoinspace.org",
     "desc": "Solde d'une adresse Litecoin publique, en lecture seule.",
     "gives": ["Solde d'un portefeuille Litecoin suivi automatiquement"], "needs": ["coingecko"],
     "sends": "L'adresse publique suivie. Jamais de clé privée ni de phrase de récupération."},
    {"id": "koios", "name": "Koios", "category": "Blockchain", "site": "koios.rest",
     "desc": "Solde d'une adresse Cardano publique (Eternl, Lace, Yoroi…), en lecture seule.",
     "gives": ["Solde d'un portefeuille Cardano suivi automatiquement"], "needs": ["coingecko"],
     "sends": "L'adresse publique suivie. Jamais de clé privée ni de phrase de récupération."},
    {"id": "logos", "name": "Logos", "category": "Logos", "site": "financialmodelingprep.com · coingecko.com · parqet.com",
     "desc": "Logos des actions, ETF et cryptos, récupérés une fois puis gardés sur ce PC.",
     "gives": ["Logo à côté de chaque ligne, marché et crypto"],
     "sends": "Le code du titre, son ISIN ou le nom de la crypto. Jamais de montant."},
    {"id": "feargreed", "name": "Alternative.me", "category": "Crypto", "site": "alternative.me",
     "desc": "Indice de peur et d'avidité du marché crypto, mis à jour chaque jour.",
     "gives": ["Carte Sentiment crypto"], "sends": "Rien de personnel."},
    {"id": "eurostat", "name": "Eurostat", "category": "Économie", "site": "ec.europa.eu/eurostat",
     "desc": "Inflation officielle (indice des prix harmonisé), mois par mois.",
     "gives": ["Carte Inflation"], "sends": "Rien de personnel."},
    {"id": "tresor", "name": "Trésor américain", "category": "Économie", "site": "home.treasury.gov",
     "desc": "Taux des emprunts d'État américains, d'un mois à trente ans.",
     "gives": ["Taux américains, page Marchés"], "sends": "Rien de personnel."},
    {"id": "nasdaq", "name": "Nasdaq", "category": "Économie", "site": "nasdaq.com",
     "desc": "Statistiques économiques, résultats des sociétés et dividendes, jour par jour.",
     "gives": ["Agenda de la semaine"], "sends": "Rien de personnel (les dates demandées)."},
    {"id": "forexfactory", "name": "Forex Factory", "category": "Économie", "site": "forexfactory.com",
     "desc": "Importance et horaire des statistiques de la semaine en cours.",
     "gives": ["Agenda de la semaine"], "sends": "Rien de personnel."},
    {"id": "news", "name": "Google Actualités", "category": "Actualités", "site": "news.google.com",
     "desc": "Titres de l'actualité économique et des sociétés que tu suis, pour un usage personnel.",
     "gives": ["Page Veille", "Carte Veille"], "sends": "Le nom des sociétés suivies ou détenues. Jamais de montant."},
    {"id": "bce", "name": "Banque centrale européenne", "category": "Économie", "site": "data.ecb.europa.eu",
     "desc": "Taux directeur de la BCE (taux de la facilité de dépôt).",
     "gives": ["Carte Taux de la BCE"], "sends": "Rien de personnel."},
)
IDS = tuple(s["id"] for s in CATALOG)

MARKETS = (("^FCHI", "CAC 40"), ("^GSPC", "S&P 500"), ("^IXIC", "Nasdaq"), ("CW8.PA", "MSCI World (CW8)"),
           ("GC=F", "Or"), ("BZ=F", "Pétrole Brent"))
COINS = {"bitcoin": "BTC", "ethereum": "ETH", "solana": "SOL", "binancecoin": "BNB", "ripple": "XRP", "cardano": "ADA"}    # nom CoinGecko → code Yahoo
CURRENCIES = ("USD", "GBP", "CHF", "JPY", "CAD")
BTC_RE = re.compile(r"(bc1[a-z0-9]{20,90}|[13][a-km-zA-HJ-NP-Z1-9]{25,34})")
ETH_RE = re.compile(r"0x[0-9a-fA-F]{40}")
SOL_RE = re.compile(r"[1-9A-HJ-NP-Za-km-z]{32,44}")
LTC_RE = re.compile(r"(ltc1[a-z0-9]{20,90}|[LM3][a-km-zA-HJ-NP-Z1-9]{25,34})")
ADA_RE = re.compile(r"addr1[a-z0-9]{50,120}")
# Réseaux compatibles Ethereum : nœud public officiel (gratuit, sans clé) et crypto native (identifiant CoinGecko)
EVM = {
    "base": ("Base", "https://mainnet.base.org", "ethereum", "ETH"),
    "arbitrum": ("Arbitrum", "https://arb1.arbitrum.io/rpc", "ethereum", "ETH"),
    "optimism": ("Optimism", "https://mainnet.optimism.io", "ethereum", "ETH"),
    "bsc": ("BNB Chain", "https://bsc-dataseed.binance.org", "binancecoin", "BNB"),
    "polygon": ("Polygon", "https://polygon-bor-rpc.publicnode.com", "polygon-ecosystem-token", "POL"),
    "avalanche": ("Avalanche", "https://api.avax.network/ext/bc/C/rpc", "avalanche-2", "AVAX"),
    "gnosis": ("Gnosis", "https://rpc.gnosischain.com", "xdai", "xDAI"),
}
CHAINS = {"btc": ("Bitcoin", "mempool"), "eth": ("Ethereum", "blockscout"), "sol": ("Solana", "solana"),
          **{k: (v[0], "evm") for k, v in EVM.items()}, "ltc": ("Litecoin", "litecoinspace"), "ada": ("Cardano", "koios")}
FNG_FR = {"Extreme Fear": "Peur extrême", "Fear": "Peur", "Neutral": "Neutre", "Greed": "Avidité", "Extreme Greed": "Avidité extrême"}
SYMBOL_RE = re.compile(r"[A-Za-z0-9.^=\-]{1,20}")
COIN_RE = re.compile(r"[a-z0-9\-]{1,60}")


STALE_S = 6 * 3600                  # âge maximal d'une réponse gardée quand le service ne répond plus
STALE_SLOW_S = 30 * 86400           # le même, pour des chiffres qui changent quelques fois par an (taux de la BCE, inflation)
REST_S = 60                         # pause d'un service qui ne répond plus
SLOW = ("bce", "eurostat")
ECB_DATA = "https://data-api.ecb.europa.eu/service/data/FM/B.U2.EUR.4F.KR.DFR.LEV?format=jsondata&lastNObservations=12"
ECB_PAGE = "https://www.ecb.europa.eu/stats/policy_and_exchange_rates/key_ecb_interest_rates/html/index.en.html"
MONTHS = {m: i for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), 1)}
CFA = 655.957                       # franc CFA pour 1 euro : parité fixe officielle
EXOTIC = ("MAD", "XOF")             # devises que ni la BCE ni CoinGecko ne publient : calculées à partir de l'euro


class SourceError(Exception):
    pass


class Unreachable(SourceError):
    """Le service ne répond pas, ou plus : inutile de le redemander tout de suite."""


def _ssl_context() -> ssl.SSLContext:
    """Vérification des certificats par Windows lui-même (truststore) : Windows télécharge à la demande les autorités
    récentes (ex. Sectigo E46 de la BCE) qu'un Python seul ne connaît pas sur un PC neuf."""
    try:
        import truststore
        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except Exception:                                          # noqa: BLE001
        return ssl.create_default_context()


_CTX = _ssl_context()
TRY_S = 4                           # temps laissé à un serveur avant d'essayer le suivant du même service
_GOOD: dict[str, tuple] = {}        # dernier serveur qui a répondu, par service


def _servers(host: str, port: int) -> list[tuple]:
    """Les serveurs d'un service, le dernier qui a répondu d'abord, puis une adresse de chaque sorte (IPv6, IPv4) tour à tour."""
    seen = list(dict.fromkeys(socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)))
    a = [x for x in seen if x[0] == seen[0][0]]
    b = [x for x in seen if x[0] != seen[0][0]]
    mixed = [x for pair in zip(a, b) for x in pair] + a[len(b):] + b[len(a):]
    return sorted(mixed, key=lambda x: x[4] != _GOOD.get(host))[:4]


class _Https(http.client.HTTPSConnection):
    """Un service a souvent plusieurs serveurs. Si l'un accepte la connexion puis se tait, on passe au suivant au lieu d'attendre."""

    def connect(self) -> None:
        if getattr(self, "_tunnel_host", None):
            return super().connect()
        full = self.timeout if isinstance(self.timeout, (int, float)) else TIMEOUT
        todo = _servers(self.host, self.port)
        for i, (fam, kind, proto, _name, addr) in enumerate(todo):
            last = i == len(todo) - 1
            s = socket.socket(fam, kind, proto)
            try:
                s.settimeout(full if last else min(full, TRY_S))
                s.connect(addr)
                s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                self.sock = self._context.wrap_socket(s, server_hostname=self.host)
                self.sock.settimeout(full)
                _GOOD[self.host] = addr
                return
            except ssl.SSLCertVerificationError:            # certificat refusé : ce n'est pas une panne, on s'arrête là
                s.close()
                raise
            except OSError:
                s.close()
                if last:
                    raise


class Https(urllib.request.HTTPSHandler):
    def __init__(self):
        super().__init__(context=_CTX)

    def https_open(self, req):
        return self.do_open(_Https, req, context=self._context)


urllib.request.install_opener(urllib.request.build_opener(Https()))      # toutes les connexions de Finanza passent par là


def _http_json(url: str, body: Optional[dict] = None, text: bool = False):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, "Accept": "application/json",
                                                          **({"Content-Type": "application/json"} if data else {})})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            raw = r.read(20_000_000).decode("utf-8")
            return raw if text else json.loads(raw)
    except urllib.error.HTTPError as e:
        if e.code == 429:
            raise Unreachable("Le service reçoit trop de demandes. Réessaie dans quelques minutes.")
        raise SourceError(f"Le service a répondu {e.code}.")
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        why = getattr(e, "reason", e)
        if isinstance(why, ssl.SSLError):
            raise SourceError("Le certificat de sécurité du service n'a pas pu être vérifié.")
        if isinstance(why, (TimeoutError, socket.timeout)):
            raise Unreachable("Le service n'a pas répondu à temps. Réessaie plus tard.")
        if isinstance(why, socket.gaierror):
            raise Unreachable("Pas de connexion internet (adresse du service introuvable).")
        raise Unreachable("Service injoignable. Réessaie plus tard.")
    except ValueError:
        raise SourceError("Réponse illisible du service.")


class Sources:
    def __init__(self, db: Database, get: Optional[Callable[[str], object]] = None):
        self.db = db
        self.get = get or _http_json            # remplaçable dans les tests
        self._down: dict[str, tuple] = {}       # services qui ne répondent plus : (jusqu'à quand, pourquoi)
        from .exchanges import Exchanges
        self.exchanges = Exchanges()            # plateformes crypto en lecture seule (http remplaçable dans les tests)

    # --- état ---------------------------------------------------------------------------------
    def _st(self) -> dict:
        return self.db.kv_get("sources", None) or {}

    def installed(self, sid: str) -> bool:
        return bool((self._st().get(sid) or {}).get("installed"))

    def text(self, sid: str, url: str, cache_s: float) -> str:
        return self._call(sid, url, cache_s, None, True)

    def ask(self, url: str, fn: Callable[[], object]):
        """Interroge un service. S'il ne répond plus, il est laissé tranquille une minute : dix titres n'attendent pas dix fois."""
        host = urllib.parse.urlsplit(url).netloc
        until, why = self._down.get(host, (0.0, ""))
        if time.monotonic() < until:
            raise Unreachable(why)
        try:
            return fn()
        except Unreachable as e:
            self._down[host] = (time.monotonic() + REST_S, str(e))
            raise

    def _call(self, sid: str, url: str, cache_s: float, body: Optional[dict] = None, text: bool = False, stale_s: float = STALE_S):
        if not self.installed(sid):
            raise SourceError(f"La source {self._meta(sid)['name']} est désactivée.")
        key = f"src:{url}" + (f"#{json.dumps(body, sort_keys=True)}" if body is not None else "")
        hit = self.db.cache_get(key, cache_s)
        if hit is not None:
            return hit
        try:
            data = self.ask(url, lambda: self.get(url, body) if body is not None else self.get(url, None, True) if text else self.get(url))
        except SourceError as e:
            self._called(sid, str(e))
            old = self.db.cache_get(key, stale_s)            # service saturé ou coupure : la dernière réponse connue, si elle est récente
            if old is not None:
                return old
            raise
        self._called(sid)
        self.db.cache_set(key, data)
        return data

    def live(self, sid: str, url: str, body: dict):
        """Demande sans mémoire : pour les cours qui changent à chaque appel."""
        if not self.installed(sid):
            raise SourceError(f"La source {self._meta(sid)['name']} est désactivée.")
        try:
            data = self.ask(url, lambda: self.get(url, body))
        except SourceError as e:
            self._called(sid, str(e))
            raise
        self._called(sid)
        return data

    @atomic
    def _called(self, sid: str, error: Optional[str] = None) -> None:
        """Note un appel : dernier succès ou dernière erreur."""
        st, now = self._st(), int(time.time())
        rec = st.setdefault(sid, {})
        rec["calls"] = int(rec.get("calls", 0)) + 1
        if error is None:
            rec["last_ok"] = now
            rec.pop("last_error", None)
        else:
            rec["last_error"], rec["error_at"] = error, now
        self.db.kv_set("sources", st)

    @atomic
    def _set_installed(self, sid: str, on: bool) -> None:
        st = self._st()
        if on:
            st.setdefault(sid, {})["installed"] = int(time.time())
        elif sid in st:
            st[sid].pop("installed", None)
        self.db.kv_set("sources", st)

    @staticmethod
    def _meta(sid: str) -> dict:
        for s in CATALOG:
            if s["id"] == sid:
                return s
        raise KeyError(sid)

    def list(self) -> list[dict]:
        st, now = self._st(), int(time.time())
        out = []
        for s in CATALOG:
            r = st.get(s["id"]) or {}
            ok = r.get("last_ok") or 0                  # « late » : la dernière réponse est trop vieille pour servir encore
            out.append({**s, "needs": s.get("needs", []), "installed": bool(r.get("installed")), "installed_at": r.get("installed"),
                        "last_ok": r.get("last_ok"), "last_error": r.get("last_error"), "error_at": r.get("error_at"),
                        "late": bool(r.get("last_error")) and now - ok > (STALE_SLOW_S if s["id"] in SLOW else STALE_S), "calls": r.get("calls", 0)})
        return out

    def install(self, sid: str) -> dict:
        meta = self._meta(sid)
        self._set_installed(sid, True)
        try:
            self.test(sid)
        except SourceError as e:
            self._set_installed(sid, False)
            raise ValueError(f"{meta['name']} ne répond pas : {e}")
        return next(s for s in self.list() if s["id"] == sid)

    @atomic
    def uninstall(self, sid: str) -> dict:
        self._meta(sid)
        self._set_installed(sid, False)
        self.db.cache_clear("src:")
        return next(s for s in self.list() if s["id"] == sid)

    def test(self, sid: str) -> None:
        if sid == "yahoo":
            self.quotes(["^FCHI"])
        elif sid == "coingecko":
            self.coins(["bitcoin"], "EUR")
        elif sid == "frankfurter":
            self.rates("EUR")
        elif sid == "hyperliquid":
            self.live("hyperliquid", "https://api.hyperliquid.xyz/info", {"type": "meta"})
        elif sid == "mempool":
            self._call("mempool", "https://mempool.space/api/blocks/tip/height", 60)
        elif sid == "blockscout":
            self._call("blockscout", "https://eth.blockscout.com/api/v2/stats", 60)
        elif sid == "solana":
            self._sol("getHealth", [], 60)
        elif sid == "evm":
            self.evm_balance("base", "0x" + "0" * 40)
        elif sid == "litecoinspace":
            self._call("litecoinspace", "https://litecoinspace.org/api/blocks/tip/height", 60)
        elif sid == "koios":
            self._call("koios", "https://api.koios.rest/api/v1/tip", 60)
        elif sid == "logos":
            pass                                            # testé à la première image demandée
        elif sid == "feargreed":
            self.fear_greed()
        elif sid == "eurostat":
            self.inflation()
        elif sid == "bce":
            self.ecb_rate()
        elif sid == "tresor":
            self.text("tresor", "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rate-archives/"
                      f"par-yield-curve-rates-{time.localtime().tm_year}.csv", 6 * 3600)
        elif sid == "nasdaq":
            self._call("nasdaq", f"https://api.nasdaq.com/api/calendar/economicevents?date={time.strftime('%Y-%m-%d')}", 3 * 3600)
        elif sid == "forexfactory":
            self._call("forexfactory", "https://nfs.faireconomy.media/ff_calendar_thisweek.json", 3 * 3600)
        elif sid == "news":
            self.text("news", "https://news.google.com/rss/headlines/section/topic/BUSINESS?hl=fr&gl=FR&ceid=FR%3Afr", 3600)

    # --- Yahoo Finance --------------------------------------------------------------------------
    def cagr(self, symbol: str, years: int = 10) -> float:
        """Rendement annuel moyen (%) d'un titre sur `years` ans, d'après les clôtures mensuelles ajustées."""
        if not SYMBOL_RE.fullmatch(symbol or ""):
            raise ValueError("Code de titre invalide.")
        d = self._call("yahoo", f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(symbol)}?range={int(years)}y&interval=1mo",
                       7 * 86400)
        try:
            r = d["chart"]["result"][0]
            adj = ((r.get("indicators") or {}).get("adjclose") or [{}])[0].get("adjclose") \
                or ((r.get("indicators") or {}).get("quote") or [{}])[0].get("close")
            pts = [(t, c) for t, c in zip(r["timestamp"], adj) if c]
        except (KeyError, IndexError, TypeError):
            raise SourceError(f"Historique introuvable : {symbol}.")
        if len(pts) < 24:
            raise SourceError("Historique trop court.")
        span = (pts[-1][0] - pts[0][0]) / (365.25 * 86400)
        return round(((pts[-1][1] / pts[0][1]) ** (1 / span) - 1) * 100, 2)

    def quote(self, symbol: str) -> dict:
        if not SYMBOL_RE.fullmatch(symbol or ""):
            raise ValueError("Code de titre invalide.")
        d = self._call("yahoo", f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(symbol)}?range=1mo&interval=1d", 900)
        try:
            r = d["chart"]["result"][0]
            m = r["meta"]
        except (KeyError, IndexError, TypeError):
            raise SourceError(f"Titre introuvable : {symbol}.")
        price = m.get("regularMarketPrice")
        prev = m.get("chartPreviousClose") or m.get("previousClose")
        raw = ((r.get("indicators") or {}).get("quote") or [{}])[0].get("close") or []
        stamps = r.get("timestamp") or []
        closes = [c for c in raw if c is not None]
        day = (m.get("regularMarketTime") or 0) // 86400
        before = [c for t, c in zip(stamps, raw) if c is not None and t // 86400 < day]    # clôture de la veille de séance
        if before:
            prev = before[-1]
        cur = m.get("currency") or "EUR"
        if cur == "GBp":                         # pence
            price, prev, cur = (price or 0) / 100, (prev or 0) / 100 if prev else prev, "GBP"
        if price is None:
            raise SourceError(f"Pas de cours pour {symbol}.")
        return {"symbol": symbol, "name": m.get("shortName") or m.get("longName") or symbol, "price": price, "currency": cur,
                "change_pct": round((price / prev - 1) * 100, 2) if prev else None,
                "spark": [round(c, 4) for c in closes[-22:]]}

    def quotes(self, symbols: list[str]) -> list[dict]:
        def one(s: str) -> dict:
            try:
                return self.quote(s)
            except SourceError as e:
                return {"symbol": s, "error": str(e)}
        with ThreadPoolExecutor(6) as ex:                # six à la fois : trente titres se lisent en une seconde
            out = list(ex.map(one, symbols))
        if out and all("error" in q for q in out):
            raise SourceError(out[0]["error"])
        return out

    def search(self, q: str) -> list[dict]:
        q = (q or "").strip()[:40]
        if len(q) < 2:
            return []
        d = self._call("yahoo", "https://query1.finance.yahoo.com/v1/finance/search?" + urllib.parse.urlencode(
            {"q": q, "quotesCount": 8, "newsCount": 0}), 3600)
        return [{"symbol": x.get("symbol"), "name": x.get("longname") or x.get("shortname") or x.get("symbol"),
                 "type": x.get("typeDisp") or x.get("quoteType"), "exchange": x.get("exchDisp") or x.get("exchange")}
                for x in d.get("quotes", []) if x.get("symbol") and x.get("quoteType") not in ("FUTURE", "OPTION")]

    def markets(self) -> list[dict]:
        names = dict(MARKETS)
        return [{**q, "name": names.get(q["symbol"], q.get("name"))} for q in self.quotes([s for s, _ in MARKETS])]

    # --- CoinGecko ----------------------------------------------------------------------------------
    def coins(self, ids: list[str], cur: str) -> dict:
        ids = [i for i in ids if COIN_RE.fullmatch(i or "")]
        if not ids:
            return {}
        if cur in EXOTIC:
            k = self.per_eur(cur)
            return {i: {**v, "price": v["price"] * k} for i, v in self.coins(ids, "EUR").items()}
        c = cur.lower()
        try:
            d = self._call("coingecko", "https://api.coingecko.com/api/v3/simple/price?" + urllib.parse.urlencode(
                {"ids": ",".join(sorted(set(ids))), "vs_currencies": c, "include_24hr_change": "true"}), 300)
        except SourceError:                                  # CoinGecko saturé : Yahoo connaît aussi les principales cryptos
            if not self.installed("yahoo") or not set(ids) <= set(COINS):
                raise
            out = {i: self.quote(f"{COINS[i]}-{cur.upper()}") for i in dict.fromkeys(ids)}
            if any(not q.get("price") or q.get("currency") != cur.upper() for q in out.values()):
                raise
            return {i: {"price": q["price"], "change_pct": q.get("change_pct") or 0} for i, q in out.items()}
        return {k: {"price": v.get(c), "change_pct": round(v.get(f"{c}_24h_change") or 0, 2)} for k, v in d.items() if v.get(c) is not None}

    def coin_symbols(self) -> dict:
        """Sigle de chaque crypto connue, d'après son identifiant CoinGecko (bitcoin → BTC). Le premier sigle déclaré l'emporte."""
        from .exchanges import COIN_IDS
        out: dict = {}
        for sym, cid in {**COIN_IDS, **(self.db.kv_get("coin_ids", None) or {})}.items():
            if cid:
                out.setdefault(cid, sym)
        return {**out, **COINS}

    def _coin_id(self, sym: str) -> Optional[str]:
        """Identifiant CoinGecko d'un code de crypto (BTC → bitcoin). Les codes peu courants sont cherchés une fois puis retenus."""
        from .exchanges import COIN_IDS
        if sym in COIN_IDS:
            return COIN_IDS[sym]
        known = self.db.kv_get("coin_ids", None) or {}
        if sym in known:
            return known[sym]
        try:
            found = next((c["symbol"] for c in self.coin_search(sym) if c["name"].endswith(f"({sym})")), None)
        except SourceError:
            return None
        with self.db.lock:
            self.db.kv_set("coin_ids", {**(self.db.kv_get("coin_ids", None) or {}), sym: found})
        return found

    def coin_search(self, q: str) -> list[dict]:
        q = (q or "").strip()[:40]
        if len(q) < 2:
            return []
        d = self._call("coingecko", "https://api.coingecko.com/api/v3/search?" + urllib.parse.urlencode({"query": q}), 3600)
        return [{"symbol": x["id"], "name": f'{x.get("name")} ({(x.get("symbol") or "").upper()})', "type": "Crypto", "exchange": ""}
                for x in d.get("coins", [])[:8]]

    def coin(self, cid: str, cur: str) -> dict:
        """Cours, variations, capitalisation, record et offre d'une crypto."""
        c, k = ("eur", self.per_eur(cur)) if cur in EXOTIC else (cur.lower(), 1.0)
        d = self._call("coingecko", f"https://api.coingecko.com/api/v3/coins/{cid}?localization=false&tickers=false&market_data=true"
                       "&community_data=false&developer_data=false&sparkline=false", 600)
        m = d.get("market_data") or {}
        num = lambda x: x if isinstance(x, (int, float)) else None                                    # noqa: E731
        val = lambda n: None if num((m.get(n) or {}).get(c)) is None else m[n][c] * k                 # noqa: E731
        pct = lambda n: num((m.get(f"price_change_percentage_{n}_in_currency") or {}).get(c))         # noqa: E731
        return {"id": cid, "symbol": str(d.get("symbol") or "").upper(), "name": d.get("name") or cid, "rank": d.get("market_cap_rank"),
                "price": val("current_price"), "cap": val("market_cap"), "volume": val("total_volume"), "high": val("high_24h"), "low": val("low_24h"),
                "d1": pct("24h"), "d7": pct("7d"), "d30": pct("30d"), "y1": pct("1y"), "ath": val("ath"), "from_ath": num((m.get("ath_change_percentage") or {}).get(c)),
                "ath_date": str((m.get("ath_date") or {}).get(c) or "")[:10], "supply": num(m.get("circulating_supply")), "max_supply": num(m.get("max_supply"))}

    def coin_history(self, cid: str, cur: str, days: int) -> list[tuple[str, float]]:
        """Cours d'une crypto sur un an au plus (limite de l'offre gratuite de CoinGecko)."""
        c, k = ("eur", self.per_eur(cur)) if cur in EXOTIC else (cur.lower(), 1.0)
        d = self._call("coingecko", f"https://api.coingecko.com/api/v3/coins/{cid}/market_chart?vs_currency={c}&days={int(days)}", 900 if days <= 1 else 3 * 3600)
        z = "Z" if days <= 90 else ""                                             # au-delà, CoinGecko donne un point par jour : une date, pas une heure
        return [(time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t / 1000)) + z, p * k) for t, p in d.get("prices") or [] if p]

    def crypto_board(self, cur: str) -> list[dict]:
        p = self.coins(list(COINS), cur)
        names = {"bitcoin": "Bitcoin", "ethereum": "Ethereum", "solana": "Solana", "binancecoin": "BNB", "ripple": "XRP", "cardano": "Cardano"}
        return [{"symbol": k, "code": COINS[k], "name": names[k], **p[k]} for k in COINS if k in p]

    # --- Frankfurter (taux BCE) ------------------------------------------------------------------------
    def crypto_market(self, cur: str, extra: tuple = ()) -> dict:
        """Les 50 plus grosses cryptos, celles de `extra`, et l'état du marché entier."""
        if cur in EXOTIC:
            k, m = self.per_eur(cur), self.crypto_market("EUR", extra)
            return {**m, "cap": m["cap"] * k if m["cap"] else None, "coins": [{**x, "price": x["price"] * k, "cap": (x["cap"] or 0) * k} for x in m["coins"]]}
        c = cur.lower()
        ask = lambda **q: self._call("coingecko", "https://api.coingecko.com/api/v3/coins/markets?" + urllib.parse.urlencode(  # noqa: E731
            {"vs_currency": c, "order": "market_cap_desc", "per_page": 50, "page": 1, "price_change_percentage": "24h,7d,30d", "sparkline": "true", **q}), 600)
        rows = ask()
        more = [x for x in extra if x not in {r.get("id") for r in rows}][:40]
        rows += ask(ids=",".join(sorted(more))) if more else []                   # cryptos suivies hors des 50 premières
        self.db.cache_set("coin_images", {r["id"]: str(r["image"]).replace("/large/", "/small/") for r in rows if r.get("id") and r.get("image")})
        g = (self._call("coingecko", "https://api.coingecko.com/api/v3/global", 1800) or {}).get("data") or {}
        pct = lambda x: round(x, 2) if isinstance(x, (int, float)) else None  # noqa: E731
        out = [{"id": r.get("id"), "symbol": str(r.get("symbol") or "").upper(), "name": r.get("name"), "price": r.get("current_price"), "rank": r.get("market_cap_rank"),
                "cap": r.get("market_cap"), "d1": pct(r.get("price_change_percentage_24h_in_currency")), "d7": pct(r.get("price_change_percentage_7d_in_currency")),
                "d30": pct(r.get("price_change_percentage_30d_in_currency")), "ath": pct(r.get("ath_change_percentage")),
                "spark": [float(f"{x:.5g}") for x in ((r.get("sparkline_in_7d") or {}).get("price") or [])[::6]]} for r in rows if r.get("current_price") is not None]
        return {"coins": out, "cap": (g.get("total_market_cap") or {}).get(c), "change": pct(g.get("market_cap_change_percentage_24h_usd")),
                "btc_share": pct((g.get("market_cap_percentage") or {}).get("btc")), "eth_share": pct((g.get("market_cap_percentage") or {}).get("eth"))}

    def per_eur(self, cur: str) -> float:
        """Combien d'unités de cette devise pour 1 euro (dirham : cours Yahoo ; franc CFA : parité fixe)."""
        return CFA if cur == "XOF" else self.quote(f"EUR{cur}=X")["price"]

    def rates(self, base: str) -> dict:
        if base in EXOTIC:
            k, d = self.per_eur(base), self.rates("EUR")
            return {"base": base, "date": d["date"], "rates": {"EUR": 1 / k, **{c: r / k for c, r in d["rates"].items()}}}
        d = self._call("frankfurter", f"https://api.frankfurter.dev/v1/latest?base={urllib.parse.quote(base)}", 3600)
        if "rates" not in d:
            raise SourceError("Devise non prise en charge.")
        return {"base": d.get("base", base), "date": d.get("date"), "rates": d["rates"]}

    def rate_on(self, day: str, frm: str, to: str) -> float:
        """Cours de change d'un jour passé (BCE ; un week-end, celui du vendredi)."""
        if frm == to:
            return 1.0
        old = (dt.date.today() - dt.date.fromisoformat(day)).days > 5
        d = self._call("frankfurter", f"https://api.frankfurter.dev/v1/{day}?base={urllib.parse.quote(frm)}&symbols={urllib.parse.quote(to)}", 400 * 86400 if old else 86400)
        try:
            return float(d["rates"][to])
        except (KeyError, TypeError, ValueError):
            raise SourceError(f"Devise {frm} non prise en charge.")

    def home(self) -> str:
        """La monnaie du profil."""
        return (self.db.kv_get("profile", None) or {}).get("currency") or "EUR"

    def convert(self, amount: float, frm: str, to: str) -> float:
        if frm == to:
            return amount
        if not self.installed("frankfurter"):
            raise SourceError(f"Cours en {frm} : active la source Frankfurter pour le convertir en {to}.")
        if frm in EXOTIC:
            amount, frm = amount / self.per_eur(frm), "EUR"
            if to == "EUR":
                return amount
        r = self.rates(to)["rates"]
        if frm not in r:
            raise SourceError(f"Devise {frm} non prise en charge.")
        return amount / r[frm]

    # --- Blockchains (lecture seule) ---------------------------------------------------------------------
    def btc_balance(self, addr: str) -> float:
        if not BTC_RE.fullmatch(addr or ""):
            raise ValueError("Adresse Bitcoin invalide.")
        d = self._call("mempool", f"https://mempool.space/api/address/{addr}", 600)
        cs, ms = d.get("chain_stats", {}), d.get("mempool_stats", {})
        sats = cs.get("funded_txo_sum", 0) - cs.get("spent_txo_sum", 0) + ms.get("funded_txo_sum", 0) - ms.get("spent_txo_sum", 0)
        return sats / 1e8

    def eth_balance(self, addr: str) -> float:
        if not ETH_RE.fullmatch(addr or ""):
            raise ValueError("Adresse Ethereum invalide.")
        d = self._call("blockscout", f"https://eth.blockscout.com/api/v2/addresses/{addr}", 600)
        return int(d.get("coin_balance") or 0) / 1e18

    def evm_balance(self, chain: str, addr: str) -> float:
        if chain not in EVM:
            raise ValueError("Réseau inconnu.")
        if not ETH_RE.fullmatch(addr or ""):
            raise ValueError("Adresse invalide (0x suivi de 40 caractères).")
        d = self._call("evm", EVM[chain][1], 600, {"jsonrpc": "2.0", "id": 1, "method": "eth_getBalance", "params": [addr, "latest"]})
        try:
            return int(d["result"], 16) / 1e18
        except (KeyError, TypeError, ValueError):
            raise SourceError(f"Réponse inattendue du réseau {EVM[chain][0]}.")

    def ltc_balance(self, addr: str) -> float:
        if not LTC_RE.fullmatch(addr or ""):
            raise ValueError("Adresse Litecoin invalide.")
        d = self._call("litecoinspace", f"https://litecoinspace.org/api/address/{addr}", 600)
        cs, ms = d.get("chain_stats", {}), d.get("mempool_stats", {})
        return (cs.get("funded_txo_sum", 0) - cs.get("spent_txo_sum", 0) + ms.get("funded_txo_sum", 0) - ms.get("spent_txo_sum", 0)) / 1e8

    def ada_balance(self, addr: str) -> float:
        if not ADA_RE.fullmatch(addr or ""):
            raise ValueError("Adresse Cardano invalide.")
        d = self._call("koios", "https://api.koios.rest/api/v1/address_info", 600, {"_addresses": [addr]})
        try:
            return int(d[0]["balance"]) / 1e6 if d else 0.0
        except (KeyError, IndexError, TypeError, ValueError):
            raise SourceError("Réponse inattendue de Koios.")

    def _sol(self, method: str, params: list, cache_s: float):
        d = self._call("solana", "https://api.mainnet-beta.solana.com", cache_s, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
        if not isinstance(d, dict) or "result" not in d:
            raise SourceError("Réponse inattendue de Solana.")
        return d["result"]

    def sol_balance(self, addr: str) -> float:
        if not SOL_RE.fullmatch(addr or ""):
            raise ValueError("Adresse Solana invalide.")
        r = self._sol("getBalance", [addr], 600)
        return int((r or {}).get("value") or 0) / 1e9

    def fear_greed(self) -> dict:
        d = self._call("feargreed", "https://api.alternative.me/fng/?limit=31", 3 * 3600)
        try:
            pts = [{"date": time.strftime("%Y-%m-%d", time.gmtime(int(x["timestamp"]))), "value": int(x["value"]),
                    "label": FNG_FR.get(x.get("value_classification"), x.get("value_classification"))} for x in d["data"]]
        except (KeyError, TypeError, ValueError):
            raise SourceError("Réponse inattendue d'Alternative.me.")
        if not pts:
            raise SourceError("Pas de données.")
        pts.reverse()
        return {**pts[-1], "series": pts}

    # --- Économie ---------------------------------------------------------------------------------------
    def inflation(self, geo: str = "FR") -> dict:
        if not re.fullmatch(r"[A-Z]{2}", geo):
            raise ValueError("Pays invalide.")
        d = self._call("eurostat", "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/prc_hicp_minr?"
                       + urllib.parse.urlencode({"geo": geo, "unit": "RCH_A", "coicop18": "TOTAL", "lastTimePeriod": 13}), 6 * 3600, stale_s=STALE_SLOW_S)
        try:
            idx = d["dimension"]["time"]["category"]["index"]
            vals = d["value"]
        except (KeyError, TypeError):
            raise SourceError("Réponse inattendue d'Eurostat.")
        series = [{"month": m, "value": vals.get(str(i))} for m, i in sorted(idx.items(), key=lambda x: x[1]) if vals.get(str(i)) is not None]
        if not series:
            raise SourceError("Pas de données d'inflation.")
        return {"geo": geo, "series": series, "last": series[-1]}

    def ecb_rate(self) -> dict:
        """Taux de dépôt, lu sur le service de données de la BCE ou, quand il se tait, dans le tableau de son site."""
        if not self.installed("bce"):
            raise SourceError(f"La source {self._meta('bce')['name']} est désactivée.")
        got = self.db.cache_get("src:bce:taux", 6 * 3600)
        if got is None:
            old = self.db.cache_get("src:bce:taux", STALE_SLOW_S)
            for page in sorted((False, True), key=lambda x: x != bool(old and old["page"])):      # celui qui a répondu la dernière fois d'abord
                try:
                    d = self.ask(ECB_PAGE, lambda: self.get(ECB_PAGE, None, True)) if page else self.ask(ECB_DATA, lambda: self.get(ECB_DATA))
                    got = {"page": page, "pts": self._ecb_page(d) if page else self._ecb_data(d)}
                    break
                except SourceError as e:
                    err = e
            if got:
                self._called("bce")
                self.db.cache_set("src:bce:taux", got)
            else:
                self._called("bce", str(err))
                if not old:
                    raise err
                got = old
        pts, today = got["pts"], time.strftime("%Y-%m-%d")
        past = [p for p in pts if p["date"] <= today] or pts[:1]
        nxt = next((p for p in pts if p["date"] > today), None)     # décision déjà prise, qui s'applique plus tard
        return {"rate": past[-1]["value"], "since": past[-1]["date"], "next": nxt, "series": pts}

    @staticmethod
    def _ecb_data(d: dict) -> list[dict]:
        try:
            ser = next(iter(d["dataSets"][0]["series"].values()))["observations"]
            dates = d["structure"]["dimensions"]["observation"][0]["values"]
            return [{"date": dates[int(i)]["id"], "value": v[0]} for i, v in sorted(ser.items(), key=lambda x: int(x[0]))]
        except (KeyError, StopIteration, IndexError, TypeError):
            raise SourceError("Réponse inattendue de la BCE.")

    @staticmethod
    def _ecb_page(html: str) -> list[dict]:
        """Le tableau des taux directeurs : année, jour d'effet, taux de dépôt."""
        i, year, pts = html.rfind("<table", 0, html.rfind("Deposit facility</th>")), "", []
        for row in re.findall(r"<tr[^>]*>(.*?)</tr>", html[i:html.find("</table>", i)], re.S) if i >= 0 else []:
            c = [re.sub(r"<sup>.*?</sup>|<[^>]+>|&nbsp;", " ", x, flags=re.S).strip().replace("\u2212", "-") for x in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
            if len(c) < 3:
                continue
            year, m = c[0] if re.fullmatch(r"\d{4}", c[0]) else year, re.fullmatch(r"(\d{1,2})\s+([A-Z][a-z]{2})[a-z]*\.?", c[1])
            if year and m and m[2] in MONTHS and re.fullmatch(r"-?\d{1,2}(\.\d+)?", c[2]):
                pts.append({"date": f"{year}-{MONTHS[m[2]]:02d}-{int(m[1]):02d}", "value": float(c[2])})
        pts.sort(key=lambda p: p["date"])
        if len(pts) < 2:
            raise SourceError("Réponse inattendue de la BCE.")
        return pts[-12:]

    # --- valeur d'un compte relié ----------------------------------------------------------------------
    @staticmethod
    def _gain(line: dict, cost: float) -> None:
        line["cost"] = round(cost, 2)
        line["gain"] = round(line["value"] - cost, 2)
        line["gain_pct"] = round((line["value"] - cost) / cost * 100, 2) if cost else None

    def value_account(self, a: dict, cur: str) -> tuple[float, list[dict]]:
        """Valeur actuelle d'un compte relié (positions ou adresse), dans la devise du profil, et le détail ligne par ligne."""
        lines, total = [], 0.0
        pos = a.get("positions") or []
        stocks = [p for p in pos if p.get("kind") == "bourse"]
        cryptos = [p for p in pos if p.get("kind") == "crypto"]
        fixed = [p for p in pos if p.get("kind") == "fixe"]
        if len(stocks) > 1:
            try:
                self.quotes([p["symbol"] for p in stocks])   # tous d'un coup, gardés en mémoire pour la suite
            except SourceError:
                if any(p.get("worth") is None for p in stocks):
                    raise
        for p in stocks:
            try:
                q = self.quote(p["symbol"])
                v = self.convert(q["price"] * p["qty"], q["currency"], cur)
            except SourceError:
                if p.get("worth") is None:
                    raise
                fixed.append(p)
                continue
            if p.get("worth") and not 0.6 < v / p["worth"] < 1.6:       # ce code n'est pas le bon titre : le service, lui, connaît la valeur
                fixed.append(p)
                continue
            line = {**p, "price": q["price"], "currency": q["currency"], "value": round(v, 2), "change_pct": q["change_pct"], "name": p.get("name") or q["name"]}
            if p.get("pru") is not None:
                self._gain(line, self.convert(p["pru"] * p["qty"], p.get("pru_cur") or q["currency"], cur))
            lines.append(line)
            total += v
        addr = a.get("address") or {}
        if addr.get("chain") == "btc":
            cryptos = cryptos + [{"kind": "crypto", "symbol": "bitcoin", "qty": self.btc_balance(addr["addr"]), "name": "Bitcoin (adresse suivie)", "pru": addr.get("pru")}]
        elif addr.get("chain") == "eth":
            cryptos = cryptos + [{"kind": "crypto", "symbol": "ethereum", "qty": self.eth_balance(addr["addr"]), "name": "Ethereum (adresse suivie)", "pru": addr.get("pru")}]
        elif addr.get("chain") == "sol":
            cryptos = cryptos + [{"kind": "crypto", "symbol": "solana", "qty": self.sol_balance(addr["addr"]), "name": "Solana (adresse suivie)", "pru": addr.get("pru")}]
        elif addr.get("chain") in EVM:
            n, _, coin, sym = EVM[addr["chain"]]
            cryptos = cryptos + [{"kind": "crypto", "symbol": coin, "qty": self.evm_balance(addr["chain"], addr["addr"]), "name": f"{sym} sur {n} (adresse suivie)", "pru": addr.get("pru")}]
        elif addr.get("chain") == "ltc":
            cryptos = cryptos + [{"kind": "crypto", "symbol": "litecoin", "qty": self.ltc_balance(addr["addr"]), "name": "Litecoin (adresse suivie)", "pru": addr.get("pru")}]
        elif addr.get("chain") == "ada":
            cryptos = cryptos + [{"kind": "crypto", "symbol": "cardano", "qty": self.ada_balance(addr["addr"]), "name": "Cardano (adresse suivie)", "pru": addr.get("pru")}]
        ex = a.get("exchange")
        if ex:
            from .exchanges import EXCHANGES, FIATS
            from .vault import Vault
            creds = Vault(self.db).get("ex_" + a["id"])
            if not creds:
                raise SourceError("Clé de la plateforme à saisir à nouveau sur ce PC.")
            label = EXCHANGES[ex["id"]]["name"]
            for sym, q in self.exchanges.balances(ex["id"], creds):
                if sym in FIATS:
                    v = self.convert(q, sym, cur)
                    lines.append({"kind": "devise", "symbol": sym, "qty": q, "name": f"{sym} · {label}", "price": None, "currency": sym,
                                  "value": round(v, 2), "change_pct": None})
                    total += v
                    continue
                cid = self._coin_id(sym)
                if cid:
                    cryptos.append({"kind": "crypto", "symbol": cid, "qty": q, "name": f"{sym} · {label}", "soft": True,
                                    "pru": (ex.get("pru") or {}).get(sym)})
                else:
                    lines.append({"kind": "inconnu", "symbol": sym, "qty": q, "name": f"{sym} · {label} (cours inconnu)", "value": None})
        if cryptos:
            prices, avg = self.coins(list(dict.fromkeys(p["symbol"] for p in cryptos)), cur), a.get("avg") or {}
            for p in cryptos:
                if p["symbol"] in avg:                       # prix moyen tenu par le portefeuille crypto, d'après chaque entrée
                    p["pru"] = avg[p["symbol"]]
                soft = p.pop("soft", False)
                if p["symbol"] not in prices:
                    if soft:
                        lines.append({**p, "kind": "inconnu", "value": None})
                        continue
                    if p.get("worth") is not None:
                        fixed.append(p)
                        continue
                    raise SourceError(f"Crypto introuvable : {p['symbol']}.")
                v = prices[p["symbol"]]["price"] * p["qty"]
                if p.get("worth") and not 0.5 < v / p["worth"] < 2:
                    fixed.append(p)
                    continue
                line = {**p, "name": p.get("name") or p["symbol"].replace("-", " ").title(), "price": prices[p["symbol"]]["price"], "currency": cur, "value": round(v, 2), "change_pct": prices[p["symbol"]]["change_pct"]}
                if p.get("pru") is not None:
                    self._gain(line, p["pru"] * p["qty"])
                else:
                    line.pop("pru", None)
                lines.append(line)
                total += v
        for p in fixed:
            line = {**p, "price": None, "currency": cur, "value": round(p.get("worth") or 0, 2), "change_pct": None}
            if p.get("pru") is not None:
                try:
                    self._gain(line, self.convert(p["pru"] * p["qty"], p.get("pru_cur") or cur, cur))
                except SourceError:
                    line.pop("pru")
            lines.append(line)
            total += line["value"]
        for c, amount in (a.get("cash") or {}).items():
            v = self.convert(amount, c, cur)
            lines.append({"kind": "devise", "symbol": c, "qty": amount, "name": "Espèces", "price": None, "currency": c, "value": round(v, 2), "change_pct": None})
            total += v
        return round(total, 2), lines
