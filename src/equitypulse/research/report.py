"""Markdown report for an IC study. Every heading names the universe's status, so a
survivorship-biased result cannot be quoted without its caveat, and a point-in-time result is
never quoted without its membership agreement."""

import datetime as dt
from pathlib import Path

from pydantic import BaseModel, Field

from equitypulse.membership_merge import ListAgreement
from equitypulse.research.ic import (
    BAR_MEAN_IC,
    BAR_POSITIVE,
    FACTORS,
    MIN_STOCKS,
    NON_OVERLAP_STEP,
    RESEARCH_ONLY,
    VARIANTS,
    ICStudy,
    Summary,
    by_regime,
    by_year,
    summarise,
    summarise_overlapping,
)

NAMES = {"pct_momentum": "Momentum", "pct_volume_delivery": "Volume and delivery",
         "pct_momentum_volscaled": "Volatility-scaled momentum"}
HORIZON_ORDER = ["1m", "3m", "6m", "10d"]
GATED = [h for h in HORIZON_ORDER if h not in RESEARCH_ONLY]
T_SIGNIFICANT = 2.0


class MembershipNote(BaseModel):
    """How far the point-in-time universe can be trusted (spec, membership rule 5)."""

    agreement: list[ListAgreement]
    names: dict[str, str] = Field(default_factory=dict)
    disagreements: int  # list-date disagreements logged to data_audit
    uncertain_excluded: dict[dt.date, int] = Field(default_factory=dict)  # per formation date
    not_found: list[str] = Field(default_factory=list)  # unknown to Tapetide
    sector_unknown: int = 0
    members_total: int = 0


def _pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def _order(s: Summary) -> tuple[int, int]:
    factors = [*FACTORS, *VARIANTS]
    return factors.index(s.factor), HORIZON_ORDER.index(s.horizon)


def _summary_table(summaries: list[Summary]) -> list[str]:
    lines = ["| Factor | Horizon | Evaluated on | Periods | Mean IC | % positive | t | "
             "Top-bottom decile spread | Top decile minus EW | Passes bar |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for s in summaries:
        horizon = f"{s.horizon} (research)" if s.research_only else s.horizon
        lines.append(
            f"| {NAMES[s.factor]} | {horizon} | {s.evaluation} | {s.periods} | {s.mean_ic:.3f} | "
            f"{_pct(s.pct_positive)} | {s.t_stat:.2f} | {_pct(s.mean_spread)} | "
            f"{_pct(s.mean_top_minus_ew)} | {'yes' if s.passes else 'no'} |"
        )
    return lines


def write_report(
    study: ICStudy,
    path: Path,
    *,
    generated: dt.date,
    membership: MembershipNote | None = None,
) -> list[Summary]:
    summaries = sorted(summarise(study), key=_order)
    pit = not study.survivorship_biased
    label = study.universe
    tag = f" [{'point-in-time' if pit else 'SURVIVORSHIP-BIASED'}]"
    title = ("Point-in-time IC: do price factors predict returns?" if pit
             else "Smoke test: do price factors predict returns?")
    lines = [
        f"# {title}{tag}",
        "",
        f"Generated {generated}. Universe: **{label}**. Window {study.start} to {study.end}; "
        f"the locked holdout starts {study.holdout} and was not read.",
        "",
    ]
    if study.known_sectors_only:
        lines += [
            "> **Robustness run: known-sector stocks only.** Stocks without a sector are left "
            "out. The run that counts for gate check 4 keeps them, ranked against the whole "
            "eligible universe (sector_source = fallback).",
            "",
        ]
    elif pit and "n_fallback" in study.records:
        mom = study.records[study.records["factor"] == "pct_momentum"]
        fb = mom.groupby("date")["n_fallback"].max()
        if len(fb):
            lines += [
                f"Stocks ranked on the whole-universe fallback (no sector, or a sector under 8 "
                f"stocks; sector_source = fallback): median {fb.median():.0f} per formation "
                f"date (max {fb.max():.0f}).",
                "",
            ]
    if not pit:
        lines += [
            "> **SURVIVORSHIP-BIASED.** The universe is today's index members applied to every "
            "past date, so stocks that fell out of the index (often after falling) are missing. "
            "This flatters momentum. A pass here is only encouraging; a fail is a stop signal.",
            "",
        ]
    overlapping = sorted(summarise_overlapping(study), key=_order)
    if pit:
        lines += _gate_verdict(summaries, overlapping, membership, tag)
    else:
        lines += [_verdict(summaries, tag), ""]

    lines += [f"## Summary by factor and horizon{tag}", "", *_summary_table(summaries)]
    lines += ["", f"Bar: mean IC > {BAR_MEAN_IC} and positive in at least "
              f"{BAR_POSITIVE:.0%} of evaluated periods. Spreads and excess returns are mean "
              "forward returns per period over the horizon, before costs and tax.", ""]

    lines += [f"## 3m and 6m on every month-end, Newey-West t{tag}", "",
              "Consecutive month-ends share most of a 3m or 6m forward window, so these ICs are "
              "autocorrelated; t uses Newey-West (Bartlett) errors with horizon months - 1 lags. "
              "Shown alongside the non-overlapping view above, not instead of it.", "",
              *_summary_table(overlapping), ""]

    lines += [f"## Top-decile momentum vs the equal-weight universe{tag}", "",
              "| Horizon | Periods | Top decile, compounded | Equal weight, compounded | "
              "Mean excess per period |", "| --- | --- | --- | --- | --- |"]
    for s in summaries:
        if s.factor == "pct_momentum":
            lines.append(f"| {s.horizon} | {s.periods} | {_pct(s.top_growth)} | "
                         f"{_pct(s.ew_growth)} | {_pct(s.mean_top_minus_ew)} |")
    lines += ["", "Compounded over the evaluated (non-overlapping for 3m/6m) periods; 1m and 10d "
              "compound monthly, so 10d leaves cash idle between formation dates.", ""]

    if "regime" in study.records.columns:
        lines += [f"## IC by regime-gate state{tag}", "",
                  "State on the formation date: risk_off when the Nifty 500 is below its 200-day "
                  "average and India VIX > 20; unknown before 200 closes exist. Every month-end; "
                  "3m/6m t is Newey-West.", "",
                  "| Factor | Horizon | State | Periods | Mean IC | % positive | t | "
                  "Top-bottom spread |", "| --- | --- | --- | --- | --- | --- | --- | --- |"]
        for factor in FACTORS:
            for h in HORIZON_ORDER:
                if h not in set(study.records["horizon"]):
                    continue
                t = by_regime(study, factor, h)
                for state in t.index:
                    r = t.loc[state]
                    lines.append(f"| {NAMES[factor]} | {h} | {state} | {int(r['periods'])} | "
                                 f"{r['mean_ic']:.3f} | {_pct(r['pct_positive'])} | "
                                 f"{r['t_stat']:.2f} | {_pct(r['mean_spread'])} |")
        lines.append("")

    variant = sorted([*summarise(study, VARIANTS), *summarise_overlapping(study, VARIANTS)],
                     key=_order)
    if variant:
        lines += [f"## Volatility-scaled momentum (report-only){tag}", "",
                  "1m/3m/6m returns divided by 126-day volatility before ranking. Report-only: "
                  "never part of the gate or the params file.", "", *_summary_table(variant), ""]

    for factor in FACTORS:
        lines += [f"## {NAMES[factor]}: results by year{tag}", "",
                  "Evaluation dates as above (3m and 6m: non-overlapping, so 4 and 2 per year).",
                  "",
                  "| Year | " + " | ".join(f"{h} mean IC (n)" for h in HORIZON_ORDER) + " |",
                  "| --- | " + " | ".join("---" for _ in HORIZON_ORDER) + " |"]
        tables = {h: by_year(study, factor, h) for h in HORIZON_ORDER}
        years = sorted({y for t in tables.values() for y in t.index})
        for y in years:
            cells = []
            for h in HORIZON_ORDER:
                t = tables[h]
                cells.append(f"{t.at[y, 'mean_ic']:.3f} ({int(t.at[y, 'periods'])})"
                             if y in t.index else "")
            lines.append(f"| {y} | " + " | ".join(cells) + " |")
        lines.append("")

    if membership is not None:
        lines += _membership_section(membership, study, tag)

    counts = study.eligible_counts
    counts = counts[counts >= MIN_STOCKS]  # the formation dates actually scored
    lines += [
        f"## Setup{tag}", "",
        f"- Gates: series {', '.join(study.gates.series)}; raw price >= "
        f"{study.gates.min_price:.0f}; {study.gates.traded_value_days}-day median traded value "
        f">= Rs {study.gates.min_median_traded_value / 1e7:.0f} Cr; >= "
        f"{study.gates.min_history_days} trading days of history. Eligible stocks on the "
        f"{len(counts)} scored formation dates ({min(counts.index)} to {max(counts.index)}): "
        f"median {counts.median():.0f} (min {counts.min():.0f}, max {counts.max():.0f}).",
        "- Formation on each month-end trading day; forward return from that close to the close "
        "1m = 21, 3m = 63, 6m = 126, 10d = 10 trading days later (a stock that stops trading "
        "keeps its last price). Split/bonus-adjusted, ISIN-stitched prices.",
        "- IC: Spearman correlation of the factor's within-sector percentile with the forward "
        "return's within-sector percentile. Deciles on the factor percentile (top >= 90, "
        "bottom <= 10).",
        "- Momentum: equal-weight mean of within-sector percentiles of 1m/3m/6m return, distance "
        "from the 52-week high, trend template (price > 50 > 150 > 200-day average, 200-day "
        "rising) and 20-day breakout on 1.5x volume; masked for 252 bars after a demerger. "
        "Volume and delivery: 5-day vs 20-day volume and 5-day vs 60-day delivery %.",
        ("- Universe: each formation date's point-in-time Nifty 500 (archived official lists "
         "on their dates, Tapetide spells between them; docs/phase1a_spec.md, \"Point-in-time "
         "membership rule\"), delisted members included. Price factors only, so the restated-"
         "fundamentals caveat does not apply. Not yet in place: the full T23 gates, golden "
         "files, costs and tax." if pit else
         "- Not yet in place: point-in-time index membership (T19), the full T23 gates, golden "
         "files, costs and tax.")
        + " The first ~12 months of the window build history, so formation starts once 200+ "
        "bars exist.",
        "",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    return summaries


def _gate_verdict(summaries: list[Summary], overlapping: list[Summary],
                  membership: MembershipNote | None, tag: str) -> list[str]:
    """Gate check 4: a factor passes if, at each gated horizon, mean IC > 0.02 and it is
    positive in >= 60% of months; 3m/6m significance on non-overlapping windows or Newey-West.
    A factor that fails is dropped from the params file."""
    gate = {(s.factor, s.horizon): s for s in summaries}
    nw = {(s.factor, s.horizon): s for s in overlapping}
    lines = [f"## Verdict against gate check 4{tag}", "",
             f"Gate check 4 (docs/phase1a_spec.md): walk-forward within-sector rank IC at each "
             f"horizon ({', '.join(GATED)}) has mean > {BAR_MEAN_IC} and is positive in at "
             f"least {BAR_POSITIVE:.0%} of months; a factor that fails is dropped. For 3m and 6m "
             "the bar is read on non-overlapping windows and significance is shown both "
             f"non-overlapping and Newey-West (|t| >= {T_SIGNIFICANT:.0f} = significant at "
             "about 5%).", ""]
    for factor in FACTORS:
        rows = [gate[(factor, h)] for h in GATED if (factor, h) in gate]
        passed = bool(rows) and len(rows) == len(GATED) and all(s.passes for s in rows)
        lines.append(f"- **{NAMES[factor]}: {'PASS' if passed else 'FAIL'}**"
                     + ("" if passed else " (dropped from the params file under the rule)"))
        for s in rows:
            t_note = f"t {s.t_stat:.2f}"
            if NON_OVERLAP_STEP[s.horizon] > 1 and (o := nw.get((factor, s.horizon))):
                t_note += (f" non-overlapping, {o.t_stat:.2f} Newey-West over {o.periods} "
                           f"month-ends (mean {o.mean_ic:.3f}, {o.pct_positive:.0%} positive)")
                sig = max(abs(s.t_stat), abs(o.t_stat)) >= T_SIGNIFICANT
            else:
                sig = abs(s.t_stat) >= T_SIGNIFICANT
            lines.append(f"  - {s.horizon}: mean IC {s.mean_ic:.3f}, {s.pct_positive:.0%} "
                         f"positive over {s.periods} periods, {t_note}: bar "
                         f"{'met' if s.passes else 'not met'}"
                         f"{'' if sig else '; not statistically significant'}")
    if membership is not None and membership.agreement:
        low = min(membership.agreement, key=lambda r: r.overlap)
        lines += ["", f"Membership agreement (archived lists vs Tapetide): overlap "
                  f"{_pct(min(r.overlap for r in membership.agreement))} to "
                  f"{_pct(max(r.overlap for r in membership.agreement))} across "
                  f"{len(membership.agreement)} list dates (lowest {low.date}); "
                  f"{membership.disagreements} list-date disagreements logged. Detail under "
                  "\"Membership coverage\"."]
    return [*lines, ""]


def _membership_section(m: MembershipNote, study: ICStudy, tag: str) -> list[str]:
    lines = [f"## Membership coverage{tag}", "",
             "Archived official Nifty 500 lists against Tapetide's spells on each list date. "
             "Overlap = listed stocks Tapetide also has as members / listed stocks. The merged "
             "universe follows the list on these dates whatever Tapetide says.", "",
             "| List date | Listed | Tapetide members | Both | Overlap | Missing from Tapetide "
             "| Tapetide only |", "| --- | --- | --- | --- | --- | --- | --- |"]
    for r in m.agreement:
        lines.append(f"| {r.date} | {r.listed} | {r.tapetide} | {r.both} | {_pct(r.overlap)} | "
                     f"{len(r.missing)} | {len(r.extra)} |")
    missing = sorted({i for r in m.agreement for i, _t in r.missing})
    if missing:
        lines += ["", f"Listed but missing from Tapetide on at least one list date "
                  f"({len(missing)}): " + ", ".join(m.names.get(i, i) for i in missing) + "."]
    excluded = sum(m.uncertain_excluded.values())
    lines += [
        "",
        f"- {m.disagreements} list-date disagreements written to data_audit "
        "(job membership_disagreement).",
        f"- Uncertain membership (left out of that date's universe, not counted as member or "
        f"non-member): {excluded} stock-dates over {len(m.uncertain_excluded)} formation dates.",
        f"- Unknown to Tapetide ({len(m.not_found)}): "
        + (", ".join(m.names.get(i, i) for i in m.not_found) or "none")
        + "; where an archived list has them, the list rule keeps them in.",
        f"- Sector: {m.sector_unknown} of {m.members_total} past and present members have no "
        "sector; they are ranked against the whole eligible universe (sector_source = "
        "fallback), not dropped.",
        "",
    ]
    if len(study.member_counts):
        mc = study.member_counts
        lines.insert(-1, f"- Point-in-time members per formation date: median {mc.median():.0f} "
                     f"(min {mc.min():.0f}, max {mc.max():.0f}).")
    return lines


def _verdict(summaries: list[Summary], tag: str) -> str:
    mom = {s.horizon: s for s in summaries if s.factor == "pct_momentum"}
    gated = [mom[h] for h in ("3m", "6m") if h in mom]
    if gated and all(s.passes for s in gated):
        head = "**Verdict: PASS (encouraging only)**: momentum clears the bar at 3m and 6m"
    elif gated and any(s.passes for s in gated):
        passed = [s.horizon for s in gated if s.passes]
        head = f"**Verdict: MIXED**: momentum clears the bar only at {', '.join(passed)}"
    else:
        head = "**Verdict: FAIL (stop signal)**: momentum does not clear the bar at 3m or 6m"
    detail = "; ".join(
        f"{h}: mean IC {s.mean_ic:.3f}, {s.pct_positive:.0%} positive, t {s.t_stat:.2f} "
        f"over {s.periods} periods" for h, s in mom.items()
    )
    weak = [s.horizon for s in gated if s.passes and abs(s.t_stat) < 2]
    caution = (
        f" The bar is met, but at {', '.join(weak)} the t-statistic is below 2 on few "
        "independent periods: not statistically significant at the 5% level."
        if weak else ""
    )
    return f"{head}{tag}. {detail}.{caution}"
