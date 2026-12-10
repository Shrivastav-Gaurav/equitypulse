"""The stop-rule verdict, the bar on both views, thin years and coverage (synthetic records)."""

import datetime as dt

import pandas as pd

from equitypulse.research.fundamentals_ic import (
    PRIMARY,
    SECONDARY,
    coverage_by_year,
    judge,
    thin_years,
    verdict,
    without_years,
)
from equitypulse.research.ic import Gates, ICStudy


def month_ends(n: int, start=(2019, 1)) -> list[dt.date]:
    out = []
    y, m = start
    for _ in range(n):
        nxt = dt.date(y + (m == 12), m % 12 + 1, 1)
        out.append(nxt - dt.timedelta(days=1))
        y, m = nxt.year, nxt.month
    return out


def study(ics: dict[tuple[str, str], list[float]]) -> ICStudy:
    rows = []
    for (factor, horizon), values in ics.items():
        for d, ic in zip(month_ends(len(values)), values, strict=True):
            rows.append({"date": d, "horizon": horizon, "factor": factor, "ic": ic,
                         "spread": 0.0, "top_ret": 0.0, "ew_ret": 0.0, "top_minus_ew": 0.0,
                         "n": 100, "n_fallback": 0, "regime": "normal"})
    return ICStudy(universe="T", survivorship_biased=False, start=dt.date(2019, 1, 1),
                   end=dt.date(2025, 11, 30), holdout=dt.date(2025, 12, 1), gates=Gates(),
                   records=pd.DataFrame(rows), eligible_counts=pd.Series(dtype=float),
                   member_counts=pd.Series(dtype=float))


def test_the_bar_must_hold_on_both_views():
    # Monthly ICs alternate so that every 12th month-end is negative: overlapping passes,
    # non-overlapping (every 12th) fails.
    values = [0.08 if i % 12 else -0.05 for i in range(72)]
    j = judge(study({(PRIMARY, "12m"): values}), [PRIMARY])[(PRIMARY, "12m")]
    assert j.overlapping.passes and not j.non_overlapping.passes and not j.passes


def test_the_stop_rule_stops_only_when_primary_and_secondary_both_fail():
    good, bad = [0.05] * 72, [-0.01] * 72
    fail_all = {(f, h): bad for f in ("pct_valuation", PRIMARY, SECONDARY) for h in ("6m", "12m")}
    v = verdict(judge(study(fail_all), ["pct_valuation", PRIMARY, SECONDARY]))
    assert not v.primary_passes and not v.secondary_passes and "Phase 1a stops" in v.decision
    secondary_only = fail_all | {(SECONDARY, "6m"): good}
    v = verdict(judge(study(secondary_only), ["pct_valuation", PRIMARY, SECONDARY]))
    assert v.secondary_passes and "continues to the backtest" in v.decision
    valuation_12m = fail_all | {("pct_valuation", "12m"): good}
    v = verdict(judge(study(valuation_12m), ["pct_valuation", PRIMARY, SECONDARY]))
    assert v.primary_passes and v.passing == ["Valuation 12m"]


def test_a_year_is_thin_when_former_coverage_is_below_80_percent_of_current():
    rows = []
    for d in month_ends(24):
        for i in range(10):
            rows.append({"date": d, "current": True, "usable": True})
            usable = i < (5 if d.year == 2019 else 9)
            rows.append({"date": d, "current": False, "usable": usable})
    by_year = coverage_by_year(pd.DataFrame(rows), ["usable"])
    assert by_year.loc[(2019, "former"), "usable"] == 0.5
    assert thin_years(by_year) == [2019]


def test_dropping_thin_years_removes_their_formation_dates():
    s = study({(PRIMARY, "6m"): [0.05] * 24})
    assert {d.year for d in without_years(s, [2019]).records["date"]} == {2020}
