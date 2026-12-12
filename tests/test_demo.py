"""Aggregates for the demo pack: IC by year and regime, compounded deciles, curve statistics."""

import datetime as dt

import pandas as pd
import pytest

from equitypulse.research.demo import compounded, curve_stats, ic_by, max_drawdown


def records() -> pd.DataFrame:
    return pd.DataFrame({
        "date": ["2020-01-31", "2020-02-28", "2021-01-29", "2021-02-26"],
        "horizon": ["1m"] * 4, "factor": ["pct_momentum"] * 4,
        "ic": [0.1, -0.05, 0.2, float("nan")], "top_ret": [0.1, 0.0, 0.1, 0.2],
        "ew_ret": [0.05, 0.0, 0.0, 0.1], "top_minus_ew": [0.05, 0.0, 0.1, 0.1],
        "regime": ["normal", "risk_off", "normal", "normal"],
    })


def test_ic_by_year_counts_only_scored_months():
    out = ic_by(records(), "year").set_index("year")
    assert out.loc[2020, "months"] == 2 and out.loc[2020, "mean_ic"] == pytest.approx(0.025)
    assert out.loc[2020, "pct_positive"] == pytest.approx(0.5)
    assert out.loc[2021, "months"] == 1


def test_ic_by_regime_groups_on_the_formation_state():
    out = ic_by(records(), "regime").set_index("regime")
    assert out.loc["risk_off", "mean_ic"] == pytest.approx(-0.05)
    assert out.loc["normal", "months"] == 2


def test_compounded_top_decile_and_universe():
    out = compounded(records(), "pct_momentum", "1m")
    assert out["top"].iloc[-1] == pytest.approx(1.1 * 1.0 * 1.1 * 1.2)
    assert out["universe"].iloc[-1] == pytest.approx(1.05 * 1.1)
    assert out.index[0] == dt.date(2020, 1, 31)


def test_max_drawdown_and_cagr():
    days = pd.to_datetime(["2020-01-01", "2020-07-01", "2021-01-01"]).date
    curve = pd.Series([1.0, 0.5, 1.21], index=days)
    assert max_drawdown(curve) == pytest.approx(-0.5)
    stats = curve_stats(curve)
    assert stats["total_return"] == pytest.approx(0.21)
    assert stats["cagr"] == pytest.approx(0.21, abs=0.002)  # one year
