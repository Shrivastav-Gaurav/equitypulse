"""T27 for the fundamentals factors (T25) and the two recorded composites (T26).

Runs the IC study (research.ic) on the point-in-time Nifty 500 outside Financial Services at 6m
and 12m, with the factors and composites added through its `extra` hook, and judges them
against the stop rule in docs/research/hypotheses.md, using the operational definitions
recorded there on 2026-12-09 before any of this was run.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable, Iterable, Mapping

import pandas as pd
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from equitypulse.db.models import SmallcasePeriod
from equitypulse.factors import frameworks, growth, quality, valuation
from equitypulse.factors.cross_section import fundamental_cross_section
from equitypulse.factors.fundamental_panel import INPUTS, RAW_FIELDS
from equitypulse.factors.ranking import sector_percentiles
from equitypulse.research.ic import (
    BAR_MEAN_IC,
    BAR_POSITIVE,
    ICStudy,
    Summary,
    newey_west_t,
    summarise,
    summarise_overlapping,
)
from equitypulse.signal import VALUE_GROWTH, column_weights, composite, momentum_filter

HORIZONS = {"6m": 126, "12m": 252}
PRIMARY = "composite_value_growth"
EQUAL = "composite_value_growth_equal"
SECONDARY = "composite_momentum_6m"
FACTORS = ("pct_valuation", "pct_reported_growth", "pct_quality", "pct_mohanram", PRIMARY,
           EQUAL, SECONDARY, "pct_momentum")
NAMES = {"pct_valuation": "Valuation", "pct_reported_growth": "Reported growth",
         "pct_quality": "Quality", "pct_mohanram": "Mohanram G",
         PRIMARY: "Value with growth (primary)", EQUAL: "Value with growth, equal weights",
         SECONDARY: "6m momentum-led composite (secondary)", "pct_momentum": "Momentum"}
JUDGED_PRIMARY = [("pct_valuation", "6m"), ("pct_valuation", "12m"), (PRIMARY, "6m"),
                  (PRIMARY, "12m")]
JUDGED_SECONDARY = [(SECONDARY, "6m")]
THIN_RATIO = 0.8
CASH_KING = "Intrinsic Value Cash King"
TOP_PICKS = 20
FACTOR_INPUTS = {"Reported growth": (growth.SCORE_INPUTS, growth.MIN_INPUTS),
                 "Quality": (quality.SCORE_INPUTS, quality.MIN_INPUTS),
                 "Valuation": (valuation.SCORE_INPUTS, valuation.MIN_INPUTS)}
# Each input's own within-sector percentile, scored for its IC (reported, not judged).
INPUT_OF = {f"input_{k}": (name, k) for name, (cols, _) in FACTOR_INPUTS.items() for k in cols}
INPUT_FACTORS = tuple(INPUT_OF)
NAMES |= {f: f"{name}: {k}" for f, (name, k) in INPUT_OF.items()}
STUDY_FACTORS = (*FACTORS, *INPUT_FACTORS)
# Audit corrections (2026-12-11): 12m is judged on the overlapping monthly view alone; the
# every-12th-month view is a sensitivity, shown for each start month. 6m needs both views.
OVERLAPPING_ONLY = frozenset({"12m"})


class FundamentalHook:
    """The IC study's `extra`: T25 factors and T26 composites for one date's eligible stocks.
    Keeps every stock's scores and coverage flags for the report."""

    def __init__(self, panel: Mapping[str, pd.DataFrame], weights_6m: Mapping[str, float],
                 current: frozenset[str]) -> None:
        self.panel = panel
        self.value_growth = column_weights(weights_6m, VALUE_GROWTH)
        self.momentum_led = column_weights(weights_6m)
        self.current = current
        self.scores: list[pd.DataFrame] = []
        self.coverage: list[pd.DataFrame] = []

    def __call__(self, d: dt.date, inputs: pd.DataFrame, sectors: pd.Series,
                 price: pd.DataFrame) -> pd.DataFrame:
        rows = {isin: self.panel[isin].loc[d] for isin in inputs.index
                if isin in self.panel and d in self.panel[isin].index}
        frame = pd.DataFrame(rows).T.reindex(inputs.index)
        inp = frame.reindex(columns=INPUTS).astype(float)
        fac = fundamental_cross_section(inp, sectors)
        fac["pct_mohanram"] = sector_percentiles(fac["mohanram_g"], sectors)
        for column, (_, k) in INPUT_OF.items():
            fac[column] = sector_percentiles(inp[k], sectors)
        keep = momentum_filter(inputs["ret_6m"].astype(float), sectors)
        raw = pd.DataFrame({
            PRIMARY: composite(fac, self.value_growth).where(keep),
            EQUAL: composite(fac, dict.fromkeys(self.value_growth, 1.0)).where(keep),
            SECONDARY: composite(fac.join(price[["pct_momentum"]]), self.momentum_led),
        })
        for column in raw:
            fac[column] = sector_percentiles(raw[column], sectors)
        self.scores.append(fac.assign(date=d, sector=sectors,
                                      raw_value_growth=raw[PRIMARY]))
        present = {name: inp[cols].notna().sum(axis=1) >= need
                   for name, (cols, need) in FACTOR_INPUTS.items()}
        cov = pd.DataFrame(present)
        cov["usable"] = cov.sum(axis=1) >= 2
        cov = cov.join(inp.notna().add_prefix("input "))
        flags = frame.reindex(columns=[f"has_{label}" for label, _, _ in RAW_FIELDS])
        cov = cov.join(flags.fillna(False).astype(bool).rename(columns=lambda c: c[4:]))
        cov["current"] = [isin in self.current for isin in cov.index]
        self.coverage.append(cov.assign(date=d))
        return fac


# ── coverage ──────────────────────────────────────────────────────────────────


def coverage_by_year(coverage: pd.DataFrame, columns: Iterable[str]) -> pd.DataFrame:
    """Per year and member group: the mean over month-ends of the share of eligible members
    with each column true."""
    cov = coverage.copy()
    cov["year"] = [d.year for d in cov["date"]]
    cov["group"] = cov["current"].map({True: "current", False: "former"})
    cols = list(columns)
    per_date = cov.groupby(["year", "group", "date"])[cols].mean()
    out = per_date.groupby(level=["year", "group"]).mean()
    counts = cov.groupby(["year", "group", "date"]).size().groupby(level=["year", "group"]
                                                                   ).mean()
    return out.assign(members=counts.round(0))


def thin_years(by_year: pd.DataFrame, column: str = "usable") -> list[int]:
    """Years where former members' coverage is below THIN_RATIO of current members'."""
    wide = by_year[column].unstack("group")
    if "former" not in wide or "current" not in wide:
        return []
    thin = wide["former"] < THIN_RATIO * wide["current"]
    return sorted(int(y) for y in wide.index[thin.fillna(False)])


# ── judging ───────────────────────────────────────────────────────────────────


class Judged(BaseModel):
    factor: str
    horizon: str
    non_overlapping: Summary | None
    overlapping: Summary | None

    @property
    def passes(self) -> bool:
        if self.horizon in OVERLAPPING_ONLY:
            return bool(self.overlapping and self.overlapping.passes)
        return bool(self.non_overlapping and self.overlapping and self.non_overlapping.passes
                    and self.overlapping.passes)

    @property
    def significant(self) -> bool:
        return bool(self.overlapping and abs(self.overlapping.t_stat) >= 2.0)


def judge(study: ICStudy, factors: Iterable[str] = FACTORS) -> dict[tuple[str, str], Judged]:
    factors = list(factors)
    non = {(s.factor, s.horizon): s for s in summarise(study, factors)}
    over = {(s.factor, s.horizon): s for s in summarise_overlapping(study, factors)}
    return {(f, h): Judged(factor=f, horizon=h, non_overlapping=non.get((f, h)),
                           overlapping=over.get((f, h)))
            for f in factors for h in HORIZONS}


def start_month_sensitivity(study: ICStudy, factor: str, horizon: str = "12m",
                            step: int = 12) -> pd.DataFrame:
    """The non-overlapping view from each of the `step` possible start months: periods, mean
    IC and share positive. One start month is an accident of the calendar; all of them show
    how much the non-overlapping view depends on it."""
    rows = study.records[(study.records["factor"] == factor)
                         & (study.records["horizon"] == horizon)].dropna(subset=["ic"])
    rows = rows.sort_values("date")
    out = []
    for offset in range(step):
        part = rows.iloc[offset::step]
        if part.empty:
            continue
        out.append({"offset": offset, "first": part["date"].iloc[0], "periods": len(part),
                    "mean_ic": float(part["ic"].mean()),
                    "pct_positive": float((part["ic"] > 0).mean())})
    return pd.DataFrame(out)


def without_years(study: ICStudy, years: Iterable[int]) -> ICStudy:
    drop = set(years)
    keep = [d.year not in drop for d in study.records["date"]]
    return study.model_copy(update={"records": study.records[keep]})


class Verdict(BaseModel):
    primary_passes: bool
    secondary_passes: bool
    passing: list[str]
    decision: str


def verdict(judged: Mapping[tuple[str, str], Judged]) -> Verdict:
    """The stop rule, as recorded in docs/research/hypotheses.md."""
    primary = [k for k in JUDGED_PRIMARY if judged[k].passes]
    secondary = [k for k in JUDGED_SECONDARY if judged[k].passes]
    passing = [f"{NAMES[f]} {h}" for f, h in primary + secondary]
    if primary:
        decision = ("The primary passes: value with growth goes on to the backtest, where it must "
                    "still beat its benchmark after tax. The secondary does not continue.")
    elif secondary:
        decision = ("The primary fails. The 6m momentum-led composite passes the bar, so it "
                    "continues to the backtest, where it must still beat its benchmark after tax.")
    else:
        decision = ("The primary fails and the 6m momentum-led composite fails the bar too: "
                    "by the recorded stop rule, Phase 1a stops.")
    return Verdict(primary_passes=bool(primary), secondary_passes=bool(secondary),
                   passing=passing, decision=decision)


# ── Cash King ─────────────────────────────────────────────────────────────────


def cash_king(session: Session, scores: pd.DataFrame, family: Callable[[str], list[str]]
              ) -> pd.DataFrame:
    """Per formation date from Cash King's first constituents: how many of the top
    TOP_PICKS by the primary composite it held, and how its own in-universe picks score."""
    periods = session.execute(select(SmallcasePeriod.period_start, SmallcasePeriod.period_end,
                                     SmallcasePeriod.isin).where(
        SmallcasePeriod.smallcase == CASH_KING, SmallcasePeriod.isin.is_not(None))).all()
    if not periods:
        return pd.DataFrame()
    start = min(p[0] for p in periods)
    rows = []
    for d, day in scores[scores["date"] >= start].groupby("date"):
        held = {i for s, e, isin in periods if s <= d and (e is None or e >= d)
                for i in family(isin)}
        ranked = day.dropna(subset=["raw_value_growth"])
        top = set(ranked.nlargest(TOP_PICKS, "raw_value_growth").index)
        ck_in = [i for i in ranked.index if i in held]
        rows.append({"date": d, "held_names": len({i for s, e, i in periods
                                                   if s <= d and (e is None or e >= d)}),
                     "held_in_universe": len(ck_in), "top_held": len(top & held),
                     "ck_mean_pct": float(ranked.loc[ck_in, PRIMARY].mean()) if ck_in
                     else float("nan"), "scored": len(ranked)})
    return pd.DataFrame(rows)


# ── by year ───────────────────────────────────────────────────────────────────


def by_year_monthly(study: ICStudy, factor: str, horizon: str) -> pd.DataFrame:
    rows = study.records[(study.records["factor"] == factor)
                         & (study.records["horizon"] == horizon)].dropna(subset=["ic"])
    years = pd.Series([d.year for d in rows["date"]], index=rows.index)
    return rows.groupby(years).agg(periods=("ic", "size"), mean_ic=("ic", "mean"),
                                   pct_positive=("ic", lambda s: (s > 0).mean()),
                                   mean_spread=("spread", "mean"))


def regime_split(study: ICStudy, factor: str, horizon: str, lags: int) -> pd.DataFrame:
    rows = study.records[(study.records["factor"] == factor)
                         & (study.records["horizon"] == horizon)].dropna(subset=["ic"])
    return pd.DataFrame({
        state: {"periods": len(g), "mean_ic": g["ic"].mean(),
                "pct_positive": (g["ic"] > 0).mean(),
                "t_stat": newey_west_t(g.sort_values("date")["ic"].tolist(), lags=lags)}
        for state, g in rows.groupby("regime")}).T


__all__ = ["BAR_MEAN_IC", "BAR_POSITIVE", "FundamentalHook", "cash_king", "coverage_by_year",
           "judge", "thin_years", "verdict", "frameworks"]
