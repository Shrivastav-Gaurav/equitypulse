"""Piotroski F and Mohanram G for non-financials, from annual statements as public on a date.

Piotroski (2000), nine binary signals on the latest fiscal year t against t-1. Two departures
forced by the data: the margin signal uses operating margin, as Tapetide reports material cost
as 0 for service companies; "no new shares" compares share counts on one basis
(factors.shares), so a bonus or split is not read as issuance. The score is 9 x passed /
available and needs 7 signals.

Mohanram (2005) G: 6 of its 8 signals (R&D and advertising intensity are not in the data),
each against the sector median of the same date; 6 x passed / available, needs 4.
"""

from __future__ import annotations

import datetime as dt
import math

import pandas as pd

from equitypulse.factors.ranking import MIN_SECTOR_SIZE, UNKNOWN_SECTOR

NAN = float("nan")
MIN_PIOTROSKI_SIGNALS = 7
MIN_MOHANRAM_SIGNALS = 4
SHARE_TOLERANCE = 1.01  # less than 1% more shares counts as none issued (rounding)


def _consecutive(a: dt.date, b: dt.date) -> bool:
    return 330 <= (b - a).days <= 400


def _v(row: pd.Series | None, col: str) -> float:
    if row is None:
        return NAN
    value = row.get(col, NAN)
    return float(value) if pd.notna(value) else NAN


def _cmp(a: float, b: float, *, greater: bool = True) -> bool | None:
    if not (math.isfinite(a) and math.isfinite(b)):
        return None
    return a > b if greater else a < b


def _ratio(a: float, b: float) -> float:
    return a / b if math.isfinite(a) and math.isfinite(b) and b != 0 else NAN


def piotroski_signals(annual: pd.DataFrame) -> dict[str, bool | None]:
    """`annual`: quality.annual_frame, rows with a profit and loss statement, ascending."""
    rows = annual.dropna(subset=["revenue"]) if "revenue" in annual else annual.iloc[0:0]
    names = ["roa_positive", "cfo_positive", "roa_up", "accruals", "leverage_down",
             "liquidity_up", "no_new_shares", "margin_up", "turnover_up"]
    if len(rows) < 2 or not _consecutive(rows.index[-2], rows.index[-1]):
        return dict.fromkeys(names)
    t, p = rows.iloc[-1], rows.iloc[-2]
    pp = rows.iloc[-3] if len(rows) >= 3 and _consecutive(rows.index[-3], rows.index[-2]) \
        else None
    ta_begin_t = _v(p, "total_assets")
    ta_begin_p = _v(pp, "total_assets") if pp is not None else NAN
    roa_t = _ratio(_v(t, "profit"), ta_begin_t)
    if math.isfinite(ta_begin_p):
        roa_p = _ratio(_v(p, "profit"), ta_begin_p)
        roa_t_cmp = roa_t
    else:  # no t-2 balance sheet: compare both years on year-end assets
        roa_p = _ratio(_v(p, "profit"), _v(p, "total_assets"))
        roa_t_cmp = _ratio(_v(t, "profit"), _v(t, "total_assets"))
    cfo = _v(t, "cfo")
    lev_t = _ratio(_v(t, "borrowings"), _v(t, "total_assets"))
    lev_p = _ratio(_v(p, "borrowings"), _v(p, "total_assets"))
    leverage_down = (True if lev_t == 0 and lev_p == 0 else _cmp(lev_t, lev_p, greater=False))
    shares_t, shares_p = _v(t, "shares"), _v(p, "shares")
    no_new = (None if not (math.isfinite(shares_t) and math.isfinite(shares_p))
              else shares_t <= shares_p * SHARE_TOLERANCE)
    turnover_t = _ratio(_v(t, "revenue"), ta_begin_t)
    turnover_p = (_ratio(_v(p, "revenue"), ta_begin_p) if math.isfinite(ta_begin_p)
                  else _ratio(_v(p, "revenue"), _v(p, "total_assets")))
    if not math.isfinite(ta_begin_p):
        turnover_t = _ratio(_v(t, "revenue"), _v(t, "total_assets"))
    return {
        "roa_positive": None if not math.isfinite(roa_t) else roa_t > 0,
        "cfo_positive": None if not math.isfinite(cfo) else cfo > 0,
        "roa_up": _cmp(roa_t_cmp, roa_p),
        "accruals": _cmp(cfo, _v(t, "profit")),
        "leverage_down": leverage_down,
        "liquidity_up": _cmp(_ratio(_v(t, "current_assets"), _v(t, "current_liabilities")),
                             _ratio(_v(p, "current_assets"), _v(p, "current_liabilities"))),
        "no_new_shares": no_new,
        "margin_up": _cmp(_ratio(_v(t, "operating_profit"), _v(t, "revenue")),
                          _ratio(_v(p, "operating_profit"), _v(p, "revenue"))),
        "turnover_up": _cmp(turnover_t, turnover_p),
    }


def piotroski_score(signals: dict[str, bool | None]) -> float:
    known = [s for s in signals.values() if s is not None]
    if len(known) < MIN_PIOTROSKI_SIGNALS:
        return NAN
    return 9.0 * sum(known) / len(known)


# ── Mohanram G ────────────────────────────────────────────────────────────────

MOHANRAM_PARTS = ["roa", "cfroa", "cfo_minus_ni", "earnings_var", "sales_growth_var",
                  "capex_intensity"]


def mohanram_parts(st_quarterly: pd.DataFrame, annual: pd.DataFrame) -> dict[str, float]:
    out = dict.fromkeys(MOHANRAM_PARTS, NAN)
    rows = annual.dropna(subset=["revenue"]) if "revenue" in annual else annual.iloc[0:0]
    if rows.empty:
        return out
    t = rows.iloc[-1]
    ta = _v(t, "total_assets")
    prev = rows.iloc[-2] if len(rows) >= 2 and _consecutive(rows.index[-2], rows.index[-1]) \
        else None
    avg_ta = (ta + _v(prev, "total_assets")) / 2 if prev is not None else ta
    if not math.isfinite(avg_ta):
        avg_ta = ta
    out["roa"] = _ratio(_v(t, "profit"), avg_ta)
    out["cfroa"] = _ratio(_v(t, "cfo"), avg_ta)
    cfo, profit = _v(t, "cfo"), _v(t, "profit")
    out["cfo_minus_ni"] = cfo - profit if math.isfinite(cfo) and math.isfinite(profit) else NAN
    capex = _v(t, "capex")
    out["capex_intensity"] = _ratio(abs(capex), ta) if math.isfinite(capex) else NAN
    q = st_quarterly
    if not q.empty and math.isfinite(ta) and ta > 0:
        if "profit" in q:
            roa_q = (q["profit"] / ta).dropna().iloc[-12:]
            if len(roa_q) >= 8:
                out["earnings_var"] = float(roa_q.std(ddof=1))
        if "revenue" in q:
            sales = q["revenue"]
            yoy = []
            ends = list(q.index)
            for end in ends[-12:]:
                base = next((e for e in ends if abs(e - (end - dt.timedelta(days=365)))
                             <= dt.timedelta(days=20)), None)
                if base is not None and pd.notna(sales.get(end)) and pd.notna(sales.get(base)) \
                        and sales[base] != 0:
                    yoy.append((sales[end] - sales[base]) / abs(sales[base]))
            if len(yoy) >= 8:
                out["sales_growth_var"] = float(pd.Series(yoy).std(ddof=1))
    return out


def sector_medians(values: pd.Series, sectors: pd.Series, *, min_size: int = MIN_SECTOR_SIZE
                   ) -> pd.Series:
    """Each stock's sector median, or the whole cross-section's where the sector has fewer
    than `min_size` values or no sector (the percentile ranks' fallback rule)."""
    sectors = sectors.reindex(values.index)
    known = sectors.notna() & (sectors != UNKNOWN_SECTOR)
    overall = values.median()
    out = pd.Series(overall, index=values.index, dtype=float)
    for sector, idx in values.groupby(sectors.where(known)).groups.items():
        group = values.loc[idx]
        if group.notna().sum() >= min_size:
            out.loc[idx] = group.median()
        del sector
    return out


def mohanram_g(parts: pd.DataFrame, sectors: pd.Series, *, min_size: int = MIN_SECTOR_SIZE
               ) -> pd.Series:
    def med(col: str) -> pd.Series:
        return sector_medians(parts[col], sectors, min_size=min_size)

    signals = pd.DataFrame({
        "roa": parts["roa"] > med("roa"),
        "cfroa": parts["cfroa"] > med("cfroa"),
        "cfo_minus_ni": parts["cfo_minus_ni"] > 0,
        "earnings_var": parts["earnings_var"] < med("earnings_var"),
        "sales_growth_var": parts["sales_growth_var"] < med("sales_growth_var"),
        "capex_intensity": parts["capex_intensity"] > med("capex_intensity"),
    }).astype(float)
    signals = signals.where(parts[MOHANRAM_PARTS].notna().to_numpy())
    known = signals.notna().sum(axis=1)
    return (6.0 * signals.sum(axis=1) / known).where(known >= MIN_MOHANRAM_SIGNALS)
