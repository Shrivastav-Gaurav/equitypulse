# Phase 1a hypotheses and stop rule

Recorded 2026-12-02, before any bulk fundamentals load (T22). Only the 5 live verification
calls had been made, and no fundamentals IC had been computed. Everything below is fixed in
advance; a result can't change it after the fact.

Context: the point-in-time price-factor IC (`pit_ic_price_factors.md`, same date) failed
gate check 4. Momentum fails at 1m and 3m. At 6m it meets the bar but isn't significant
(t 0.78 non-overlapping, 1.64 Newey-West). It is strong in the normal regime (6m NW t 2.90)
and negative in risk-off.

## Primary: value with growth

**Hypothesis.** Undervalued companies with growth and quality outperform over 6 to 12+ months.

- **Horizons:** 6m and 12m. 24m is research-only, and so are 1m and 3m.
- **Composite:** Valuation + Reported growth + Quality. Quality is Piotroski F, cash
  conversion, ROCE and D/E.
- **Momentum is a filter only.** It excludes the bottom 20% by 6m momentum and is not a
  scored factor.
- **Benchmarks:** Nifty500 Value 50 TRI and Nifty 500 TRI, after tax: 12.5% LTCG for holds over
  12 months, 20% STCG below that.
- **Validation reference:** the Intrinsic Value Cash King smallcase. Report how many of the
  system's top picks it held at the time, and how its own picks score.

## Secondary: 6m momentum-led composite

The 6m momentum-led composite uses the spec weights, drops volume/delivery, and applies the
regime gate exactly as specified. **It continues only if the primary fails.**

## Stop rule

> If neither Valuation nor the value-growth composite passes the bar (mean IC > 0.02, >= 60%
> positive) at 6m or 12m on the point-in-time universe, the primary fails. If the primary
> fails and the 6m momentum-led composite also fails the bar, stop Phase 1a. Whichever passes
> must still beat its benchmark after tax in the backtest.

## How it is reported

- 12m uses overlapping monthly windows with Newey-West t (11 lags), alongside the
  non-overlapping view.
- Every result is also shown by year.
- **Fundamentals coverage:** for each year, the share of point-in-time members with usable
  fundamentals, split into current and former members. Former members can have thin early
  history: MINDTREE, delisted in 2022, starts at Sep 2018 and is missing Jun 2019. If former
  members are much thinner, the IC is reported both with and without the thin years.
- Every output that uses fundamentals states the restatement look-ahead caveat.
- **Benchmarks** (`benchmarks.benchmark_tri`, added 2026-12-02):
  - Nifty 500 TRI is always shown alongside any other benchmark.
  - Nifty500 Value 50 launched on 2018-10-24 (NSE factsheet; base date 2005-04-01). Any span
    before the launch is marked back-calculated (`back_calculated_note`). The 2019+ window is
    entirely after the launch.
- Trade-plan changes for 12-month holds are deferred until after the IC verdict.

## Scope of the first fundamentals pull

The pull covers non-financial companies in the point-in-time universe, with `get_financials`
sections quarterly, profit_loss, balance_sheet and cash_flow (`ep fundamentals --scope core`,
707 stocks, about 2,824 calls, about 8 days on Starter). Shareholding, pledge and lender
metrics wait until Quality and Valuation pass.

## Operational definitions (recorded 2026-12-09, before any fundamentals IC)

Written after the T22 core pull and before any fundamentals factor, composite or IC was
computed. Where the sections above leave a choice open, this fixes it; nothing here changes
them.

**Universe and window.** The universe is the point-in-time Nifty 500 member on each month-end
outside Financial Services, which is the scope of the pull. It uses the price IC's eligibility
gates: EQ series, price ≥ ₹50, 20-day median traded value ≥ ₹10 Cr and 200 days of history.
Formation dates run from 2019-01 to the locked holdout start. A horizon is scored only where
its forward window ends inside the window. Horizons are 6m (126 trading days) and 12m (252).

**Factors.** Each factor is the within-sector percentile of the mean of its inputs' within-sector
percentiles. This is the price factors' construction. Only rows with `filing_date <= D` are read.

| Factor | Inputs (direction: higher is better unless noted) | Needs |
|---|---|---|
| Reported growth | Latest quarter sales YoY and QoQ; EPS YoY and QoQ; 3-year sales CAGR from annual statements | 2 of 5 |
| Quality | ROCE: EBIT ÷ (equity + borrowings), mean of the latest 3 to 5 years; D/E (lower is better); Piotroski F; cash conversion: 3-year operating cash flow ÷ 3-year net profit, only when that profit is positive | 2 of 4 |
| Valuation | Trailing-12-month earnings yield; trailing-12-month EBITDA ÷ EV; each yield minus its own median over the previous 60 month-ends (at least 24) | 1 of 4 |
| Mohanram G | 6 of the 8 signals. R&D and advertising are not in the data. Reported only, not in a composite | 4 of 6 |

- EPS is net profit attributable to owners divided by a share count on one basis. Tapetide's EPS
  mixes bases around splits and bonuses, so its share counts are re-based with the stored split
  and bonus factors. Market cap is the adjusted close times that count. EV is market cap plus
  borrowings minus cash. A stock with no cash figure gets no EV ÷ EBITDA input. It is not
  treated as having no cash.
- Valuation ranks cheapness, as the primary hypothesis ("undervalued") requires. The spec's
  shape, which penalises only extreme expensiveness, is a scan-time choice and is not tested
  here.

**Composites** (weighted means of factor percentiles). A missing factor's weight is spread over
the stock's remaining factors, and a composite needs at least 2 factors.

- **Primary, value with growth:** Valuation 20.7, Reported growth 17.2 and Quality 34.5. These
  are the spec's 6m weights renormalised; the same composite is used at 12m. The momentum
  filter drops stocks below the 20th within-sector percentile of 6m return. An equal-weight
  version is reported but not judged.
- **Secondary, 6m momentum-led:** the spec's 6m weights, Momentum 27.6, Reported growth 17.2,
  Quality 34.5 and Valuation 20.7. Volume/delivery is already 0 at 6m. The regime gate halves
  risk at 6m and doesn't change rankings, so the IC is the same with or without it. It is
  reported by regime.

**The bar.** Mean IC > 0.02 and ≥ 60% of periods positive must hold on both views: the
overlapping monthly series and the non-overlapping one (every 6th or 12th month-end). Newey-
West t uses 5 lags at 6m and 11 at 12m. A pass with |t| < 2 is labelled not significant.

**Thin years.** A year is thin when former members' coverage of usable fundamentals is below
80% of current members' coverage. Usable means at least two of Reported growth, Quality and
Valuation present. The verdict uses every year; the IC without thin years is shown beside it.

**Cash King.** Its constituents apply from 2022-11-11. On each formation date from then on, the
report gives:
- how many of the top 20 non-financial stocks by the primary composite Cash King held;
- the mean composite percentile of the Cash King constituents that are in the universe.

## Audit corrections (recorded before re-run)

Recorded on 2026-12-11, after the pre-audit baseline (`pit_ic_fundamentals_pre-audit.md`,
price-only returns: both hypotheses failed) and before any code change for the re-run. The
stop rule is unchanged:

> If neither Valuation nor the value-growth composite passes the bar (mean IC > 0.02, >= 60%
> positive) at 6m or 12m on the point-in-time universe, the primary fails. If the primary
> fails and the 6m momentum-led composite also fails the bar, stop Phase 1a. Whichever passes
> must still beat its benchmark after tax in the backtest.

**Corrections applied in the re-run**

- **Total-return forward returns.** Cash dividends from NSE's corporate-actions data, point in
  time by ex-date, are reinvested on the ex-date. The baseline used price only.
- **Strict filing lag.** A filing is usable only from the trading day after its filing date
  (on a formation date D: `filing_date < D`). The baseline used `filing_date <= D`.
- **No reads of the whole history.** The share-count basis choice and the outlier removal use
  only quarters filed, and splits and bonuses with ex-date, on or before D. The baseline built
  the counts once from every stored quarter and action (`as_of(FOREVER)`).
- **ISIN links** for stocks whose ISIN changed without a stored link (ALKYLAMINE, JBCHEPHARM,
  EASEMYTRIP, SAPPHIRE, NAZARA, IOLCP, PCJEWELLER and any others found), via
  `config/manual_data.yaml` with the usual checks.

**How 12m is judged.** The verdict uses the original 2026-12-09 definition: at 12m, as at 6m,
the bar must pass on both the overlapping monthly view (Newey-West t, 11 lags) and the
non-overlapping view (every 12th month-end). Two sensitivities are reported, labelled "not used
for the verdict": the overlapping view on its own, and the non-overlapping view from each of the
12 possible start months. This paragraph was written after the baseline was seen; an earlier
draft of it (commit f04d2b9) proposed judging 12m on the overlapping view alone and was
withdrawn before any re-run.

**Known limitations, not changed:**
- own-history valuation inputs (need 24 earlier month-ends; start around mid-2020);
- lending arms consolidated into non-financial parents;
- Tapetide's mixed consolidated/standalone basis;
- one-off items in profit (not removed);
- today's sector labels used for every date;
- the EBITDA/EV coverage gap for former members (no cash line).

This re-run is final whatever it shows.

## Verdict

Run 2026-12-11, after the audit corrections above: total returns (cash dividends reinvested on
the ex-date), strict filing lag, no whole-history reads, the JBCHEPHARM split added. Reports:
`docs/research/pit_ic_fundamentals.md` (net EV, as recorded) and
`docs/research/pit_ic_fundamentals_ev_gross.md` (gross EV, a sensitivity). Pre-audit baseline
kept in the `_pre-audit` files.

**Recorded rule** (unchanged, quoted from "Stop rule"):

> If neither Valuation nor the value-growth composite passes the bar (mean IC > 0.02, >= 60%
> positive) at 6m or 12m on the point-in-time universe, the primary fails. If the primary
> fails and the 6m momentum-led composite also fails the bar, stop Phase 1a.

The bar must hold on both the non-overlapping and the overlapping monthly view, at 6m and 12m.

| Judged line | Non-overlapping: periods, mean IC, % positive | Overlapping monthly: months, mean IC, % positive, NW t | Bar |
| --- | --- | --- | --- |
| Valuation, 6m | 12, +0.007, 58.3% | 72, +0.005, 56.9%, +0.20 | fail |
| Valuation, 12m | 6, +0.035, 50.0% | 66, +0.035, 59.1%, +1.03 | fail |
| Value with growth (primary), 6m | 12, -0.016, 33.3% | 72, -0.015, 43.1%, -0.67 | fail |
| Value with growth (primary), 12m | 6, -0.016, 33.3% | 66, -0.027, 42.4%, -1.08 | fail |
| 6m momentum-led composite (secondary), 6m | 12, +0.017, 50.0% | 72, +0.011, 52.8%, +0.48 | fail |

The gross-EV variant gives the same result on every judged line (Valuation 12m: +0.038 / 50.0%
non-overlapping, +0.030 / 58.3% overlapping; fail).

Sensitivities, not used for the verdict: Valuation 12m on the overlapping view alone fails
(59.1% positive); from the 12 start months it meets the bar from 6, the primary from 1 (gross
EV: 6 and 0).

Phase 1a stopped on 2026-12-11 under the pre-registered stop rule.

Noted for any later phase, not acted on here: on its own, cash conversion passes at 6m and 12m
and EBITDA/EV passes at 12m (both views, NW t > 2); the own-history valuation inputs and ROCE
are negative. These are 26 unjudged lines and were not pre-registered.
