"""One company's statements as they were public on a date.

A factor for trading day D reads only rows with filing_date < D: a filing is usable from the
trading day after its filing date (results often land after the close; audit correction,
2026-12-11). Where a period was filed more than once, the latest filing before D wins.
Tapetide's numbers may already include a later restatement (RESTATEMENT_CAVEAT in
fundamentals.py).
"""

from __future__ import annotations

import bisect
import datetime as dt
from dataclasses import dataclass

import pandas as pd

STATEMENTS = ("quarterly", "profit_loss", "balance_sheet", "cash_flow")
COLUMNS = ["statement", "period_end", "field", "filing_date", "value"]


def _empty() -> pd.DataFrame:
    return pd.DataFrame(index=pd.Index([], name="period_end"))


@dataclass(frozen=True)
class Statements:
    """Each frame: one row per period (index period_end, ascending), one column per field."""

    quarterly: pd.DataFrame
    profit_loss: pd.DataFrame
    balance_sheet: pd.DataFrame
    cash_flow: pd.DataFrame


def _with_profit(frame: pd.DataFrame) -> pd.DataFrame:
    """`profit`: attributable to owners where reported, else net profit. Tapetide fills the
    attributable line with 0.0 where it has none, so a zero there means missing."""
    if frame.empty:
        return frame
    owners = frame.get("net_profit_attributable_to_owners")
    total = frame.get("net_profit")
    if owners is None:
        frame["profit"] = total if total is not None else float("nan")
    else:
        owners = owners.where(owners != 0)
        frame["profit"] = owners.fillna(total) if total is not None else owners
    return frame


class Book:
    """All stored filings of one company; `as_of` is cached per number of filings seen."""

    def __init__(self, rows: pd.DataFrame) -> None:
        self.rows = rows[COLUMNS].sort_values("filing_date", kind="stable").reset_index(
            drop=True)
        self.filing_dates: list[dt.date] = sorted(set(self.rows["filing_date"]))
        self._cache: dict[int, Statements] = {}

    def as_of(self, day: dt.date) -> Statements:
        """What was public on trading day `day`: filings strictly before it."""
        n = bisect.bisect_left(self.filing_dates, day)
        if n not in self._cache:
            self._cache[n] = self._build(self.filing_dates[n - 1] if n else None)
        return self._cache[n]

    def _build(self, last: dt.date | None) -> Statements:
        if last is None:
            return Statements(_empty(), _empty(), _empty(), _empty())
        seen = self.rows[self.rows["filing_date"] <= last].drop_duplicates(
            ["statement", "period_end", "field"], keep="last")
        frames = {}
        for statement in STATEMENTS:
            part = seen[seen["statement"] == statement]
            if part.empty:
                frames[statement] = _empty()
                continue
            wide = part.pivot(index="period_end", columns="field", values="value").sort_index()
            wide.columns.name = None
            frames[statement] = _with_profit(wide) if statement in (
                "quarterly", "profit_loss") else wide
        return Statements(**frames)
