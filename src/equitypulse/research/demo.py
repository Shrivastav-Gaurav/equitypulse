"""Aggregates for the demo pack (docs/demo): only summaries leave this module, never rows of
vendor data. Each input is an IC study's records table (one row per formation date x horizon
x factor, as written next to the research reports)."""

import datetime as dt

import pandas as pd

TRADING_DAYS_PER_YEAR = 252


def ic_by(records: pd.DataFrame, by: str) -> pd.DataFrame:
    """Mean IC, % positive and mean top-decile-minus-universe per factor x horizon x `by`
    ("year", or a column such as "regime"), over every scored month-end (overlapping for
    horizons over 1m)."""
    rows = records.dropna(subset=["ic"]).copy()
    if by == "year":
        rows["year"] = pd.to_datetime(rows["date"]).dt.year
    grouped = rows.groupby(["factor", "horizon", by])
    return pd.DataFrame({
        "months": grouped["ic"].size(),
        "mean_ic": grouped["ic"].mean(),
        "pct_positive": grouped["ic"].apply(lambda s: float((s > 0).mean())),
        "top_minus_ew": grouped["top_minus_ew"].mean(),
    }).reset_index()


def compounded(records: pd.DataFrame, factor: str, horizon: str) -> pd.DataFrame:
    """Growth of 1 in the top decile and in the equal-weight universe, compounding each
    formation date's forward return (meaningful for 1m, where the periods do not overlap)."""
    rows = records[(records["factor"] == factor) & (records["horizon"] == horizon)].copy()
    rows["date"] = pd.to_datetime(rows["date"]).dt.date
    rows = rows.sort_values("date").set_index("date")
    return pd.DataFrame({"top": (1 + rows["top_ret"].fillna(0)).cumprod(),
                         "universe": (1 + rows["ew_ret"].fillna(0)).cumprod()})


def max_drawdown(curve: pd.Series) -> float:
    return float((curve / curve.cummax() - 1).min())


def curve_stats(curve: pd.Series) -> dict[str, float]:
    """Total return, CAGR (calendar time), annualised daily volatility and max drawdown."""
    first, last = curve.index[0], curve.index[-1]
    years = ((last - first).days if isinstance(first, dt.date) else len(curve)) / 365.25
    total = float(curve.iloc[-1] / curve.iloc[0] - 1)
    vol = float(curve.pct_change().std() * TRADING_DAYS_PER_YEAR ** 0.5)
    return {"total_return": total, "cagr": (1 + total) ** (1 / years) - 1 if years else 0.0,
            "volatility": vol, "max_drawdown": max_drawdown(curve)}
