"""Markdown report for the fundamentals IC study, with its verdict against the stop rule."""

from __future__ import annotations

import datetime as dt
import math
from pathlib import Path

import pandas as pd
from pydantic import BaseModel, ConfigDict

from equitypulse.fundamentals import RESTATEMENT_CAVEAT
from equitypulse.research.fundamentals_ic import (
    FACTORS,
    HORIZONS,
    JUDGED_PRIMARY,
    JUDGED_SECONDARY,
    NAMES,
    PRIMARY,
    SECONDARY,
    THIN_RATIO,
    TOP_PICKS,
    Judged,
    Verdict,
    by_year_monthly,
    regime_split,
)
from equitypulse.research.ic import BAR_MEAN_IC, BAR_POSITIVE, ICStudy
from equitypulse.research.report import MembershipNote, _membership_section


class ReportInputs(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    study: ICStudy
    judged: dict[tuple[str, str], Judged]
    judged_without_thin: dict[tuple[str, str], Judged] | None
    verdict: Verdict
    verdict_without_thin: Verdict | None
    thin: list[int]
    coverage: pd.DataFrame        # coverage_by_year over every flag column
    filing_rules: pd.DataFrame    # statement x rule x group -> periods
    cash_king: pd.DataFrame
    membership: MembershipNote
    generated: dt.date
    variant: str | None = None  # a robustness run: what differs from the recorded definitions


def _pct(x: float) -> str:
    return "–" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x * 100:.1f}%"


def _num(x: float, digits: int = 3) -> str:
    return "–" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.{digits}f}"


def _judged_table(judged: dict[tuple[str, str], Judged], keys: list[tuple[str, str]]
                  ) -> list[str]:
    lines = ["| Factor | Horizon | Non-overlapping: periods, mean IC, % positive, t | "
             "Overlapping monthly: periods, mean IC, % positive, Newey-West t | "
             "Top-bottom decile spread (monthly) | Bar on both views |",
             "| --- | --- | --- | --- | --- | --- |"]
    for key in keys:
        j = judged.get(key)
        if j is None:
            continue
        n, o = j.non_overlapping, j.overlapping
        non = (f"{n.periods}, {n.mean_ic:+.3f}, {_pct(n.pct_positive)}, {n.t_stat:+.2f}"
               if n else "–")
        over = (f"{o.periods}, {o.mean_ic:+.3f}, {_pct(o.pct_positive)}, {o.t_stat:+.2f}"
                if o else "–")
        mark = ("**pass**" + ("" if j.significant else " (not significant)")) if j.passes \
            else "fail"
        lines.append(f"| {NAMES[key[0]]} | {key[1]} | {non} | {over} | "
                     f"{_pct(o.mean_spread) if o else '–'} | {mark} |")
    return lines


def _all_keys() -> list[tuple[str, str]]:
    return [(f, h) for f in FACTORS for h in HORIZONS]


def _coverage_table(cov: pd.DataFrame, columns: list[str], title: str) -> list[str]:
    years = sorted({y for y, _ in cov.index})
    lines = [f"**{title}** (share of eligible members, mean over month-ends; current / former)",
             "", "| Field | " + " | ".join(str(y) for y in years) + " |",
             "| --- |" + " --- |" * len(years)]
    for col in columns:
        cells = []
        for y in years:
            cur = cov[col].get((y, "current"), float("nan"))
            old = cov[col].get((y, "former"), float("nan"))
            cells.append(f"{_pct(cur)} / {_pct(old)}")
        lines.append(f"| {col} | " + " | ".join(cells) + " |")
    members = []
    for y in years:
        cur = cov["members"].get((y, "current"), float("nan"))
        old = cov["members"].get((y, "former"), float("nan"))
        members.append(f"{_num(cur, 0)} / {_num(old, 0)}")
    lines.append("| members per month-end | " + " | ".join(members) + " |")
    return lines + [""]


def write_fundamentals_report(r: ReportInputs, path: Path) -> None:
    s = r.study
    v = r.verdict
    lines = [
        "# Point-in-time IC: fundamentals factors and the recorded composites",
        "",
        f"Generated {r.generated}. Universe: {s.universe}, outside Financial Services. Formation "
        f"dates {s.start} to {s.end} (month-ends); locked holdout from {s.holdout}. Horizons "
        f"6m (126 trading days) and 12m (252). Definitions and the bar were recorded in "
        f"`docs/research/hypotheses.md` on 2026-12-09, before this was run.",
        "",
        f"> {RESTATEMENT_CAVEAT}",
        "",
        *([f"> **Robustness variant, not the recorded definition:** {r.variant}", ""]
          if r.variant else []),
        "## Verdict against the stop rule",
        "",
        f"Bar: mean IC > {BAR_MEAN_IC} and ≥ {BAR_POSITIVE:.0%} of periods positive, on both the "
        "non-overlapping and the overlapping monthly view.",
        "",
        *_judged_table(r.judged, JUDGED_PRIMARY + JUDGED_SECONDARY),
        "",
        f"**{v.decision}**",
        "",
    ]
    if v.passing:
        lines += ["Passing: " + ", ".join(v.passing) + ".", ""]
    if r.thin:
        lines += [f"Thin years (former members' usable coverage below {THIN_RATIO:.0%} of "
                  f"current members'): {', '.join(map(str, r.thin))}. The verdict uses every "
                  "year; without the thin years:", ""]
        if r.judged_without_thin and r.verdict_without_thin:
            lines += [*_judged_table(r.judged_without_thin, JUDGED_PRIMARY + JUDGED_SECONDARY),
                      "", f"Without the thin years: {r.verdict_without_thin.decision}", ""]
    else:
        lines += [f"No thin years: former members' usable coverage is at least {THIN_RATIO:.0%} "
                  "of current members' in every year.", ""]
    lines += ["## Every factor", "", *_judged_table(r.judged, _all_keys()), "",
              "Mohanram G, the equal-weight composite and momentum are reported, not judged.",
              ""]
    if r.thin and r.judged_without_thin:
        lines += ["### Without the thin years", "",
                  *_judged_table(r.judged_without_thin, _all_keys()), ""]
    lines += ["## By year (overlapping monthly view)", ""]
    for f, h in JUDGED_PRIMARY + JUDGED_SECONDARY:
        t = by_year_monthly(s, f, h)
        if t.empty:
            continue
        lines += [f"**{NAMES[f]}, {h}**", "", "| Year | Months | Mean IC | % positive | "
                  "Decile spread |", "| --- | --- | --- | --- | --- |"]
        for year, row in t.iterrows():
            lines.append(f"| {year}{' (thin)' if year in r.thin else ''} | {row['periods']:.0f} "
                         f"| {row['mean_ic']:+.3f} | {_pct(row['pct_positive'])} | "
                         f"{_pct(row['mean_spread'])} |")
        lines.append("")
    lines += ["## By regime (6m, overlapping monthly, Newey-West 5 lags)", "",
              "The regime gate halves 6m risk; it does not change rankings, so the IC is the same "
              "with or without it. Shown for the record.", "",
              "| Composite | Regime | Months | Mean IC | % positive | NW t |",
              "| --- | --- | --- | --- | --- | --- |"]
    for f in (PRIMARY, SECONDARY):
        for state, row in regime_split(s, f, "6m", 5).iterrows():
            lines.append(f"| {NAMES[f]} | {state} | {row['periods']:.0f} | "
                         f"{row['mean_ic']:+.3f} | {_pct(row['pct_positive'])} | "
                         f"{row['t_stat']:+.2f} |")
    lines += ["", "## Fundamentals coverage", "",
              "Eligible point-in-time members outside Financial Services on each month-end. "
              "Current = in the Nifty 500 now; former = not. A field counts when its latest "
              "period was public and recent on the date (a quarter within 200 days, a fiscal "
              "year within 550, a cash flow year within 730).", ""]
    cov = r.coverage
    lines += _coverage_table(cov, ["usable", "Reported growth", "Quality", "Valuation"],
                             "Usable fundamentals and factors")
    input_cols = [c for c in cov.columns if c.startswith("input ")]
    lines += _coverage_table(cov, input_cols, "Factor inputs")
    raw_cols = [c for c in cov.columns if c not in input_cols and c not in (
        "usable", "Reported growth", "Quality", "Valuation", "members")]
    lines += _coverage_table(cov, raw_cols, "Stored fields")
    lines += ["## Filing dates by rule", "",
              "Periods stored (stock x period), by statement and the rule that set their filing "
              "date.", "", "| Statement | Rule | Current members | Former members |",
              "| --- | --- | --- | --- |"]
    for (statement, rule), row in r.filing_rules.iterrows():
        lines.append(f"| {statement} | {rule} | {row.get('current', 0):.0f} | "
                     f"{row.get('former', 0):.0f} |")
    lines += ["", "## Intrinsic Value Cash King", ""]
    ck = r.cash_king
    if ck.empty:
        lines += ["No Cash King constituents mapped to ISINs.", ""]
    else:
        lines += ["Most Cash King holdings are financials or outside the Nifty 500, so few of its "
                  "names are in this universe at all.", ""]
        lines += [f"From {ck['date'].min()}: on each formation date, how many of the top "
                  f"{TOP_PICKS} by the primary composite Cash King held, and the mean primary "
                  "percentile of its own picks that were scored that day (50 = average).", "",
                  f"- Formation dates: {len(ck)}; Cash King names held: median "
                  f"{ck['held_names'].median():.0f}, of which scored here (non-financial, "
                  "eligible, momentum filter passed): median "
                  f"{ck['held_in_universe'].median():.0f}.",
                  f"- Top {TOP_PICKS} held by Cash King: mean {ck['top_held'].mean():.2f} "
                  f"(max {ck['top_held'].max():.0f}).",
                  f"- Cash King picks' mean primary percentile: "
                  f"{ck['ck_mean_pct'].mean():.1f}.", ""]
    lines += [
        "## Definitions and departures", "",
        "- EPS is profit attributable to owners over a share count on one basis: Tapetide's "
        "EPS mixes pre- and post-split bases, so each quarter's count (profit / EPS) is re-based "
        "with the stored split and bonus factors (2018 on). Market cap = raw close x that count "
        "on the date's basis.",
        "- EV = market cap + borrowings - cash from the latest annual balance sheet. About 300 "
        "stocks have no cash line in Tapetide's balance sheet; they get no EV/EBITDA input "
        "rather than a zero-cash guess, and Valuation rests on their earnings yield.",
        "- Piotroski's margin signal uses operating margin (Tapetide reports material cost as 0 "
        "for service companies); its share signal compares counts on one basis. Mohanram G uses "
        "6 of its 8 signals (no R&D or advertising data).",
        "- Own-history valuation inputs need 24 earlier month-ends of prices (stored from "
        "2018-07), so they start around mid-2020.",
        "- Beneish M, pledge and shareholding are not scored yet (deferred until Quality and "
        "Valuation pass).",
        "",
    ]
    lines += _membership_section(r.membership, s, "")
    path.write_text("\n".join(lines), encoding="utf-8")
