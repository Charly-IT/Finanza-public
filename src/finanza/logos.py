"""Logos des actions, ETF et cryptos (source « Logos » du catalogue) : récupérés une fois sur un service gratuit, gardés sur ce PC.

- actions et ETF : Financial Modeling Prep (image publique par symbole, sans clé) ;
- par ISIN : Parqet (image publique, sans clé) ;
- cryptos : image fournie par CoinGecko pour chaque identifiant.
Seul le symbole part (comme pour les cours) ; aucun montant. Un logo introuvable est retenu une semaine,
et l'interface affiche alors l'initiale."""
from __future__ import annotations

import base64
import json
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable, Optional

from .db import Database

STOCK_RE = re.compile(r"[A-Z0-9][A-Z0-9.\-]{0,14}")
COIN_RE = re.compile(r"[a-z0-9][a-z0-9\-]{0,59}")
ISIN_RE = re.compile(r"[A-Z]{2}[A-Z0-9]{9}[0-9]")
# Un indice n'a pas d'image à son code : on prend le logo de la société qui le publie
INDICES = {"^FCHI": "ENX.PA", "^SBF120": "ENX.PA", "^AEX": "ENX.PA", "^BFX": "ENX.PA", "^IXIC": "NDAQ", "^NDX": "NDAQ",
           "^GDAXI": "DB1.DE", "^STOXX50E": "DB1.DE", "^STOXX": "DB1.DE", "^FTSE": "LSEG.L", "^RUT": "LSEG.L",
           "CW8.PA": "MSCI"}          # le service donne encore la marque Lyxor, disparue
KEEP_S = 60 * 86400          # un logo trouvé est gardé deux mois
MISS_S = 7 * 86400           # un logo absent est redemandé une semaine plus tard
MAX_BYTES = 200_000
UA = "Finanza (logiciel libre, usage personnel)"


def _fetch(url: str) -> tuple[bytes, str]:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=8, context=ssl.create_default_context()) as r:
        data = r.read(MAX_BYTES + 1)
        return data, r.headers.get("Content-Type", "")


class Logos:
    def __init__(self, db: Database, fetch: Optional[Callable[[str], tuple[bytes, str]]] = None, enabled: Optional[Callable[[], bool]] = None):
        self.db = db
        self.fetch = fetch or _fetch            # remplaçable dans les tests
        self.enabled = enabled or (lambda: True)

    def _url(self, kind: str, ident: str) -> Optional[str]:
        if kind == "stock" and STOCK_RE.fullmatch(ident):
            return f"https://financialmodelingprep.com/image-stock/{urllib.parse.quote(ident)}.png"
        if kind == "isin" and ISIN_RE.fullmatch(ident):
            return f"https://assets.parqet.com/logos/isin/{ident}?format=png"
        if kind == "crypto" and COIN_RE.fullmatch(ident):
            known = (self.db.cache_get("coin_images", KEEP_S) or {}).get(ident) or ""       # déjà donnée par la page Marché crypto
            if urllib.parse.urlsplit(known).hostname in ("coin-images.coingecko.com", "assets.coingecko.com") and known.startswith("https://"):
                return known
            data, _ = self.fetch("https://api.coingecko.com/api/v3/coins/markets?vs_currency=usd&ids=" + urllib.parse.quote(ident))
            rows = json.loads(data.decode("utf-8"))
            img = rows[0].get("image") if rows else None
            return img if isinstance(img, str) and img.startswith("https://") else None
        return None

    def get(self, kind: str, ident: str) -> Optional[tuple[bytes, str]]:
        """(image, type) ou None si pas de logo."""
        ident = ident.strip()
        m = re.fullmatch(r"([A-Z0-9]{2,10})-(?:EUR|USD|GBP|CHF|CAD)", ident)
        if kind == "stock" and m:                       # crypto suivie par son code Yahoo (BTC-EUR)
            from .exchanges import COIN_IDS
            if m.group(1) in COIN_IDS:
                kind, ident = "crypto", COIN_IDS[m.group(1)]
        if kind == "stock":
            ident = INDICES.get(ident, ident)
        if not self.enabled():                  # source désinstallée : rien n'est demandé, l'initiale s'affiche
            return None
        key = f"logo:{kind}:{ident}"
        hit = self.db.cache_get(key, KEEP_S)
        if hit is not None:
            return (base64.b64decode(hit["b"]), hit["t"]) if hit.get("b") else None
        miss = self.db.cache_get(key + ":miss", MISS_S)
        if miss is not None:
            return None
        try:
            url = self._url(kind, ident)
            if not url:
                raise ValueError
            data, ctype = self.fetch(url)
            if not ctype.startswith("image/") or not data or len(data) > MAX_BYTES:
                raise ValueError
        except urllib.error.HTTPError as e:
            if e.code in (404, 410):                    # pas de logo pour ce symbole : on ne redemande pas avant une semaine
                self.db.cache_set(key + ":miss", 1)
            return None
        except (ValueError, KeyError, IndexError):
            self.db.cache_set(key + ":miss", 1)
            return None
        except Exception:                               # réseau, service saturé : on réessaiera plus tard
            return None
        self.db.cache_set(key, {"b": base64.b64encode(data).decode(), "t": ctype.split(";")[0]})
        return data, ctype.split(";")[0]
