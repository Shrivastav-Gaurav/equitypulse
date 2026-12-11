"""The stop-rule verdict, the bar on both views, thin years and coverage (synthetic records)."""

import datetime as dt

import pandas as pd
import pytest

from equitypulse.research.fundamentals_ic import (
    INPUT_FACTORS,
    NAMES,
    PRIMARY,
    SECONDARY,
    coverage_by_year,
    judge,
    start_month_sensitivity,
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


def test_the_bar_must_hold_on_both_views_at_6m_and_12m():
    # The 2026-12-09 definition, kept by the audit corrections: every 12th (6th) month-end
    # negative, the rest positive: the overlapping view passes, the non-overlapping one fails.
    values = [0.08 if i % 12 else -0.05 for i in range(72)]
    j12 = judge(study({(PRIMARY, "12m"): values}), [PRIMARY])[(PRIMARY, "12m")]
    assert j12.overlapping.passes and not j12.non_overlapping.passes and not j12.passes
    six = [0.08 if i % 6 else -0.05 for i in range(72)]
    j6 = judge(study({(PRIMARY, "6m"): six}), [PRIMARY])[(PRIMARY, "6m")]
    assert j6.overlapping.passes and not j6.non_overlapping.passes and not j6.passes


def test_start_month_sensitivity_has_one_row_per_start_month():
    values = [0.08 if i % 12 else -0.05 for i in range(72)]
    t = start_month_sensitivity(study({(PRIMARY, "12m"): values}), PRIMARY, "12m")
    assert len(t) == 12 and list(t["periods"]) == [6] * 12
    assert t.iloc[0]["mean_ic"] == pytest.approx(-0.05) and t.iloc[0]["pct_positive"] == 0.0
    assert t.iloc[1:]["mean_ic"].tolist() == pytest.approx([0.08] * 11)
    assert t.iloc[0]["first"] == dt.date(2019, 1, 31)


def test_every_factor_input_is_scored_for_its_own_ic():
    assert len(INPUT_FACTORS) == 13 and "input_earnings_yield" in INPUT_FACTORS
    assert all(f in NAMES for f in INPUT_FACTORS)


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


def test_the_report_states_total_returns_the_12m_rule_inputs_and_start_months(tmp_path):
    from equitypulse.research.fundamentals_ic import FACTORS, INPUT_FACTORS
    from equitypulse.research.fundamentals_report import ReportInputs, write_fundamentals_report
    from equitypulse.research.report import MembershipNote

    ics = {(f, h): [0.03] * 72 for f in (*FACTORS, *INPUT_FACTORS) for h in ("6m", "12m")}
    s = study(ics)
    cov = coverage_by_year(pd.DataFrame([{"date": d, "current": c, "usable": True}
                                         for d in month_ends(24) for c in (True, False)]),
                           ["usable"])
    for name in ("Reported growth", "Quality", "Valuation"):
        cov[name] = 1.0
    judged = judge(s)
    path = tmp_path / "r.md"
    write_fundamentals_report(ReportInputs(
        study=s, judged=judged, judged_without_thin=None, verdict=verdict(judged),
        verdict_without_thin=None, thin=[], coverage=cov,
        filing_rules=pd.DataFrame({"current": [1], "former": [1]},
                                  index=pd.MultiIndex.from_tuples([("quarterly", "reported")])),
        cash_king=pd.DataFrame(), membership=MembershipNote(agreement=[], disagreements=0),
        generated=dt.date(2026, 12, 11), total_return=True,
        judged_inputs=judge(s, INPUT_FACTORS)), path)
    text = path.read_text(encoding="utf-8")
    assert "total return, cash dividends" in text
    assert "on both the non-overlapping and the overlapping monthly view, at 6m and at 12m" in text
    assert "## 12m sensitivities (not used for the verdict)" in text
    assert "## Each input on its own" in text and "Valuation: earnings_yield" in text
    assert "Passes from 12 of 12 start months (not used for the verdict)." in text
    assert "Audit corrections applied in this run" in text
