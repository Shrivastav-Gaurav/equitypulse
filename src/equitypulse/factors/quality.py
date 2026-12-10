"""Quality inputs for non-financials (spec, "Factors"; user's 2026-12-09 scope): ROCE over 3-5
years, D/E, Piotroski F and cash conversion. Beneish M and pledge are not scored yet."""

from __future__ import annotations

import datetime as dt
import math
from collections.abc import Sequence

import pandas as pd

from equitypulse.factors import frameworks
from equitypulse.factors.statements import Statements

SCORE_INPUTS = ["roce", "neg_de", "piotroski", "cash_conversion"]
MIN_INPUTS = 2
ROCE_YEARS, ROCE_MIN_YEARS = 5, 3
NAN = float("nan")

_PL = ["revenue", "profit", "ebit", "operating_profit"]
_BS = ["total_assets", "borrowings", "share_capital", "reserves", "current_assets",
       "current_liabilities", "cash_equivalents"]
_CF = {"cash_from_operations": "cfo", "capex": "capex"}


def annual_frame(st: Statements, counts: pd.Series) -> pd.DataFrame:
    """Profit and loss, balance sheet and cash flow by fiscal year end, with the share count
    of the quarter ending on that date."""
    parts = [st.profit_loss.reindex(columns=_PL),
             st.balance_sheet.reindex(columns=_BS),
             st.cash_flow.reindex(columns=list(_CF)).rename(columns=_CF)]
    frame = pd.concat(parts, axis=1).sort_index()
    frame["shares"] = counts.reindex(frame.index) if len(counts) else NAN
    frame["equity"] = frame["share_capital"] + frame["reserves"]
    return frame


def neg_debt_to_equity(borrowings: float, equity: float) -> float:
    """Minus D/E, so higher is better; negative equity is the worst there is."""
    if not (math.isfinite(borrowings) and math.isfinite(equity)):
        return NAN
    if equity <= 0:
        return -math.inf
    return -borrowings / equity


def cash_conversion(cfo: Sequence[float], profit: Sequence[float]) -> float:
    total = sum(profit)
    return sum(cfo) / total if total > 0 else NAN


def quality_inputs(st: Statements, counts: pd.Series) -> dict:
    out: dict = dict.fromkeys(SCORE_INPUTS, NAN) | {"_year_end": None, "_cash_year_end": None}
    frame = annual_frame(st, counts)
    pl = frame.dropna(subset=["revenue"])
    if pl.empty:
        return out
    out["_year_end"] = pl.index[-1]
    recent = pl.iloc[-ROCE_YEARS:]
    capital = recent["equity"] + recent["borrowings"]
    roce = (recent["ebit"] / capital.where(capital > 0)).dropna()
    if len(roce) >= ROCE_MIN_YEARS:
        out["roce"] = float(roce.mean())
    last = pl.iloc[-1]
    out["neg_de"] = neg_debt_to_equity(float(last["borrowings"]), float(last["equity"]))
    out["piotroski"] = frameworks.piotroski_score(frameworks.piotroski_signals(frame))
    cash = frame.dropna(subset=["cfo", "profit"])
    if len(cash) >= 3:
        last3 = cash.iloc[-3:]
        if (last3.index[-1] - last3.index[0]) <= dt.timedelta(days=2 * 366 + 30):
            out["_cash_year_end"] = last3.index[-1]
            out["cash_conversion"] = cash_conversion(last3["cfo"].tolist(),
                                                     last3["profit"].tolist())
    return out
