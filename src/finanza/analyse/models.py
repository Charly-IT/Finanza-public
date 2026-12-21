"""Structures de données du moteur (sans dépendance externe)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class YearData:
    """Un exercice comptable. Les montants sont dans la devise des comptes."""

    year: str
    revenue: Optional[float] = None
    gross_profit: Optional[float] = None
    operating_income: Optional[float] = None
    ebit: Optional[float] = None
    net_income: Optional[float] = None
    interest_expense: Optional[float] = None
    pretax_income: Optional[float] = None
    tax_provision: Optional[float] = None
    total_assets: Optional[float] = None
    current_liabilities: Optional[float] = None
    total_debt: Optional[float] = None
    cash: Optional[float] = None
    equity: Optional[float] = None
    invested_capital: Optional[float] = None
    fcf: Optional[float] = None
    capex: Optional[float] = None
    da: Optional[float] = None


@dataclass
class Fundamentals:
    """Fondamentaux d'une société. `years` est trié du plus récent au plus ancien."""

    ticker: str
    name: str = ""
    currency: str = "USD"          # devise des comptes
    quote_currency: str = "USD"    # devise de cotation
    sector: str = ""
    industry: str = ""
    country: str = ""
    price: Optional[float] = None
    market_cap: Optional[float] = None
    years: list[YearData] = field(default_factory=list)


@dataclass
class Prices:
    """Série de cours journaliers, du plus ancien au plus récent."""

    dates: list[str] = field(default_factory=list)
    high: list[float] = field(default_factory=list)
    low: list[float] = field(default_factory=list)
    close: list[float] = field(default_factory=list)

    def __len__(self) -> int:
        return len(self.close)


@dataclass
class MarketData:
    """Tout ce dont le moteur a besoin pour analyser une société."""

    fundamentals: Fundamentals
    prices: Prices
    benchmark: Prices
    clients: dict[str, Prices] = field(default_factory=dict)
    # Combien de dollars vaut une unité de la devise des comptes / de cotation.
    fin_to_usd: float = 1.0
    # Combien d'euros vaut une unité de la devise de cotation.
    quote_to_eur: float = 1.0
    as_of: str = ""
    earnings_dates: list[str] = field(default_factory=list)   # dates de résultats connues (passées et à venir)


def safe_div(a: Optional[float], b: Optional[float]) -> Optional[float]:
    """Division tolérante aux valeurs manquantes ou nulles."""
    if a is None or b is None:
        return None
    if b == 0:
        return None
    return a / b


# --- Sérialisation (cache) -----------------------------------------------------------

def market_data_to_dict(md: "MarketData") -> dict:
    from dataclasses import asdict
    return asdict(md)


def market_data_from_dict(d: dict) -> "MarketData":
    f = d["fundamentals"]
    years = [YearData(**y) for y in f.get("years", [])]
    fund = Fundamentals(**{**f, "years": years})
    return MarketData(
        fundamentals=fund,
        prices=Prices(**d["prices"]),
        benchmark=Prices(**d["benchmark"]),
        clients={k: Prices(**v) for k, v in d.get("clients", {}).items()},
        fin_to_usd=d.get("fin_to_usd", 1.0),
        quote_to_eur=d.get("quote_to_eur", 1.0),
        as_of=d.get("as_of", ""),
        earnings_dates=list(d.get("earnings_dates", [])),
    )
