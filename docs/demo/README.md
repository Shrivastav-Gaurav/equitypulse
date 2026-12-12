# EquityPulse demo pack

These are aggregates and charts from the Phase 1a research, built on 2026-12-12 by
`scripts/build_demo_pack.py`. The pack holds no raw vendor rows. Phase 1a stopped on 2026-12-11
under its pre-registered stop rule (`docs/research/hypotheses.md`, "Verdict"). Nothing here
re-opens that verdict.

The research window is 2019 to 30 Nov 2025. Data from 1 Dec 2025 onward is a locked holdout
and was not read.

## 1. IC by factor, horizon and year, and by regime

- **[ic_by_year.png](ic_by_year.png)** and **[ic_by_year.csv](ic_by_year.csv)** cover three
  tests:
  - the smoke test, on today's Nifty 500 members, so it is survivorship-biased;
  - the point-in-time price-factor test;
  - the point-in-time fundamentals test, on total returns.

  IC is the within-sector Spearman rank IC on every month-end, so horizons longer than 1m
  overlap. The CSV also has every fundamentals input on its own, which is reported but was not
  judged.
- **[ic_by_regime.png](ic_by_regime.png)** and **[ic_by_regime.csv](ic_by_regime.csv)** split
  the IC by the regime gate's state on the formation date. Risk-off means the Nifty 500 is
  below its 200-day average and India VIX is above 20. Only 8 month-ends were risk-off, so the
  risk-off bars are noisy.

## 2. Survivorship effect

**[survivorship_momentum.png](survivorship_momentum.png)** and
**[survivorship_momentum_1m.csv](survivorship_momentum_1m.csv)** compare the momentum top
decile with the equal-weight universe. Each line compounds monthly 1m forward returns from
2019-10-31, the first date both tests share. Using today's members roughly doubles the top
decile's result (7.3x against 4.0x) and lifts the universe too (5.0x against 3.6x). That gap
is what the point-in-time universe removes.

## 3. Coverage

**[coverage.md](coverage.md)** has three tables, each also saved as a CSV:
- **Price rows missing** per year for point-in-time members: at most 0.02% of member-days.
- **Membership agreement** per archived NSE list date against the second source: overlap
  between 98.4% and 100%.
- **Filing-date rule mix**: which rule set each stored period's filing date.

## 4. Backtest: 6m momentum top 5 with the regime gate (NSE data only)

The backtest is in [backtest_equity.png](backtest_equity.png) and
[backtest_equity.csv](backtest_equity.csv), with the trades in
[backtest_picks.csv](backtest_picks.csv) and the statistics in
[backtest_summary.csv](backtest_summary.csv).

| Series | Growth of 1 | CAGR | Volatility | Max drawdown |
| --- | --- | --- | --- | --- |
| Momentum top 5, after costs and STCG | 2.69x | 16.4% | 25.9% | -43.6% |
| Momentum top 5, after costs, before tax | 3.35x | 20.5% | 25.3% | -40.6% |
| Nifty 500 TRI | 2.59x | 15.8% | 17.6% | -38.1% |
| Nifty200 Momentum 30 TRI | 2.97x | 18.3% | 20.9% | -34.0% |

The run covers 3 Jun 2019 to 28 Nov 2025.

**How it works:**
- **Signal:** on the last trading day of each May and November (13 rebalances), the backtest
  ranks the momentum factor across eligible stocks in NSE's archived Nifty 500 list. It uses
  the latest list dated on or before that day.
- **Trading:** it trades at the next day's close and holds 5 names at equal weight.
- **Regime gate:** when the gate is risk-off it invests half and holds the rest as cash. That
  happened twice.
- **Costs and tax:** costs are 0.3% per round trip (params v1). Gains are taxed at 20% STCG,
  netted by financial year, with losses carried forward. The position is liquidated at the end.

**Read these caveats before quoting the numbers:**
- **The top 5 is a liquidity pick among sector leaders.** The factor is a within-sector
  percentile, so the top stock in every sector scores 100. On every rebalance, all 5 picks were
  tied at 100 and the tie was broken by 20-day median traded value (params:
  `tie_break: liquidity`). In practice this is "the 5 most liquid sector leaders". It is not
  the 5 strongest stocks in the market.
- **The comparison is not like-for-like.** The strategy is price only, with no dividends,
  after costs and tax. The indices are total-return series before any tax.
- **Tax is overstated** for any name held longer than 12 months, because every gain is taxed
  at the STCG rate.
- **Nifty200 Momentum 30 is back-calculated before 2020-08-25.** That is NSE's back-calculation
  from before the index's launch, shaded on the chart.
- **Universe gaps:** the archived lists have gaps of up to about 22 months (2020-07 to 2022-05).
  Between lists the universe is the last published list.
- **This is not significance:** it is one path with 13 rebalances. The momentum factor did not
  pass its own gate in the point-in-time IC test (`docs/research/pit_ic_price_factors.md`).

## 5. One stock, one date: KEC on 2024-09-27

**[walkthrough_kec_2024-09-27.md](walkthrough_kec_2024-09-27.md)**, with two CSVs, shows:
- the universe and the gates KEC passed;
- its six momentum inputs and their within-sector percentiles;
- its momentum factor: 100, rank 1 of 14 in Construction;
- its forward returns and their percentiles.

Prices, volumes, the universe and sectors are from NSE. The filing-dates table shows dates
only, with no fundamental figures.

## 6. Repo stats

**[repo_stats.md](repo_stats.md)** gives commits, tests, lines of code and a task timeline
taken from commit subjects. The data is also in
[repo_commits_by_week.csv](repo_commits_by_week.csv) and
[repo_task_timeline.csv](repo_task_timeline.csv).
