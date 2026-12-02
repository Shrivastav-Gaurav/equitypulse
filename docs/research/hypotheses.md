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
