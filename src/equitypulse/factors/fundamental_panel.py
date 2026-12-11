"""T25: every stock's fundamentals inputs on every month-end, from what was public then.

Per stock: its filings (`Book`, the whole ISIN chain), its splits and bonuses, and its raw
month-end closes. On a month-end D the statements are those filed by D; an input whose period
is too old on D is missing (a quarter older than QUARTER_DAYS, a fiscal year older than
YEAR_DAYS), never carried forward. Valuation is priced at D's raw close with D's share count.
The own-history valuation inputs compare D with the 60 month-ends before it, so prices before
the study window are read too (from the first stored price, 2018-07).
"""

from __future__ import annotations

import datetime as dt
import math
from collections.abc import Iterable, Sequence

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from equitypulse.adjust import adjusted_prices
from equitypulse.db.models import CorporateAction, Fundamental
from equitypulse.factors import frameworks, growth, quality, valuation
from equitypulse.factors.shares import Action, latest_count, share_counts, shares_on
from equitypulse.factors.statements import COLUMNS, STATEMENTS, Book
from equitypulse.isin_links import chain_of

QUARTER_DAYS = 200  # a quarter is stale once it is older than this (deadline 45-60 + slack)
YEAR_DAYS = 550     # a fiscal year: 365 + the 180-day annual report lag + slack
CASH_YEAR_DAYS = 730
CLOSE_SLACK = dt.timedelta(days=7)

INPUTS = [*growth.SCORE_INPUTS, *quality.SCORE_INPUTS, *valuation.SCORE_INPUTS,
          *frameworks.MOHANRAM_PARTS]
# Raw fields reported in the coverage table: (label, statement, column).
RAW_FIELDS = [("quarterly revenue", "q", "revenue"), ("quarterly EPS", "q", "eps"),
              ("quarterly profit", "q", "profit"), ("quarterly EBITDA", "q", "operating_profit"),
              ("annual revenue", "pl", "revenue"), ("annual EBIT", "pl", "ebit"),
              ("total assets", "bs", "total_assets"), ("borrowings", "bs", "borrowings"),
              ("equity", "bs", "reserves"), ("cash", "bs", "cash_equivalents"),
              ("current assets", "bs", "current_assets"),
              ("operating cash flow", "cf", "cash_from_operations"), ("capex", "cf", "capex")]


def load_books(session: Session, isins: Iterable[str]) -> dict[str, Book]:
    """One Book per stock, over its whole ISIN chain (filings may sit under an older ISIN)."""
    wanted = {isin: chain_of(session, isin) for isin in isins}
    every = sorted({i for chain in wanted.values() for i in chain})
    rows = pd.DataFrame(session.execute(select(
        Fundamental.isin, Fundamental.statement, Fundamental.period_end, Fundamental.field,
        Fundamental.filing_date, Fundamental.value,
    ).where(Fundamental.isin.in_(every), Fundamental.statement.in_(STATEMENTS))).all(),
        columns=["isin", *COLUMNS])
    by_isin = dict(tuple(rows.groupby("isin"))) if not rows.empty else {}
    books = {}
    for isin, chain in wanted.items():
        parts = [by_isin[i] for i in chain if i in by_isin]
        frame = (pd.concat(parts).drop_duplicates(
            ["statement", "period_end", "field", "filing_date"]) if parts
            else pd.DataFrame(columns=["isin", *COLUMNS]))
        books[isin] = Book(frame)
    return books


def load_actions(session: Session, isin: str) -> list[Action]:
    """Splits and bonuses of the chain: shares multiply by 1 / adj_factor on the ex-date."""
    return sorted((ex, 1.0 / f) for ex, f in session.execute(
        select(CorporateAction.ex_date, CorporateAction.adj_factor).where(
            CorporateAction.isin.in_(chain_of(session, isin)),
            CorporateAction.action_type.in_(("SPLIT", "BONUS")),
            CorporateAction.adj_factor.is_not(None))))


def raw_closes(session: Session, isin: str, end: dt.date, days: Sequence[dt.date]) -> pd.Series:
    """The raw (as printed) close on or just before each date, nothing after `end`."""
    df = adjusted_prices(session, isin, end)
    out = pd.Series(float("nan"), index=list(days), dtype=float)
    if df.empty:
        return out
    raw = (df["close"] / df["factor"]).to_numpy()
    dates = list(df["date"])
    j = 0
    for day in days:
        while j < len(dates) and dates[j] <= day:
            j += 1
        if j and day - dates[j - 1] <= CLOSE_SLACK:
            out[day] = float(raw[j - 1])
    return out


def _fresh(end: dt.date | None, day: dt.date, max_days: int) -> bool:
    return end is not None and (day - end).days <= max_days


def _last(frame: pd.DataFrame, column: str) -> tuple[dt.date | None, float]:
    if frame.empty or column not in frame:
        return None, float("nan")
    s = frame[column].dropna()
    return (s.index[-1], float(s.iloc[-1])) if not s.empty else (None, float("nan"))


def stock_inputs(book: Book, actions: Sequence[Action], closes: pd.Series, *,
                 ev_gross: bool = False) -> pd.DataFrame:
    """One row per date of `closes` (ascending month-ends): the INPUTS, market cap, and
    `has_<field>` flags for the coverage table. `ev_gross`: EV without netting cash, for every
    stock (Tapetide has cash almost only for today's members: the robustness variant)."""
    rows = []
    for day, price in closes.items():
        st = book.as_of(day)
        # Counts on day's basis from what was known on day: quarters filed before it, splits
        # and bonuses with ex-date on or before it (audit correction, 2026-12-11).
        known = [a for a in actions if a[0] <= day]
        counts = share_counts(st.quarterly, known)
        g = growth.growth_inputs(st, counts)
        q = quality.quality_inputs(st, counts)
        annual = quality.annual_frame(st, counts)
        m = frameworks.mohanram_parts(st.quarterly, annual)
        quarter_ok = _fresh(g["_quarter_end"], day, QUARTER_DAYS)
        year_ok = _fresh(q["_year_end"], day, YEAR_DAYS)
        row: dict = {"date": day}
        for k in growth.SCORE_INPUTS:
            ok = year_ok if k == "sales_cagr_3y" else quarter_ok
            row[k] = g[k] if ok else math.nan
        for k in quality.SCORE_INPUTS:
            ok = (_fresh(q["_cash_year_end"], day, CASH_YEAR_DAYS) if k == "cash_conversion"
                  else year_ok)
            row[k] = q[k] if ok else math.nan
        for k in frameworks.MOHANRAM_PARTS:
            row[k] = m[k] if year_ok else math.nan
        sq = st.quarterly
        bs_end, borrowings = _last(st.balance_sheet, "borrowings")
        cash = (float(st.balance_sheet.at[bs_end, "cash_equivalents"])
                if bs_end is not None and "cash_equivalents" in st.balance_sheet
                and pd.notna(st.balance_sheet.at[bs_end, "cash_equivalents"]) else math.nan)
        if ev_gross:
            cash = 0.0
        if not _fresh(bs_end, day, YEAR_DAYS):
            borrowings = cash = math.nan
        count_end = (latest_count(counts, list(sq.index), eps=sq.get("eps"))
                     if not sq.empty else None)
        shares = (shares_on(counts, count_end, day, known)
                  if count_end is not None and quarter_ok else math.nan)
        y = valuation.yields(
            price=float(price), shares=shares,
            ttm_profit=valuation.ttm(sq, "profit") if quarter_ok else math.nan,
            ttm_ebitda=valuation.ttm(sq, "operating_profit") if quarter_ok else math.nan,
            borrowings=borrowings, cash=cash)
        row |= y
        frames = {"q": sq, "pl": st.profit_loss, "bs": st.balance_sheet, "cf": st.cash_flow}
        limits = {"q": QUARTER_DAYS, "pl": YEAR_DAYS, "bs": YEAR_DAYS, "cf": CASH_YEAR_DAYS}
        for label, key, column in RAW_FIELDS:
            end, value = _last(frames[key], column)
            row[f"has_{label}"] = _fresh(end, day, limits[key]) and math.isfinite(value)
        rows.append(row)
    out = pd.DataFrame(rows).set_index("date") if rows else pd.DataFrame(columns=INPUTS)
    if not out.empty:
        out["earnings_yield_vs_own"] = valuation.vs_own_history(out["earnings_yield"])
        out["ebitda_ev_vs_own"] = valuation.vs_own_history(out["ebitda_ev"])
    return out


def build_panel(session: Session, isins: Iterable[str], days: Sequence[dt.date],
                end: dt.date, *, ev_gross: bool = False) -> dict[str, pd.DataFrame]:
    """`stock_inputs` for every stock on every date in `days` (month-ends up to `end`)."""
    isins = sorted(set(isins))
    books = load_books(session, isins)
    return {isin: stock_inputs(books[isin], load_actions(session, isin),
                               raw_closes(session, isin, end, days), ev_gross=ev_gross)
            for isin in isins}
