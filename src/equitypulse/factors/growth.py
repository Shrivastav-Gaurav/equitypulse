"""Reported growth inputs (spec, "Factors"): latest-quarter YoY and QoQ sales and EPS growth,
and the 3-year sales CAGR. EPS is profit over a share count on one basis (factors.shares), so a
split between the two quarters does not read as a collapse in earnings."""

from __future__ import annotations

import datetime as dt
import math

import pandas as pd

from equitypulse.factors.statements import Statements

SCORE_INPUTS = ["sales_yoy", "sales_qoq", "eps_yoy", "eps_qoq", "sales_cagr_3y"]
MIN_INPUTS = 2
TOLERANCE = dt.timedelta(days=20)
NAN = float("nan")


def change(value: float, base: float) -> float:
    """(value - base) / |base|: from a loss, a smaller loss or a profit is still growth."""
    if not (math.isfinite(value) and math.isfinite(base)) or base == 0:
        return NAN
    return (value - base) / abs(base)


def period_near(index: pd.Index, target: dt.date) -> dt.date | None:
    for end in index:
        if abs(end - target) <= TOLERANCE:
            return end
    return None


def _at(series: pd.Series, end: dt.date | None) -> float:
    if end is None:
        return NAN
    value = series.get(end, NAN)
    return float(value) if pd.notna(value) else NAN


def growth_inputs(st: Statements, counts: pd.Series) -> dict:
    out: dict = dict.fromkeys(SCORE_INPUTS, NAN) | {"_quarter_end": None, "_year_end": None}
    q = st.quarterly
    if not q.empty and "revenue" in q:
        sales = q["revenue"].dropna()
        if not sales.empty:
            last = sales.index[-1]
            out["_quarter_end"] = last
            prev = period_near(q.index, last - dt.timedelta(days=91))
            year_ago = period_near(q.index, last - dt.timedelta(days=365))
            out["sales_yoy"] = change(_at(q["revenue"], last), _at(q["revenue"], year_ago))
            out["sales_qoq"] = change(_at(q["revenue"], last), _at(q["revenue"], prev))
            if "profit" in q:
                eps = q["profit"] / counts.reindex(q.index)
                out["eps_yoy"] = change(_at(eps, last), _at(eps, year_ago))
                out["eps_qoq"] = change(_at(eps, last), _at(eps, prev))
    pl = st.profit_loss
    if not pl.empty and "revenue" in pl:
        sales = pl["revenue"].dropna()
        if not sales.empty:
            last = sales.index[-1]
            out["_year_end"] = last
            base = _at(pl["revenue"], period_near(pl.index, last - dt.timedelta(days=1096)))
            now = _at(pl["revenue"], last)
            if base > 0 and now > 0:
                out["sales_cagr_3y"] = (now / base) ** (1 / 3) - 1
    return out
