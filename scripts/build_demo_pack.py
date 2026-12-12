"""Build the demo pack in docs/demo: aggregates and charts only, no raw vendor rows.

    uv run python scripts/build_demo_pack.py

Reads the stored database and the IC record tables in docs/research. No Tapetide calls. The
backtest and the walkthrough use NSE-derived data only: NSE bhavcopy prices, NSE's archived
Nifty 500 lists (the latest list on or before each date), NSE sector labels, NSE index levels.
"""

import datetime as dt
import re
import subprocess
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402
from sqlalchemy import select  # noqa: E402

from equitypulse.adjust import adjusted_prices  # noqa: E402
from equitypulse.benchmarks import benchmark_tri  # noqa: E402
from equitypulse.db.models import Fundamental, PriceDaily, Security, TradingCalendar  # noqa: E402
from equitypulse.db.session import session_factory  # noqa: E402
from equitypulse.factors.cross_section import cross_section  # noqa: E402
from equitypulse.factors.momentum import SCORE_INPUTS  # noqa: E402
from equitypulse.factors.ranking import UNKNOWN_SECTOR, sector_percentiles  # noqa: E402
from equitypulse.index_history import members_on  # noqa: E402
from equitypulse.isin_links import chain_of  # noqa: E402
from equitypulse.manual_data import load_manual_data  # noqa: E402
from equitypulse.membership_merge import MERGED, TapetideStatus, agreement, latest_lists  # noqa: E402
from equitypulse.params import load_params  # noqa: E402
from equitypulse.regime import REGIME_RISK_OFF, stored_regime_states  # noqa: E402
from equitypulse.research.backtest import CostTax, Rebalance, run_backtest  # noqa: E402
from equitypulse.research.demo import compounded, curve_stats, ic_by  # noqa: E402
from equitypulse.research.ic import Gates, _load_panel  # noqa: E402
from equitypulse.sources.indices import load_archived_lists  # noqa: E402

OUT = Path("docs/demo")
RES = Path("docs/research")
WINDOW_START, WINDOW_END = dt.date(2019, 1, 1), dt.date(2025, 11, 30)  # holdout from 2025-12-01
WALK_DAY, WALK_SYMBOL = dt.date(2024, 9, 27), "KEC"

# Validated categorical slots 1-3 (dataviz palette; all-pairs safe), text inks, diverging ramp.
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
DIVERGING = LinearSegmentedColormap.from_list("ic", ["#c43435", "#ec4647", "#efefef",
                                                    "#338ced", "#1757ac"])

TESTS = {
    "Smoke test (today's members, SURVIVORSHIP-BIASED)":
        RES / "smoke_ic_price_factors_SURVIVORSHIP-BIASED.csv",
    "Point-in-time price factors": RES / "pit_ic_price_factors_point-in-time.csv",
    "Point-in-time fundamentals (total return)": RES / "pit_ic_fundamentals_point-in-time.csv",
}
LABELS = {
    "pct_momentum": "Momentum", "pct_volume_delivery": "Volume and delivery",
    "pct_momentum_volscaled": "Vol-scaled momentum", "pct_valuation": "Valuation",
    "pct_reported_growth": "Reported growth", "pct_quality": "Quality",
    "pct_mohanram": "Mohanram G", "composite_value_growth": "Value with growth (primary)",
    "composite_value_growth_equal": "Value with growth, equal wt",
    "composite_momentum_6m": "6m momentum-led (secondary)",
}
HORIZON_ORDER = {"10d": 0, "1m": 1, "3m": 2, "6m": 3, "12m": 4}


def style(ax: plt.Axes) -> None:
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(INK2)
    ax.tick_params(colors=INK2, labelsize=9)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def save(fig: plt.Figure, name: str) -> None:
    fig.savefig(OUT / name, dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def end_labels(ax: plt.Axes, x, values: dict[str, float], fmt) -> None:
    """Direct labels at the right end of each line, nudged apart so none overlap."""
    lo, hi = ax.get_ylim()
    gap = (hi - lo) * 0.045
    placed: list[float] = []
    for name, v in sorted(values.items(), key=lambda kv: kv[1]):
        y = max(v, placed[-1] + gap) if placed else v
        placed.append(y)
        ax.annotate(fmt(name, v), (x, v), xytext=(x, y), textcoords="data", va="center",
                    fontsize=8, color=INK, annotation_clip=False,
                    xycoords="data", ha="left")


def trading_days(session) -> list[dt.date]:
    return sorted(session.scalars(select(TradingCalendar.date).where(
        TradingCalendar.is_trading_day.is_(True))))


def month_ends(days: list[dt.date]) -> list[dt.date]:
    return [d for d, n in zip(days, [*days[1:], None], strict=True)
            if n is None or n.month != d.month]


# ── 1. IC by factor x horizon x year, and by regime ───────────────────────────

def load_records(session) -> dict[str, pd.DataFrame]:
    regimes = stored_regime_states(session, WINDOW_END)
    out = {}
    for test, path in TESTS.items():
        rec = pd.read_csv(path)
        if "regime" not in rec:  # the smoke run predates the regime column
            rec["regime"] = [regimes.get(dt.date.fromisoformat(d), "unknown") for d in rec["date"]]
        out[test] = rec
    return out


def ic_tables(records: dict[str, pd.DataFrame]) -> None:
    by_year = pd.concat([ic_by(r, "year").assign(test=t) for t, r in records.items()])
    by_regime = pd.concat([ic_by(r, "regime").assign(test=t) for t, r in records.items()])
    cols = ["test", "factor", "horizon"]
    by_year[[*cols, "year", "months", "mean_ic", "pct_positive", "top_minus_ew"]].to_csv(
        OUT / "ic_by_year.csv", index=False, float_format="%.4f")
    by_regime[[*cols, "regime", "months", "mean_ic", "pct_positive", "top_minus_ew"]].to_csv(
        OUT / "ic_by_regime.csv", index=False, float_format="%.4f")

    # Heatmap: one panel per test, rows factor x horizon, columns year.
    panels = []
    for test, _ in records.items():
        t = by_year[(by_year["test"] == test) & by_year["factor"].isin(LABELS)
                    & (by_year["horizon"] != "10d")]
        t = t.assign(row=t["factor"].map(LABELS) + ", " + t["horizon"])
        grid = t.pivot(index="row", columns="year", values="mean_ic")
        order = sorted(grid.index, key=lambda r: (list(LABELS.values()).index(r.rsplit(", ", 1)[0]),
                                                  HORIZON_ORDER[r.rsplit(", ", 1)[1]]))
        panels.append((test, grid.loc[order]))
    heights = [len(g) + 1.5 for _, g in panels]
    fig, axes = plt.subplots(len(panels), 1, figsize=(9, sum(heights) * 0.3),
                             gridspec_kw={"height_ratios": heights}, layout="constrained")
    years = sorted(by_year["year"].unique())
    for ax, (test, grid) in zip(axes, panels, strict=True):
        grid = grid.reindex(columns=years)
        im = ax.imshow(grid.to_numpy(dtype=float), cmap=DIVERGING, vmin=-0.2, vmax=0.2,
                       aspect="auto")
        ax.set_xticks(range(len(years)), [str(y) for y in years])
        ax.set_yticks(range(len(grid)), grid.index)
        ax.tick_params(length=0, labelsize=8, colors=INK)
        for i, row in enumerate(grid.to_numpy(dtype=float)):
            for j, v in enumerate(row):
                if v == v:
                    ax.text(j, i, f"{v:+.2f}", ha="center", va="center", fontsize=7,
                            color="white" if abs(v) > 0.13 else INK)
        ax.set_title(test, loc="left", fontsize=10, color=INK)
        for s in ax.spines.values():
            s.set_visible(False)
    cbar = fig.colorbar(im, ax=axes, shrink=0.4, pad=0.02)
    cbar.set_label("Mean within-sector rank IC (blue = factor ranked winners)", fontsize=8,
                   color=INK2)
    cbar.ax.tick_params(labelsize=7, colors=INK2)
    fig.suptitle("IC by factor, horizon and year (every month-end; 2019 starts May-Oct)",
                 fontsize=11, color=INK)
    save(fig, "ic_by_year.png")

    # Regime: normal vs risk-off for the judged and headline lines.
    lines = [
        ("Point-in-time price factors", "pct_momentum", "1m"),
        ("Point-in-time price factors", "pct_momentum", "3m"),
        ("Point-in-time price factors", "pct_momentum", "6m"),
        ("Point-in-time price factors", "pct_volume_delivery", "6m"),
        ("Point-in-time fundamentals (total return)", "pct_valuation", "6m"),
        ("Point-in-time fundamentals (total return)", "pct_valuation", "12m"),
        ("Point-in-time fundamentals (total return)", "composite_value_growth", "6m"),
        ("Point-in-time fundamentals (total return)", "composite_value_growth", "12m"),
        ("Point-in-time fundamentals (total return)", "composite_momentum_6m", "6m"),
    ]
    fig, ax = plt.subplots(figsize=(9, 5))
    labels = []
    for k, (test, factor, horizon) in enumerate(lines):
        sub = by_regime[(by_regime["test"] == test) & (by_regime["factor"] == factor)
                        & (by_regime["horizon"] == horizon)].set_index("regime")
        tag = "price" if "price" in test else "fundamentals"
        labels.append(f"{LABELS[factor]}, {horizon} ({tag})")
        for off, state, color in ((-0.2, "normal", BLUE), (0.2, REGIME_RISK_OFF, ORANGE)):
            if state in sub.index:
                v, n = sub.at[state, "mean_ic"], int(sub.at[state, "months"])
                ax.barh(k + off, v, height=0.36, color=color, edgecolor="white", linewidth=1)
                ax.text(v + (0.004 if v >= 0 else -0.004), k + off, f"{v:+.3f} ({n} mo)",
                        va="center", ha="left" if v >= 0 else "right", fontsize=7, color=INK)
    ax.set_yticks(range(len(lines)), labels, fontsize=8)
    ax.invert_yaxis()
    ax.axvline(0, color=INK2, linewidth=0.8)
    style(ax)
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_xlabel("Mean within-sector rank IC", fontsize=9, color=INK2)
    ax.bar(0, 0, color=BLUE, label="Normal")
    ax.bar(0, 0, color=ORANGE, label="Risk-off (Nifty 500 < 200-day avg and VIX > 20)")
    ax.legend(loc="upper right", fontsize=8, frameon=False)
    ax.set_xlim(-0.2, 0.3)
    ax.set_title("IC by regime-gate state on the formation date (every month-end)",
                 loc="left", fontsize=11, color=INK)
    save(fig, "ic_by_regime.png")


# ── 2. Survivorship effect ────────────────────────────────────────────────────

def survivorship(records: dict[str, pd.DataFrame]) -> None:
    smoke = compounded(records[next(iter(TESTS))], "pct_momentum", "1m")
    pit = compounded(records["Point-in-time price factors"], "pct_momentum", "1m")
    common = smoke.index.intersection(pit.index)
    # Rebase to the first common formation date: growth of 1 from that close onward.
    def rebase(frame: pd.DataFrame) -> pd.DataFrame:
        f = frame.loc[common]
        first = frame.index.get_loc(common[0])
        before = frame.iloc[first - 1] if first > 0 else pd.Series({"top": 1.0, "universe": 1.0})
        return f / before
    s, p = rebase(smoke), rebase(pit)
    table = pd.DataFrame({"formation_date": common,
                          "smoke_top_decile": s["top"].to_numpy(),
                          "smoke_universe": s["universe"].to_numpy(),
                          "pit_top_decile": p["top"].to_numpy(),
                          "pit_universe": p["universe"].to_numpy()})
    table.to_csv(OUT / "survivorship_momentum_1m.csv", index=False, float_format="%.4f")

    fig, ax = plt.subplots(figsize=(9, 5))
    # 1.0 at the first formation date; each month's value at the next formation date (the
    # last one a month after the last formation date).
    dates = pd.to_datetime(pd.Series(common))
    x = pd.concat([dates, pd.Series([dates.iloc[-1] + pd.DateOffset(months=1)])],
                  ignore_index=True)
    series = [("smoke_top_decile", ORANGE, "-", "Smoke: top decile"),
              ("smoke_universe", ORANGE, "--", "Smoke: universe (EW)"),
              ("pit_top_decile", BLUE, "-", "Point-in-time: top decile"),
              ("pit_universe", BLUE, "--", "Point-in-time: universe (EW)")]
    for col, color, ls, label in series:
        ax.plot(x, [1.0, *table[col]], color=color, linestyle=ls, linewidth=2, label=label)
    style(ax)
    ax.margins(x=0.01)
    names = {c: lbl for c, _c, _l, lbl in series}
    end_labels(ax, x.iloc[-1] + pd.Timedelta(days=25), {c: table[c].iloc[-1] for c in names},
               lambda n, v: f"{names[n]}  {v:.2f}x")
    ax.set_ylabel("Growth of 1 (monthly 1m forward returns compounded)", fontsize=9, color=INK2)
    ax.legend(loc="upper left", fontsize=8, frameon=False)
    ax.set_title("Momentum top decile vs universe: today's members (survivorship-biased) vs "
                 "point-in-time members", loc="left", fontsize=10, color=INK)
    save(fig, "survivorship_momentum.png")


# ── 3. Coverage tables ────────────────────────────────────────────────────────

def coverage(session, days: list[dt.date]) -> list[str]:
    md = ["# Coverage", ""]
    window = [d for d in days if WINDOW_START <= d <= WINDOW_END]
    ends = month_ends(window)
    members = {e: members_on(session, "NIFTY500", e, source=MERGED).members for e in ends}
    chains = {i: chain_of(session, i) for i in set().union(*members.values())}
    wanted = {j for c in chains.values() for j in c}
    have: dict[str, set[dt.date]] = {}
    for isin, day in session.execute(select(PriceDaily.isin, PriceDaily.date).where(
            PriceDaily.date.between(WINDOW_START, WINDOW_END))):
        if isin in wanted:
            have.setdefault(isin, set()).add(day)
    gaps = load_manual_data().gaps
    month_of = {d: next(e for e in ends if e >= d) for d in window}
    rows: dict[int, Counter] = {}
    stocks: dict[int, set[str]] = {}
    for d in window:
        c = rows.setdefault(d.year, Counter())
        for isin in members[month_of[d]]:
            c["expected"] += 1
            if not any(d in have.get(j, ()) for j in chains[isin]):
                c["missing"] += 1
                stocks.setdefault(d.year, set()).add(isin)
                if any(g.covers(j, d) for g in gaps for j in chains[isin]):
                    c["explained"] += 1
    price = pd.DataFrame([{"year": y, "member_days": c["expected"], "missing_rows": c["missing"],
                           "missing_pct": c["missing"] / c["expected"],
                           "explained_by_gap_notes": c["explained"],
                           "stocks_with_a_missing_day": len(stocks.get(y, ()))}
                          for y, c in sorted(rows.items())])
    price.to_csv(OUT / "coverage_price_missing_rows.csv", index=False, float_format="%.6f")
    md += ["## Price rows missing (point-in-time Nifty 500 members, NSE bhavcopy)", "",
           "A member-day is a trading day on which the stock was a member (the month-end's "
           "point-in-time list). Missing = no NSE row for any ISIN of the stock that day "
           "(suspensions, delistings mid-month, gaps). Explained = covered by a gap note in "
           "config/manual_data.yaml.", "",
           "| Year | Member-days | Missing | Missing % | Explained | Stocks affected |",
           "| --- | --- | --- | --- | --- | --- |"]
    md += [f"| {r.year} | {r.member_days:,} | {r.missing_rows:,} | {r.missing_pct:.3%} | "
           f"{r.explained_by_gap_notes:,} | {r.stocks_with_a_missing_day} |"
           for r in price.itertuples()]

    symbols = load_archived_lists(session)
    lists, _ = latest_lists(session, symbols)
    agree = agreement(lists, TapetideStatus.from_session(session))
    mem = pd.DataFrame([{"list_date": a.date, "listed": a.listed, "tapetide_members": a.tapetide,
                         "both": a.both, "overlap": a.overlap, "missing_from_tapetide":
                         len(a.missing), "tapetide_only": len(a.extra), "uncertain": a.uncertain}
                        for a in agree])
    mem.to_csv(OUT / "coverage_membership_agreement.csv", index=False, float_format="%.4f")
    md += ["", "## Membership agreement per archived list date", "",
           "NSE's archived official Nifty 500 lists against the second source's membership "
           "spells on the same date (counts only).", "",
           "| List date | Listed | Second source | Both | Overlap | Missing there | Only there |",
           "| --- | --- | --- | --- | --- | --- | --- |"]
    md += [f"| {r.list_date} | {r.listed} | {r.tapetide_members} | {r.both} | {r.overlap:.1%} | "
           f"{r.missing_from_tapetide} | {r.tapetide_only} |" for r in mem.itertuples()]

    filings = pd.DataFrame(session.execute(select(
        Fundamental.statement, Fundamental.filing_rule, Fundamental.isin,
        Fundamental.period_end).distinct()).all(),
        columns=["statement", "filing_rule", "isin", "period_end"])
    mix = (filings.groupby(["statement", "filing_rule"]).size().rename("periods").reset_index())
    mix["share_of_statement"] = mix["periods"] / mix.groupby("statement")["periods"].transform(
        "sum")
    mix.to_csv(OUT / "coverage_filing_rule_mix.csv", index=False, float_format="%.4f")
    md += ["", "## Filing-date rule mix (stock x period, all stored statements)", "",
           "reported = the filing date the source gave; deadline = SEBI results deadline "
           "(quarter end + 45 days, Q4 + 60); covid_deadline = SEBI's extended 2020 deadlines; "
           "annual_report_deadline = cash flow published with the annual report (+180). A "
           "filing is used only from the trading day after its date.", "",
           "| Statement | Rule | Periods | Share |", "| --- | --- | --- | --- |"]
    md += [f"| {r.statement} | {r.filing_rule} | {r.periods:,} | {r.share_of_statement:.1%} |"
           for r in mix.itertuples()]
    (OUT / "coverage.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return md


# ── 4. Backtest (NSE data only) ───────────────────────────────────────────────

def nse_universe(session) -> tuple[dict[dt.date, frozenset[str]], set[str]]:
    lists, _ = latest_lists(session, load_archived_lists(session))
    return lists, set().union(*lists.values())


def list_on(lists: dict[dt.date, frozenset[str]], day: dt.date) -> frozenset[str]:
    return lists[max(d for d in lists if d <= day)]


def sectors_of(session, isins) -> pd.Series:
    return pd.Series({i: (s.sector if (s := session.get(Security, i)) and s.sector
                          else UNKNOWN_SECTOR) for i in isins}, dtype=object)


def cross_section_on(panel: dict[str, pd.DataFrame], members: frozenset[str], day: dt.date,
                     sectors: pd.Series) -> tuple[pd.DataFrame, pd.DataFrame]:
    rows = {i: f.loc[day] for i, f in panel.items()
            if i in members and day in f.index and bool(f.at[day, "eligible"])}
    today = pd.DataFrame(rows).T
    flags = ["momentum_blocked", "plan_blocked", "eligible"]
    numeric = [c for c in today.columns if c not in flags]
    today[numeric] = today[numeric].astype(float)
    today[flags] = today[flags].astype(bool)
    return today, cross_section(today, sectors.reindex(today.index))


def median_traded_value(session, isin: str, day: dt.date) -> float:
    df = adjusted_prices(session, isin, day, start=day - dt.timedelta(days=60))
    return float(df.set_index("date")["traded_value"].tail(20).median()) if len(df) else 0.0


def backtest(session, days: list[dt.date], panel, lists, sectors) -> dict:
    params = load_params().params
    end = max(d for d in days if d <= WINDOW_END)
    ends = [e for e in month_ends([d for d in days if dt.date(2019, 5, 1) <= d <= end])
            if e.month in (5, 11) and e < end]
    regimes = stored_regime_states(session, end)
    nxt = {d: n for d, n in zip(days, days[1:], strict=False)}
    picks_rows, rebalances = [], []
    for d in ends:
        today, scores = cross_section_on(panel, list_on(lists, d), d, sectors)
        ranked = scores["pct_momentum"].dropna().sort_values(ascending=False)
        cut = ranked.iloc[min(4, len(ranked) - 1)]
        tied = ranked[ranked >= cut].index
        liq = {i: median_traded_value(session, i, d) for i in tied}
        order = sorted(tied, key=lambda i: (-ranked[i], -liq[i]))[: params.ranking.picks]
        state = regimes.get(d, "unknown")
        invested = 0.5 if state == REGIME_RISK_OFF else 1.0
        rebalances.append(Rebalance(day=nxt[d], picks=order, invested=invested))
        for rank, i in enumerate(order, 1):
            picks_rows.append({"formation_date": d, "trade_day": nxt[d], "regime": state,
                               "invested": invested, "rank": rank,
                               "symbol": session.get(Security, i).symbol,
                               "sector": sectors.get(i), "pct_momentum": ranked[i],
                               "ret_6m": today.at[i, "ret_6m"],
                               "eligible_stocks": len(today)})
    picked = sorted({i for r in rebalances for i in r.picks})
    closes = pd.DataFrame({i: panel[i]["close"] for i in picked}).sort_index()
    closes = closes[(closes.index >= rebalances[0].day) & (closes.index <= end)]
    ct = params.costs_tax
    after = run_backtest(closes, rebalances, end=end, cost_tax=CostTax(
        round_trip_cost=ct.round_trip_cost_liquid, stcg_rate=ct.stcg_rate))
    pre = run_backtest(closes, rebalances, end=end, cost_tax=CostTax(
        round_trip_cost=ct.round_trip_cost_liquid, stcg_rate=0.0))
    bench = benchmark_tri(session, rebalances[0].day, end, names=("NIFTY200MOMENTUM30",))
    bench = bench.reindex(after.equity.index)
    curve = pd.DataFrame({
        "strategy_after_tax": after.equity, "strategy_pre_tax": pre.equity,
        "nifty500_tri": bench["NIFTY500"] / bench["NIFTY500"].iloc[0],
        "nifty200_momentum30_tri": bench["NIFTY200MOMENTUM30"]
        / bench["NIFTY200MOMENTUM30"].iloc[0],
        "momentum30_back_calculated": bench["NIFTY200MOMENTUM30_back_calculated"],
    })
    curve.index.name = "date"
    curve.to_csv(OUT / "backtest_equity.csv", float_format="%.5f")
    pd.DataFrame(picks_rows).to_csv(OUT / "backtest_picks.csv", index=False, float_format="%.4f")
    names = {"strategy_after_tax": "Momentum top 5, after costs and STCG",
             "strategy_pre_tax": "Momentum top 5, after costs, before tax",
             "nifty500_tri": "Nifty 500 TRI", "nifty200_momentum30_tri": "Nifty200 Momentum 30 TRI"}
    stats = pd.DataFrame([{"series": names[c], **curve_stats(curve[c])} for c in names])
    stats.to_csv(OUT / "backtest_summary.csv", index=False, float_format="%.4f")

    fig, ax = plt.subplots(figsize=(9, 5))
    x = pd.to_datetime(pd.Series(curve.index))
    launch = dt.date(2020, 8, 25)
    ax.axvspan(x.iloc[0], pd.Timestamp(launch), color="#f3f3f3", zorder=0)
    for col, color, ls in (("strategy_after_tax", BLUE, "-"), ("strategy_pre_tax", BLUE, "--"),
                           ("nifty500_tri", ORANGE, "-"), ("nifty200_momentum30_tri", AQUA, "-")):
        ax.plot(x, curve[col].to_numpy(), color=color, linestyle=ls, linewidth=2,
                label=names[col])
    style(ax)
    ax.margins(x=0.01)
    end_labels(ax, x.iloc[-1] + pd.Timedelta(days=25), {c: curve[c].iloc[-1] for c in names},
               lambda _n, v: f"{v:.2f}x")
    top = ax.get_ylim()[1]
    ax.text(x.iloc[0], top * 0.97, "  Momentum 30 back-calculated by NSE\n  (launched 2020-08-25)",
            fontsize=7, color=INK2, va="top")
    ax.set_ylabel("Growth of 1", fontsize=9, color=INK2)
    ax.legend(loc="upper left", bbox_to_anchor=(0, 0.88), fontsize=8, frameon=False)
    ax.set_title(f"6m momentum top 5 with the regime gate, {rebalances[0].day} to {end} "
                 "(price only, NSE data)", loc="left", fontsize=10, color=INK)
    save(fig, "backtest_equity.png")
    return {"rebalances": len(rebalances), "start": rebalances[0].day, "end": end,
            "stats": stats, "taxes": after.taxes, "turnover": after.turnover.mean(),
            "risk_off": sum(r.invested < 1 for r in rebalances), "params": ct,
            "unknown_sector_picks": sum(r["sector"] == UNKNOWN_SECTOR for r in picks_rows)}


# ── 5. One stock, one date ────────────────────────────────────────────────────

def walkthrough(session, days: list[dt.date], panel, lists, sectors) -> None:
    isin = session.scalar(select(Security.isin).where(Security.symbol == WALK_SYMBOL))
    members = list_on(lists, WALK_DAY)
    list_date = max(d for d in lists if d <= WALK_DAY)
    today, scores = cross_section_on(panel, members, WALK_DAY, sectors)
    sector = sectors[isin]
    peers = today.index[sectors.reindex(today.index) == sector]
    raw = adjusted_prices(session, isin, WINDOW_END, start=WALK_DAY - dt.timedelta(days=60))
    raw = raw.set_index("date")
    pos = days.index(WALK_DAY)
    regime = stored_regime_states(session, WALK_DAY).get(WALK_DAY, "unknown")
    describe = {"ret_1m": "1-month return (21 trading days)",
                "ret_3m": "3-month return (63)", "ret_6m": "6-month return (126)",
                "dist_52w_high": "Distance from 52-week high",
                "trend_template": "Trend template checks met (of 4)",
                "breakout": "20-day breakout on 1.5x volume (1 = yes)"}
    inputs = pd.DataFrame([{"input": c, "meaning": describe[c], "value": today.at[isin, c],
                            "within_sector_percentile": scores.at[isin, f"pct_{c}"]}
                           for c in SCORE_INPUTS])
    fwd = []
    for h, n in (("1m", 21), ("3m", 63), ("6m", 126)):
        exit_day = days[pos + n]
        peer_ret = pd.Series({i: float(panel[i]["close"].loc[:exit_day].iloc[-1]
                                       / panel[i]["close"].loc[WALK_DAY] - 1) for i in peers})
        pct = sector_percentiles(peer_ret, pd.Series(sector, index=peer_ret.index))
        fwd.append({"horizon": h, "exit_day": exit_day, "fwd_return": peer_ret[isin],
                    "within_sector_percentile": pct[isin],
                    "sector_median": float(peer_ret.median())})
    fwd = pd.DataFrame(fwd)
    inputs.to_csv(OUT / "walkthrough_kec_2024-09-27_inputs.csv", index=False,
                  float_format="%.4f")
    fwd.to_csv(OUT / "walkthrough_kec_2024-09-27_forward.csv", index=False, float_format="%.4f")
    chain = chain_of(session, isin)
    filings = sorted(set(session.execute(select(
        Fundamental.period_end, Fundamental.filing_date, Fundamental.filing_rule).where(
        Fundamental.isin.in_(chain), Fundamental.statement == "quarterly",
        Fundamental.period_end.between(dt.date(2023, 9, 1), dt.date(2025, 3, 31)))).all()))
    after = {d: next(x for x in days if x > d) for _p, d, _r in filings}

    row = raw.loc[WALK_DAY]
    tv = raw["traded_value"].loc[:WALK_DAY].tail(20).median()
    history = sum(1 for d in panel[isin].index if d <= WALK_DAY)
    rank = int((scores.loc[peers, "pct_momentum"] > scores.at[isin, "pct_momentum"]).sum()) + 1
    md = [f"# One stock, one date: {WALK_SYMBOL} on {WALK_DAY}", "",
          "Every price, volume, factor and return below is computed from NSE data only "
          "(bhavcopy prices and volumes, NSE's archived Nifty 500 list, NSE's sector label), "
          f"using data dated on or before {WALK_DAY} for the factor and data after it only for "
          "the forward return. The filing dates in the last section are dates only, from the "
          "fundamentals source; no fundamental figure is shown.", "",
          "## Who is in the universe", "",
          f"- ISIN {isin}, sector {sector} (NSE industry label).",
          f"- Universe: NSE's archived Nifty 500 list dated {list_date}, the latest on or before "
          f"{WALK_DAY}; {len(members)} names, {len(today)} pass the gates that day; "
          f"{len(peers)} of them are in {sector}.",
          f"- Regime gate on {WALK_DAY}: {regime}.", "",
          "## Gates (all must pass)", "",
          "| Gate | Rule | KEC |", "| --- | --- | --- |",
          f"| Series | EQ | {row['series']} |",
          f"| Raw close | >= Rs 50 | Rs {row['close'] / row['factor']:,.2f} |",
          f"| 20-day median traded value | >= Rs 10 Cr | Rs {tv / 1e7:,.1f} Cr |",
          f"| History | >= 200 trading days | {history} trading days stored |", "",
          "## Inputs and the momentum factor", "",
          "Each input is ranked within the sector (0-100); the factor is the within-sector "
          "percentile of the mean of those ranks (at least 4 of 6 inputs needed).", "",
          "| Input | Meaning | Value | Within-sector percentile |", "| --- | --- | --- | --- |"]
    for r in inputs.itertuples():
        val = (f"{r.value:+.1%}" if r.input.startswith(("ret", "dist")) else f"{r.value:.0f}")
        md.append(f"| {r.input} | {r.meaning} | {val} | {r.within_sector_percentile:.1f} |")
    md += ["", f"**Momentum factor (pct_momentum): {scores.at[isin, 'pct_momentum']:.1f}**, "
           f"rank {rank} of {len(peers)} in {sector}.", "",
           "## What happened next (not visible on the date)", "",
           "Close-to-close, split-adjusted, price only; percentile against the same sector peers.",
           "", "| Horizon | Exit day | KEC return | Within-sector percentile | Sector median |",
           "| --- | --- | --- | --- | --- |"]
    md += [f"| {r.horizon} | {r.exit_day} | {r.fwd_return:+.1%} | "
           f"{r.within_sector_percentile:.1f} | "
           f"{r.sector_median:+.1%} |" for r in fwd.itertuples()]
    md += ["", "## Filing dates around the date", "",
           "When each quarter's results became usable (dates only, no figures). A filing is "
           "usable from the trading day after its filing date, so on "
           f"{WALK_DAY} only rows marked yes could be read. Rule: reported = the filing date "
           "the data source gave; deadline = SEBI's results deadline used when none was given.",
           "", "| Quarter end | Filing date | Rule | Usable from | Visible on the date |",
           "| --- | --- | --- | --- | --- |"]
    md += [f"| {p} | {d} | {r} | {after[d]} | {'yes' if d < WALK_DAY else 'no'} |"
           for p, d, r in filings]
    (OUT / "walkthrough_kec_2024-09-27.md").write_text("\n".join(md) + "\n", encoding="utf-8")


# ── 6. Repo stats ─────────────────────────────────────────────────────────────

def repo_stats() -> None:
    log = subprocess.run(["git", "log", "--format=%h|%ad|%s", "--date=short"],
                         capture_output=True, text=True, check=True).stdout.splitlines()
    commits = pd.DataFrame([line.split("|", 2) for line in log],
                           columns=["hash", "date", "subject"])
    commits["date"] = pd.to_datetime(commits["date"])
    by_week = commits.groupby(commits["date"].dt.to_period("W").dt.start_time).size()
    by_week.rename("commits").rename_axis("week_starting").to_csv(OUT / "repo_commits_by_week.csv")
    tasks: dict[int, list[pd.Timestamp]] = {}
    for r in commits.itertuples():
        for t in set(re.findall(r"\bT(\d{1,2})\b", r.subject)):
            tasks.setdefault(int(t), []).append(r.date)
    timeline = pd.DataFrame([{"task": f"T{t}", "first_commit": min(ds).date(),
                              "last_commit": max(ds).date(), "commits": len(ds)}
                             for t, ds in sorted(tasks.items())])
    timeline.to_csv(OUT / "repo_task_timeline.csv", index=False)
    collected = subprocess.run(["uv", "run", "pytest", "--collect-only", "-q"],
                               capture_output=True, text=True).stdout.strip().splitlines()[-1]

    def lines(pattern: str) -> tuple[int, int]:
        files = [p for p in Path(".").glob(pattern) if "__pycache__" not in p.parts]
        return len(files), sum(sum(1 for ln in p.read_text(encoding="utf-8").splitlines()
                                   if ln.strip()) for p in files)

    loc = {name: lines(p) for name, p in (("Package (src/equitypulse)", "src/equitypulse/**/*.py"),
                                         ("Tests", "tests/**/*.py"),
                                         ("Migrations", "migrations/**/*.py"),
                                         ("Scripts", "scripts/**/*.py"),
                                         ("Docs (markdown)", "docs/**/*.md"))}
    head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True,
                          text=True, check=True).stdout.strip()
    md = ["# Repo stats", "", f"As of commit {head} (before the demo-pack commit).", "",
          f"- Commits: {len(commits)}, from {commits['date'].min().date()} to "
          f"{commits['date'].max().date()} (weekly counts in repo_commits_by_week.csv).",
          f"- Tests: {collected}.", "", "| Part | Files | Non-blank lines |", "| --- | --- | --- |"]
    md += [f"| {k} | {f} | {n:,} |" for k, (f, n) in loc.items()]
    md += ["", "## Task timeline (task numbers named in commit subjects)", "",
           "| Task | First commit | Last commit | Commits |", "| --- | --- | --- | --- |"]
    md += [f"| {r.task} | {r.first_commit} | {r.last_commit} | {r.commits} |"
           for r in timeline.itertuples()]
    (OUT / "repo_stats.md").write_text("\n".join(md) + "\n", encoding="utf-8")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    repo_stats()
    with session_factory()() as session:
        days = trading_days(session)
        records = load_records(session)
        ic_tables(records)
        survivorship(records)
        coverage(session, days)
        lists, everyone = nse_universe(session)
        end = max(d for d in days if d <= WINDOW_END)
        panel = _load_panel(session, sorted(everyone), dt.date(2019, 5, 1), end, Gates())
        sectors = sectors_of(session, panel)
        result = backtest(session, days, panel, lists, sectors)
        walkthrough(session, days, panel, lists, sectors)
    print(result["stats"].to_string(index=False))
    print({k: v for k, v in result.items() if k != "stats"})


if __name__ == "__main__":
    main()
