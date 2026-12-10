"""Valuation inputs (spec, "Factors"): trailing earnings yield and EBITDA / EV, each also
against the stock's own history. Yields, not multiples, so a loss ranks as expensive instead
of flipping sign. Higher is cheaper. Ranking within sector compares with the sector."""

from __future__ import annotations

import datetime as dt
import math

import pandas as pd

SCORE_INPUTS = ["earnings_yield", "ebitda_ev", "earnings_yield_vs_own", "ebitda_ev_vs_own"]
MIN_INPUTS = 1
OWN_WINDOW, OWN_MIN = 60, 24  # month-ends: 5 years, at least 2
NAN = float("nan")


def ttm(quarterly: pd.DataFrame, column: str) -> float:
    """Sum of the last four quarters, if they are four consecutive quarters."""
    if quarterly.empty or column not in quarterly:
        return NAN
    last = quarterly[column].dropna().iloc[-4:]
    if len(last) < 4 or not (250 <= (last.index[-1] - last.index[0]).days <= 300):
        return NAN
    if quarterly.index[-1] != last.index[-1]:
        return NAN  # the latest quarter lacks the figure: no mixing of older quarters
    return float(last.sum())


def yields(*, price: float, shares: float, ttm_profit: float, ttm_ebitda: float,
           borrowings: float, cash: float) -> dict[str, float]:
    market_cap = price * shares if math.isfinite(price) and math.isfinite(shares) else NAN
    out = {"earnings_yield": NAN, "ebitda_ev": NAN, "market_cap": market_cap}
    if not (math.isfinite(market_cap) and market_cap > 0):
        return out
    if math.isfinite(ttm_profit):
        out["earnings_yield"] = ttm_profit / market_cap
    if math.isfinite(ttm_ebitda) and math.isfinite(borrowings) and math.isfinite(cash):
        ev = market_cap + borrowings - cash
        if ev > 0:
            out["ebitda_ev"] = ttm_ebitda / ev
    return out


def vs_own_history(series: pd.Series, *, window: int = OWN_WINDOW,
                   min_periods: int = OWN_MIN) -> pd.Series:
    """Each value minus the median of the `window` values before it (month-ends)."""
    prior = series.shift(1).rolling(window, min_periods=min_periods).median()
    return series - prior


def fresh(end: dt.date | None, day: dt.date, max_days: int) -> bool:
    return end is not None and (day - end).days <= max_days
