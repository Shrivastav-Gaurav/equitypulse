# Point-in-time IC: fundamentals factors and the recorded composites

> **Pre-audit baseline (price-only returns).** Run 2026-12-10/11 before the independent audit's corrections (total returns, strict filing lag, no future share-count reads, extra ISIN links); kept for comparison, superseded by the audited re-run.

Generated 2026-12-11. Universe: NIFTY500 point-in-time (archived lists + Tapetide), outside Financial Services. Formation dates 2019-01-01 to 2025-11-30 (month-ends); locked holdout from 2025-12-01. Horizons 6m (126 trading days) and 12m (252). Definitions and the bar were recorded in `docs/research/hypotheses.md` on 2026-12-09, before this was run.

> Restatement look-ahead: Tapetide gives each period's original available_from, but a figure may already include a later restatement. Every output using fundamentals states it.

> **Robustness variant, not the recorded definition:** EV = market cap + borrowings, cash not netted, for every stock. Tapetide's balance sheets carry cash almost only for today's members, so the recorded rule (no cash, no EV input) gives EV/EBITDA to survivors only.

## Verdict against the stop rule

Bar: mean IC > 0.02 and ≥ 60% of periods positive, on both the non-overlapping and the overlapping monthly view.

| Factor | Horizon | Non-overlapping: periods, mean IC, % positive, t | Overlapping monthly: periods, mean IC, % positive, Newey-West t | Top-bottom decile spread (monthly) | Bar on both views |
| --- | --- | --- | --- | --- | --- |
| Valuation | 6m | 12, -0.003, 66.7%, -0.12 | 72, -0.004, 58.3%, -0.17 | -2.3% | fail |
| Valuation | 12m | 6, +0.020, 50.0%, +0.32 | 66, +0.016, 54.5%, +0.46 | -4.1% | fail |
| Value with growth (primary) | 6m | 12, -0.022, 33.3%, -0.75 | 72, -0.019, 43.1%, -0.86 | -1.8% | fail |
| Value with growth (primary) | 12m | 6, -0.028, 33.3%, -0.87 | 66, -0.038, 40.9%, -1.47 | -4.9% | fail |
| 6m momentum-led composite (secondary) | 6m | 12, +0.013, 50.0%, +0.39 | 72, +0.009, 52.8%, +0.36 | 2.1% | fail |

**The primary fails and the 6m momentum-led composite fails the bar too: by the recorded stop rule, Phase 1a stops.**

No thin years: former members' usable coverage is at least 80% of current members' in every year.

## Every factor

| Factor | Horizon | Non-overlapping: periods, mean IC, % positive, t | Overlapping monthly: periods, mean IC, % positive, Newey-West t | Top-bottom decile spread (monthly) | Bar on both views |
| --- | --- | --- | --- | --- | --- |
| Valuation | 6m | 12, -0.003, 66.7%, -0.12 | 72, -0.004, 58.3%, -0.17 | -2.3% | fail |
| Valuation | 12m | 6, +0.020, 50.0%, +0.32 | 66, +0.016, 54.5%, +0.46 | -4.1% | fail |
| Reported growth | 6m | 12, +0.040, 58.3%, +1.74 | 72, +0.026, 54.2%, +2.04 | 2.9% | fail |
| Reported growth | 12m | 6, +0.006, 50.0%, +0.47 | 66, +0.004, 50.0%, +0.38 | 4.2% | fail |
| Quality | 6m | 12, -0.016, 41.7%, -0.44 | 72, -0.027, 43.1%, -1.16 | -1.9% | fail |
| Quality | 12m | 6, -0.021, 50.0%, -0.36 | 66, -0.053, 31.8%, -1.82 | -8.7% | fail |
| Mohanram G | 6m | 12, -0.029, 33.3%, -0.74 | 67, -0.020, 38.8%, -0.75 | -2.3% | fail |
| Mohanram G | 12m | 6, -0.044, 16.7%, -0.75 | 61, -0.048, 29.5%, -1.52 | -9.9% | fail |
| Value with growth (primary) | 6m | 12, -0.022, 33.3%, -0.75 | 72, -0.019, 43.1%, -0.86 | -1.8% | fail |
| Value with growth (primary) | 12m | 6, -0.028, 33.3%, -0.87 | 66, -0.038, 40.9%, -1.47 | -4.9% | fail |
| Value with growth, equal weights | 6m | 12, -0.012, 41.7%, -0.58 | 72, -0.006, 48.6%, -0.29 | -0.8% | fail |
| Value with growth, equal weights | 12m | 6, -0.028, 50.0%, -0.88 | 66, -0.022, 40.9%, -0.94 | -2.2% | fail |
| 6m momentum-led composite (secondary) | 6m | 12, +0.013, 50.0%, +0.39 | 72, +0.009, 52.8%, +0.36 | 2.1% | fail |
| 6m momentum-led composite (secondary) | 12m | 6, -0.013, 50.0%, -0.31 | 66, -0.006, 50.0%, -0.17 | 1.2% | fail |
| Momentum | 6m | 12, +0.039, 66.7%, +1.04 | 72, +0.040, 66.7%, +1.64 | 4.9% | **pass** (not significant) |
| Momentum | 12m | 6, -0.013, 50.0%, -0.21 | 66, +0.037, 62.1%, +1.32 | 9.1% | fail |

Mohanram G, the equal-weight composite and momentum are reported, not judged.

## By year (overlapping monthly view)

**Valuation, 6m**

| Year | Months | Mean IC | % positive | Decile spread |
| --- | --- | --- | --- | --- |
| 2019 | 8 | -0.191 | 0.0% | -17.4% |
| 2020 | 12 | +0.049 | 58.3% | -2.7% |
| 2021 | 12 | -0.084 | 16.7% | -6.8% |
| 2022 | 12 | +0.077 | 83.3% | 8.1% |
| 2023 | 12 | +0.058 | 100.0% | 3.9% |
| 2024 | 12 | +0.026 | 91.7% | -2.4% |
| 2025 | 4 | -0.075 | 0.0% | -5.9% |

**Valuation, 12m**

| Year | Months | Mean IC | % positive | Decile spread |
| --- | --- | --- | --- | --- |
| 2019 | 8 | -0.146 | 0.0% | -33.8% |
| 2020 | 12 | +0.065 | 58.3% | -15.4% |
| 2021 | 12 | -0.090 | 16.7% | -12.8% |
| 2022 | 12 | +0.162 | 100.0% | 25.7% |
| 2023 | 12 | +0.054 | 83.3% | 7.4% |
| 2024 | 10 | -0.007 | 50.0% | -5.9% |

**Value with growth (primary), 6m**

| Year | Months | Mean IC | % positive | Decile spread |
| --- | --- | --- | --- | --- |
| 2019 | 8 | +0.082 | 75.0% | 1.2% |
| 2020 | 12 | -0.109 | 16.7% | -6.2% |
| 2021 | 12 | -0.116 | 8.3% | -7.0% |
| 2022 | 12 | +0.043 | 75.0% | 4.9% |
| 2023 | 12 | +0.047 | 83.3% | -0.1% |
| 2024 | 12 | -0.020 | 25.0% | -3.5% |
| 2025 | 4 | -0.050 | 0.0% | 0.6% |

**Value with growth (primary), 12m**

| Year | Months | Mean IC | % positive | Decile spread |
| --- | --- | --- | --- | --- |
| 2019 | 8 | +0.026 | 87.5% | -6.7% |
| 2020 | 12 | -0.140 | 8.3% | -10.6% |
| 2021 | 12 | -0.117 | 0.0% | -9.3% |
| 2022 | 12 | +0.044 | 83.3% | 7.6% |
| 2023 | 12 | +0.038 | 66.7% | -3.0% |
| 2024 | 10 | -0.062 | 10.0% | -8.6% |

**6m momentum-led composite (secondary), 6m**

| Year | Months | Mean IC | % positive | Decile spread |
| --- | --- | --- | --- | --- |
| 2019 | 8 | +0.112 | 62.5% | 7.4% |
| 2020 | 12 | -0.126 | 8.3% | -1.6% |
| 2021 | 12 | -0.043 | 25.0% | 3.4% |
| 2022 | 12 | +0.059 | 75.0% | 4.2% |
| 2023 | 12 | +0.100 | 100.0% | 4.7% |
| 2024 | 12 | +0.005 | 58.3% | -0.7% |
| 2025 | 4 | -0.055 | 25.0% | -6.5% |

## By regime (6m, overlapping monthly, Newey-West 5 lags)

The regime gate halves 6m risk; it does not change rankings, so the IC is the same with or without it. Shown for the record.

| Composite | Regime | Months | Mean IC | % positive | NW t |
| --- | --- | --- | --- | --- | --- |
| Value with growth (primary) | normal | 64 | -0.014 | 43.8% | -0.59 |
| Value with growth (primary) | risk_off | 8 | -0.060 | 37.5% | -1.46 |
| 6m momentum-led composite (secondary) | normal | 64 | +0.024 | 56.2% | +1.10 |
| 6m momentum-led composite (secondary) | risk_off | 8 | -0.113 | 25.0% | -2.19 |

## Fundamentals coverage

Eligible point-in-time members outside Financial Services on each month-end. Current = in the Nifty 500 now; former = not. A field counts when its latest period was public and recent on the date (a quarter within 200 days, a fiscal year within 550, a cash flow year within 730).

**Usable fundamentals and factors** (share of eligible members, mean over month-ends; current / former)

| Field | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| usable | 100.0% / 87.9% | 99.9% / 96.4% | 100.0% / 98.1% | 100.0% / 97.7% | 100.0% / 97.9% | 99.8% / 99.8% | 100.0% / 100.0% |
| Reported growth | 100.0% / 87.9% | 99.9% / 96.4% | 100.0% / 98.1% | 100.0% / 97.7% | 100.0% / 97.9% | 100.0% / 99.8% | 100.0% / 100.0% |
| Quality | 100.0% / 94.0% | 99.6% / 98.1% | 100.0% / 98.3% | 99.8% / 97.7% | 100.0% / 97.9% | 99.7% / 99.8% | 100.0% / 100.0% |
| Valuation | 100.0% / 81.9% | 99.9% / 93.8% | 100.0% / 97.4% | 100.0% / 97.7% | 99.8% / 97.9% | 99.5% / 99.8% | 99.6% / 100.0% |
| members per month-end | 131 / 18 | 159 / 35 | 203 / 70 | 216 / 54 | 246 / 52 | 296 / 64 | 316 / 36 |

**Factor inputs** (share of eligible members, mean over month-ends; current / former)

| Field | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| input sales_yoy | 100.0% / 83.8% | 99.7% / 95.5% | 100.0% / 96.5% | 99.8% / 97.7% | 100.0% / 97.9% | 99.7% / 99.8% | 100.0% / 100.0% |
| input sales_qoq | 99.4% / 85.6% | 99.9% / 96.4% | 99.8% / 97.9% | 100.0% / 97.7% | 100.0% / 97.9% | 100.0% / 99.8% | 100.0% / 100.0% |
| input eps_yoy | 95.0% / 78.1% | 95.7% / 90.4% | 95.5% / 91.4% | 95.8% / 94.6% | 95.2% / 94.7% | 95.9% / 94.2% | 95.8% / 95.0% |
| input eps_qoq | 95.5% / 82.6% | 95.2% / 88.1% | 96.9% / 93.8% | 96.0% / 94.8% | 95.4% / 94.1% | 97.1% / 95.7% | 95.1% / 93.4% |
| input sales_cagr_3y | 100.0% / 94.0% | 99.7% / 97.4% | 99.2% / 97.4% | 99.0% / 97.5% | 98.2% / 97.3% | 97.8% / 98.2% | 98.4% / 99.4% |
| input roce | 100.0% / 94.0% | 99.6% / 98.4% | 99.6% / 98.3% | 99.4% / 97.5% | 99.8% / 97.9% | 99.7% / 99.8% | 100.0% / 100.0% |
| input neg_de | 100.0% / 94.0% | 87.5% / 85.6% | 99.5% / 97.2% | 99.8% / 97.3% | 99.8% / 97.9% | 99.8% / 99.8% | 99.7% / 99.8% |
| input piotroski | 96.8% / 83.0% | 87.5% / 85.3% | 99.5% / 97.2% | 99.6% / 97.3% | 99.0% / 97.9% | 99.1% / 99.8% | 99.3% / 99.4% |
| input cash_conversion | 96.8% / 88.0% | 96.9% / 94.7% | 95.0% / 92.1% | 93.9% / 84.9% | 93.6% / 89.2% | 94.5% / 90.9% | 95.9% / 93.4% |
| input earnings_yield | 100.0% / 81.9% | 99.9% / 93.8% | 100.0% / 97.4% | 100.0% / 97.7% | 99.8% / 97.9% | 99.5% / 99.8% | 99.6% / 100.0% |
| input ebitda_ev | 99.7% / 81.9% | 99.9% / 93.7% | 100.0% / 97.4% | 100.0% / 97.7% | 99.8% / 97.5% | 99.5% / 97.0% | 99.3% / 99.4% |
| input earnings_yield_vs_own | 0.0% / 0.0% | 48.4% / 41.8% | 97.0% / 87.2% | 96.0% / 84.7% | 96.1% / 88.5% | 96.3% / 95.7% | 94.7% / 94.9% |
| input ebitda_ev_vs_own | 0.0% / 0.0% | 38.3% / 38.1% | 95.3% / 85.2% | 96.0% / 84.7% | 96.1% / 88.3% | 96.3% / 93.4% | 94.4% / 93.9% |
| input roa | 100.0% / 94.0% | 87.5% / 85.6% | 99.5% / 97.2% | 99.8% / 97.3% | 99.8% / 97.9% | 99.8% / 99.8% | 99.7% / 99.8% |
| input cfroa | 51.2% / 50.5% | 87.5% / 85.5% | 99.5% / 97.2% | 99.8% / 97.3% | 99.8% / 97.9% | 99.8% / 99.8% | 99.6% / 99.8% |
| input cfo_minus_ni | 51.2% / 50.5% | 87.5% / 85.5% | 99.5% / 97.2% | 99.9% / 97.3% | 99.8% / 97.9% | 99.8% / 99.8% | 99.6% / 99.8% |
| input earnings_var | 99.9% / 78.2% | 87.3% / 81.8% | 99.4% / 95.8% | 99.3% / 96.1% | 99.7% / 97.9% | 99.6% / 99.6% | 99.5% / 99.6% |
| input sales_growth_var | 99.2% / 76.0% | 85.3% / 73.9% | 96.9% / 88.7% | 96.8% / 87.2% | 96.8% / 90.9% | 97.8% / 98.1% | 96.5% / 96.6% |
| input capex_intensity | 50.7% / 39.2% | 86.8% / 63.0% | 98.6% / 79.1% | 98.8% / 85.3% | 98.4% / 92.3% | 98.7% / 93.9% | 98.8% / 89.2% |
| members per month-end | 131 / 18 | 159 / 35 | 203 / 70 | 216 / 54 | 246 / 52 | 296 / 64 | 316 / 36 |

**Stored fields** (share of eligible members, mean over month-ends; current / former)

| Field | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| quarterly revenue | 100.0% / 87.9% | 99.9% / 97.1% | 100.0% / 98.1% | 100.0% / 97.7% | 100.0% / 97.9% | 100.0% / 99.8% | 100.0% / 100.0% |
| quarterly EPS | 100.0% / 87.9% | 99.9% / 97.5% | 100.0% / 98.5% | 100.0% / 98.1% | 100.0% / 97.9% | 100.0% / 99.8% | 100.0% / 100.0% |
| quarterly profit | 100.0% / 87.9% | 99.9% / 97.5% | 100.0% / 98.5% | 100.0% / 98.1% | 100.0% / 97.9% | 100.0% / 99.8% | 100.0% / 100.0% |
| quarterly EBITDA | 100.0% / 87.9% | 99.9% / 97.5% | 100.0% / 98.5% | 100.0% / 98.1% | 100.0% / 97.9% | 100.0% / 99.3% | 100.0% / 100.0% |
| annual revenue | 100.0% / 94.0% | 100.0% / 98.4% | 100.0% / 98.3% | 100.0% / 97.7% | 100.0% / 97.9% | 99.9% / 99.8% | 100.0% / 100.0% |
| annual EBIT | 100.0% / 94.0% | 100.0% / 98.4% | 100.0% / 98.5% | 100.0% / 98.1% | 100.0% / 97.9% | 99.9% / 99.8% | 100.0% / 100.0% |
| total assets | 100.0% / 94.0% | 100.0% / 98.4% | 100.0% / 98.5% | 100.0% / 98.1% | 100.0% / 97.9% | 100.0% / 99.8% | 100.0% / 100.0% |
| borrowings | 100.0% / 94.0% | 100.0% / 98.4% | 100.0% / 98.5% | 100.0% / 98.1% | 100.0% / 97.9% | 100.0% / 99.8% | 100.0% / 100.0% |
| equity | 100.0% / 94.0% | 100.0% / 98.4% | 100.0% / 98.5% | 100.0% / 98.1% | 100.0% / 97.9% | 100.0% / 99.8% | 100.0% / 100.0% |
| cash | 99.0% / 6.0% | 99.1% / 2.8% | 98.6% / 0.7% | 98.7% / 0.3% | 99.0% / 0.3% | 98.8% / 1.6% | 98.6% / 2.1% |
| current assets | 100.0% / 76.0% | 100.0% / 85.8% | 100.0% / 90.1% | 100.0% / 89.5% | 100.0% / 94.5% | 100.0% / 96.4% | 100.0% / 95.1% |
| operating cash flow | 100.0% / 94.0% | 100.0% / 98.4% | 100.0% / 98.5% | 100.0% / 98.1% | 100.0% / 97.9% | 100.0% / 99.8% | 100.0% / 100.0% |
| capex | 99.0% / 71.3% | 99.1% / 72.3% | 99.0% / 79.6% | 99.1% / 85.6% | 98.8% / 93.9% | 99.0% / 94.5% | 99.3% / 91.2% |
| members per month-end | 131 / 18 | 159 / 35 | 203 / 70 | 216 / 54 | 246 / 52 | 296 / 64 | 316 / 36 |

## Filing dates by rule

Periods stored (stock x period), by statement and the rule that set their filing date.

| Statement | Rule | Current members | Former members |
| --- | --- | --- | --- |
| balance_sheet | covid_deadline | 375 | 288 |
| balance_sheet | deadline | 2054 | 1575 |
| balance_sheet | reported | 2071 | 1537 |
| cash_flow | annual_report_deadline | 1681 | 1393 |
| cash_flow | covid_deadline | 369 | 288 |
| cash_flow | deadline | 339 | 180 |
| cash_flow | reported | 2065 | 1529 |
| profit_loss | covid_deadline | 88 | 53 |
| profit_loss | deadline | 623 | 380 |
| profit_loss | reported | 3792 | 2964 |
| quarterly | covid_deadline | 47 | 57 |
| quarterly | deadline | 831 | 678 |
| quarterly | reported | 14935 | 11473 |

## Intrinsic Value Cash King

Most Cash King holdings are financials or outside the Nifty 500, so few of its names are in this universe at all.

From 2022-11-30: on each formation date, how many of the top 20 by the primary composite Cash King held, and the mean primary percentile of its own picks that were scored that day (50 = average).

- Formation dates: 37; Cash King names held: median 8, of which scored here (non-financial, eligible, momentum filter passed): median 0.
- Top 20 held by Cash King: mean 0.00 (max 0).
- Cash King picks' mean primary percentile: 16.8.

## Definitions and departures

- EPS is profit attributable to owners over a share count on one basis: Tapetide's EPS mixes pre- and post-split bases, so each quarter's count (profit / EPS) is re-based with the stored split and bonus factors (2018 on). Market cap = raw close x that count on the date's basis.
- EV = market cap + borrowings - cash from the latest annual balance sheet. About 300 stocks have no cash line in Tapetide's balance sheet; they get no EV/EBITDA input rather than a zero-cash guess, and Valuation rests on their earnings yield.
- Piotroski's margin signal uses operating margin (Tapetide reports material cost as 0 for service companies); its share signal compares counts on one basis. Mohanram G uses 6 of its 8 signals (no R&D or advertising data).
- Own-history valuation inputs need 24 earlier month-ends of prices (stored from 2018-07), so they start around mid-2020.
- Beneish M, pledge and shareholding are not scored yet (deferred until Quality and Valuation pass).

## Membership coverage

Archived official Nifty 500 lists against Tapetide's spells on each list date. Overlap = listed stocks Tapetide also has as members / listed stocks. The merged universe follows the list on these dates whatever Tapetide says.

| List date | Listed | Tapetide members | Both | Overlap | Missing from Tapetide | Tapetide only |
| --- | --- | --- | --- | --- | --- | --- |
| 2018-10-04 | 501 | 503 | 493 | 98.4% | 8 | 10 |
| 2019-02-01 | 501 | 504 | 494 | 98.6% | 7 | 10 |
| 2020-07-25 | 501 | 510 | 496 | 99.0% | 5 | 14 |
| 2022-05-04 | 501 | 514 | 497 | 99.2% | 4 | 17 |
| 2022-10-09 | 501 | 516 | 499 | 99.6% | 2 | 17 |
| 2023-04-04 | 501 | 513 | 499 | 99.6% | 2 | 14 |
| 2024-02-08 | 501 | 514 | 499 | 99.6% | 2 | 15 |
| 2024-02-27 | 501 | 514 | 499 | 99.6% | 2 | 15 |
| 2025-06-16 | 500 | 507 | 500 | 100.0% | 0 | 7 |
| 2025-08-16 | 500 | 507 | 500 | 100.0% | 0 | 7 |
| 2026-01-07 | 500 | 508 | 499 | 99.8% | 1 | 9 |
| 2026-05-02 | 500 | 507 | 499 | 99.8% | 1 | 8 |
| 2026-08-27 | 500 | 506 | 499 | 99.8% | 1 | 7 |
| 2026-10-09 | 500 | 502 | 500 | 100.0% | 0 | 2 |

Listed but missing from Tapetide on at least one list date (9): TATAMTRDVR, RELCAPITAL, JSWDULUX, UJJIVAN, INFIBEAM, RNAVAL, CAPF, AARTIIND, EQUITAS.

- 163 list-date disagreements written to data_audit (job membership_disagreement).
- Uncertain membership (left out of that date's universe, not counted as member or non-member): 0 stock-dates over 0 formation dates.
- Unknown to Tapetide (37): RELCAPITAL, INE059C01022, INE0LGX01016, INE0Q8P01011, INE111F01016, INE162D01014, INE204I01013, INE232N01022, INE239C01012, INE286N01010, INE299N01013, INE302M01033, INE308E01011, INE313M01014, INE314S01019, INE325D01017, UJJIVAN, INE341O01029, INE345H01016, INE373T01039, INE411U01019, INE525F01017, RNAVAL, INE599F01012, INE613C01018, INE615R01011, INE641D01017, INE679V01019, INE765D01014, INE858B01011, INE888C01016, INE907N01029, INE919P01029, INE939Q01017, INE945P01016, INE951E01018, EQUITAS; where an archived list has them, the list rule keeps them in.
- Sector: 190 of 970 past and present members have no sector; they are ranked against the whole eligible universe (sector_source = fallback), not dropped.
- Point-in-time members per formation date: median 411 (min 403, max 415).
