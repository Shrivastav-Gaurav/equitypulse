# Point-in-time IC: fundamentals factors and the recorded composites

Generated 2026-12-11. Universe: NIFTY500 point-in-time (archived lists + Tapetide), outside Financial Services. Formation dates 2019-01-01 to 2025-11-30 (month-ends); locked holdout from 2025-12-01. Horizons 6m (126 trading days) and 12m (252). Definitions and the bar were recorded in `docs/research/hypotheses.md` on 2026-12-09, before this was run, with the audit corrections recorded there on 2026-12-11 before the re-run.

Forward returns: total return, cash dividends (NSE corporate actions) reinvested on the ex-date.

> Restatement look-ahead: Tapetide gives each period's original available_from, but a figure may already include a later restatement. Every output using fundamentals states it.

> **Robustness variant, not the recorded definition:** EV = market cap + borrowings, cash not netted, for every stock. Tapetide's balance sheets carry cash almost only for today's members, so the recorded rule (no cash, no EV input) gives EV/EBITDA to survivors only.

## Verdict against the stop rule

Bar: mean IC > 0.02 and ≥ 60% of periods positive, on both the non-overlapping and the overlapping monthly view, at 6m and at 12m.

| Factor | Horizon | Non-overlapping: periods, mean IC, % positive, t | Overlapping monthly: periods, mean IC, % positive, Newey-West t | Top-bottom decile spread (monthly) | Bar |
| --- | --- | --- | --- | --- | --- |
| Valuation | 6m | 12, +0.009, 75.0%, +0.34 | 72, +0.004, 59.7%, +0.14 | -1.7% | fail |
| Valuation | 12m | 6, +0.038, 50.0%, +0.60 | 66, +0.030, 57.6%, +0.85 | -1.6% | fail |
| Value with growth (primary) | 6m | 12, -0.014, 33.3%, -0.46 | 72, -0.014, 41.7%, -0.67 | -1.4% | fail |
| Value with growth (primary) | 12m | 6, -0.014, 33.3%, -0.37 | 66, -0.026, 45.5%, -1.05 | -3.1% | fail |
| 6m momentum-led composite (secondary) | 6m | 12, +0.020, 50.0%, +0.57 | 72, +0.011, 52.8%, +0.48 | 2.3% | fail |

**The primary fails and the 6m momentum-led composite fails the bar too: by the recorded stop rule, Phase 1a stops.**

No thin years: former members' usable coverage is at least 80% of current members' in every year.

## Every factor

| Factor | Horizon | Non-overlapping: periods, mean IC, % positive, t | Overlapping monthly: periods, mean IC, % positive, Newey-West t | Top-bottom decile spread (monthly) | Bar |
| --- | --- | --- | --- | --- | --- |
| Valuation | 6m | 12, +0.009, 75.0%, +0.34 | 72, +0.004, 59.7%, +0.14 | -1.7% | fail |
| Valuation | 12m | 6, +0.038, 50.0%, +0.60 | 66, +0.030, 57.6%, +0.85 | -1.6% | fail |
| Reported growth | 6m | 12, +0.032, 58.3%, +1.49 | 72, +0.018, 54.2%, +1.37 | 1.9% | fail |
| Reported growth | 12m | 6, -0.001, 33.3%, -0.09 | 66, -0.005, 50.0%, -0.48 | 3.0% | fail |
| Quality | 6m | 12, -0.008, 41.7%, -0.20 | 72, -0.022, 43.1%, -0.93 | -1.3% | fail |
| Quality | 12m | 6, -0.012, 50.0%, -0.19 | 66, -0.042, 36.4%, -1.44 | -7.7% | fail |
| Mohanram G | 6m | 11, -0.032, 27.3%, -0.76 | 66, -0.015, 40.9%, -0.55 | -2.0% | fail |
| Mohanram G | 12m | 5, -0.040, 20.0%, -0.61 | 60, -0.039, 33.3%, -1.22 | -9.4% | fail |
| Value with growth (primary) | 6m | 12, -0.014, 33.3%, -0.46 | 72, -0.014, 41.7%, -0.67 | -1.4% | fail |
| Value with growth (primary) | 12m | 6, -0.014, 33.3%, -0.37 | 66, -0.026, 45.5%, -1.05 | -3.1% | fail |
| Value with growth, equal weights | 6m | 12, -0.006, 41.7%, -0.26 | 72, -0.003, 45.8%, -0.17 | -0.5% | fail |
| Value with growth, equal weights | 12m | 6, -0.021, 50.0%, -0.55 | 66, -0.013, 43.9%, -0.55 | -1.2% | fail |
| 6m momentum-led composite (secondary) | 6m | 12, +0.020, 50.0%, +0.57 | 72, +0.011, 52.8%, +0.48 | 2.3% | fail |
| 6m momentum-led composite (secondary) | 12m | 6, -0.005, 50.0%, -0.12 | 66, +0.002, 54.5%, +0.05 | 1.3% | fail |
| Momentum | 6m | 12, +0.041, 66.7%, +1.12 | 72, +0.040, 66.7%, +1.63 | 4.6% | **pass** (not significant) |
| Momentum | 12m | 6, -0.008, 50.0%, -0.13 | 66, +0.036, 62.1%, +1.25 | 8.5% | fail |

Mohanram G, the equal-weight composite and momentum are reported, not judged.

## Each input on its own

Each input's within-sector percentile (direction as used in its factor), scored like a factor. Reported, not judged.

| Factor | Horizon | Non-overlapping: periods, mean IC, % positive, t | Overlapping monthly: periods, mean IC, % positive, Newey-West t | Top-bottom decile spread (monthly) | Bar |
| --- | --- | --- | --- | --- | --- |
| Reported growth: sales_yoy | 6m | 12, +0.044, 75.0%, +2.15 | 72, +0.018, 62.5%, +1.41 | 1.7% | fail |
| Reported growth: sales_yoy | 12m | 6, -0.038, 0.0%, -3.14 | 66, -0.025, 34.8%, -1.90 | -1.9% | fail |
| Reported growth: sales_qoq | 6m | 12, +0.008, 50.0%, +0.48 | 72, +0.008, 52.8%, +0.74 | 1.1% | fail |
| Reported growth: sales_qoq | 12m | 6, +0.032, 83.3%, +1.25 | 66, +0.005, 56.1%, +0.40 | -0.0% | fail |
| Reported growth: eps_yoy | 6m | 12, +0.055, 83.3%, +2.51 | 72, +0.023, 65.3%, +1.65 | 1.9% | **pass** (not significant) |
| Reported growth: eps_yoy | 12m | 6, -0.015, 33.3%, -0.72 | 66, +0.003, 50.0%, +0.17 | 0.5% | fail |
| Reported growth: eps_qoq | 6m | 12, +0.012, 66.7%, +0.90 | 72, +0.013, 61.1%, +1.67 | 0.1% | fail |
| Reported growth: eps_qoq | 12m | 6, +0.031, 66.7%, +1.26 | 66, +0.027, 65.2%, +2.39 | 1.4% | **pass** |
| Reported growth: sales_cagr_3y | 6m | 12, -0.009, 41.7%, -0.26 | 72, -0.010, 38.9%, -0.41 | 0.4% | fail |
| Reported growth: sales_cagr_3y | 12m | 6, +0.009, 50.0%, +0.14 | 66, -0.018, 40.9%, -0.39 | 1.9% | fail |
| Quality: roce | 6m | 12, -0.044, 41.7%, -0.87 | 72, -0.052, 33.3%, -1.44 | -4.0% | fail |
| Quality: roce | 12m | 6, -0.061, 33.3%, -0.69 | 66, -0.085, 31.8%, -1.76 | -12.2% | fail |
| Quality: neg_de | 6m | 12, +0.008, 50.0%, +0.18 | 70, -0.018, 38.6%, -0.78 | -0.9% | fail |
| Quality: neg_de | 12m | 6, -0.033, 33.3%, -0.42 | 64, -0.039, 32.8%, -1.45 | -4.4% | fail |
| Quality: piotroski | 6m | 12, +0.013, 50.0%, +0.57 | 70, -0.006, 40.0%, -0.37 | 0.3% | fail |
| Quality: piotroski | 12m | 6, +0.016, 66.7%, +0.50 | 64, -0.008, 46.9%, -0.42 | -0.8% | fail |
| Quality: cash_conversion | 6m | 12, +0.063, 75.0%, +2.69 | 72, +0.055, 76.4%, +2.91 | 7.3% | **pass** |
| Quality: cash_conversion | 12m | 6, +0.043, 83.3%, +1.01 | 66, +0.066, 84.8%, +2.55 | 14.7% | **pass** |
| Valuation: earnings_yield | 6m | 12, +0.028, 58.3%, +0.86 | 72, +0.028, 59.7%, +0.93 | 1.1% | fail |
| Valuation: earnings_yield | 12m | 6, +0.061, 66.7%, +1.03 | 66, +0.065, 68.2%, +1.47 | 2.7% | **pass** (not significant) |
| Valuation: ebitda_ev | 6m | 12, +0.054, 58.3%, +1.54 | 72, +0.046, 66.7%, +1.68 | 2.2% | fail |
| Valuation: ebitda_ev | 12m | 6, +0.087, 66.7%, +1.53 | 66, +0.079, 74.2%, +2.50 | 6.4% | **pass** |
| Valuation: earnings_yield_vs_own | 6m | 10, -0.022, 50.0%, -0.61 | 58, -0.042, 34.5%, -2.20 | -3.9% | fail |
| Valuation: earnings_yield_vs_own | 12m | 5, -0.022, 40.0%, -0.75 | 52, -0.046, 26.9%, -1.28 | -5.6% | fail |
| Valuation: ebitda_ev_vs_own | 6m | 10, -0.028, 40.0%, -0.77 | 58, -0.040, 34.5%, -1.76 | -4.5% | fail |
| Valuation: ebitda_ev_vs_own | 12m | 5, -0.037, 20.0%, -1.06 | 52, -0.050, 25.0%, -1.30 | -5.4% | fail |

## 12m sensitivities (not used for the verdict)

The verdict needs the bar on both views. Shown for the record: the overlapping monthly view on its own, and the non-overlapping view from each of the 12 start months (every 12th month-end from a different first month).

| Factor | Overlapping monthly alone: months, mean IC, % positive, NW t | Bar on that view alone (not used for the verdict) |
| --- | --- | --- |
| Valuation, 12m | 66, +0.030, 57.6%, +0.85 | fail |
| Value with growth (primary), 12m | 66, -0.026, 45.5%, -1.05 | fail |

**Valuation, 12m**

| First formation date | Periods | Mean IC | % positive | Bar |
| --- | --- | --- | --- | --- |
| 2019-05-31 | 6 | +0.038 | 50.0% | fail |
| 2019-06-28 | 6 | +0.023 | 66.7% | pass |
| 2019-07-31 | 6 | -0.001 | 50.0% | fail |
| 2019-08-30 | 6 | +0.033 | 33.3% | fail |
| 2019-09-30 | 6 | +0.057 | 66.7% | pass |
| 2019-10-31 | 6 | +0.001 | 50.0% | fail |
| 2019-11-29 | 5 | +0.005 | 40.0% | fail |
| 2019-12-31 | 5 | -0.025 | 40.0% | fail |
| 2020-01-31 | 5 | +0.025 | 80.0% | pass |
| 2020-02-28 | 5 | +0.077 | 60.0% | pass |
| 2020-03-31 | 5 | +0.060 | 80.0% | pass |
| 2020-04-30 | 5 | +0.067 | 80.0% | pass |

Passes from 6 of 12 start months (not used for the verdict).

**Value with growth (primary), 12m**

| First formation date | Periods | Mean IC | % positive | Bar |
| --- | --- | --- | --- | --- |
| 2019-05-31 | 6 | -0.014 | 33.3% | fail |
| 2019-06-28 | 6 | +0.016 | 66.7% | fail |
| 2019-07-31 | 6 | -0.005 | 66.7% | fail |
| 2019-08-30 | 6 | -0.035 | 50.0% | fail |
| 2019-09-30 | 6 | -0.018 | 50.0% | fail |
| 2019-10-31 | 6 | -0.036 | 50.0% | fail |
| 2019-11-29 | 5 | -0.055 | 40.0% | fail |
| 2019-12-31 | 5 | -0.038 | 40.0% | fail |
| 2020-01-31 | 5 | -0.036 | 40.0% | fail |
| 2020-02-28 | 5 | -0.027 | 40.0% | fail |
| 2020-03-31 | 5 | -0.047 | 40.0% | fail |
| 2020-04-30 | 5 | -0.036 | 20.0% | fail |

Passes from 0 of 12 start months (not used for the verdict).

## By year (overlapping monthly view)

**Valuation, 6m**

| Year | Months | Mean IC | % positive | Decile spread |
| --- | --- | --- | --- | --- |
| 2019 | 8 | -0.187 | 0.0% | -15.9% |
| 2020 | 12 | +0.073 | 75.0% | -2.1% |
| 2021 | 12 | -0.075 | 16.7% | -6.3% |
| 2022 | 12 | +0.082 | 83.3% | 9.1% |
| 2023 | 12 | +0.062 | 91.7% | 3.5% |
| 2024 | 12 | +0.026 | 91.7% | -1.6% |
| 2025 | 4 | -0.068 | 0.0% | -6.8% |

**Valuation, 12m**

| Year | Months | Mean IC | % positive | Decile spread |
| --- | --- | --- | --- | --- |
| 2019 | 8 | -0.125 | 0.0% | -30.5% |
| 2020 | 12 | +0.095 | 66.7% | -8.7% |
| 2021 | 12 | -0.081 | 16.7% | -11.1% |
| 2022 | 12 | +0.169 | 100.0% | 27.5% |
| 2023 | 12 | +0.064 | 83.3% | 8.1% |
| 2024 | 10 | -0.002 | 60.0% | -4.9% |

**Value with growth (primary), 6m**

| Year | Months | Mean IC | % positive | Decile spread |
| --- | --- | --- | --- | --- |
| 2019 | 8 | +0.088 | 75.0% | 1.0% |
| 2020 | 12 | -0.091 | 25.0% | -5.9% |
| 2021 | 12 | -0.106 | 8.3% | -5.5% |
| 2022 | 12 | +0.046 | 75.0% | 4.8% |
| 2023 | 12 | +0.043 | 75.0% | 0.1% |
| 2024 | 12 | -0.020 | 16.7% | -2.8% |
| 2025 | 4 | -0.049 | 0.0% | 0.9% |

**Value with growth (primary), 12m**

| Year | Months | Mean IC | % positive | Decile spread |
| --- | --- | --- | --- | --- |
| 2019 | 8 | +0.045 | 87.5% | -7.1% |
| 2020 | 12 | -0.122 | 16.7% | -8.4% |
| 2021 | 12 | -0.102 | 8.3% | -6.4% |
| 2022 | 12 | +0.058 | 83.3% | 8.0% |
| 2023 | 12 | +0.041 | 75.0% | 0.3% |
| 2024 | 10 | -0.059 | 10.0% | -6.7% |

**6m momentum-led composite (secondary), 6m**

| Year | Months | Mean IC | % positive | Decile spread |
| --- | --- | --- | --- | --- |
| 2019 | 8 | +0.113 | 62.5% | 7.4% |
| 2020 | 12 | -0.114 | 16.7% | -1.6% |
| 2021 | 12 | -0.045 | 25.0% | 3.4% |
| 2022 | 12 | +0.064 | 75.0% | 4.4% |
| 2023 | 12 | +0.100 | 100.0% | 5.0% |
| 2024 | 12 | +0.006 | 58.3% | -0.1% |
| 2025 | 4 | -0.058 | 0.0% | -7.3% |

## By regime (6m, overlapping monthly, Newey-West 5 lags)

The regime gate halves 6m risk; it does not change rankings, so the IC is the same with or without it. Shown for the record.

| Composite | Regime | Months | Mean IC | % positive | NW t |
| --- | --- | --- | --- | --- | --- |
| Value with growth (primary) | normal | 64 | -0.010 | 42.2% | -0.41 |
| Value with growth (primary) | risk_off | 8 | -0.052 | 37.5% | -1.33 |
| 6m momentum-led composite (secondary) | normal | 64 | +0.026 | 56.2% | +1.19 |
| 6m momentum-led composite (secondary) | risk_off | 8 | -0.106 | 25.0% | -2.07 |

## Fundamentals coverage

Eligible point-in-time members outside Financial Services on each month-end. Current = in the Nifty 500 now; former = not. A field counts when its latest period was public and recent on the date (a quarter within 200 days, a fiscal year within 550, a cash flow year within 730).

**Usable fundamentals and factors** (share of eligible members, mean over month-ends; current / former)

| Field | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| usable | 100.0% / 87.9% | 99.8% / 96.2% | 100.0% / 98.1% | 100.0% / 97.7% | 100.0% / 97.9% | 99.8% / 99.8% | 100.0% / 100.0% |
| Reported growth | 100.0% / 87.9% | 99.8% / 96.2% | 100.0% / 98.1% | 100.0% / 97.7% | 100.0% / 97.9% | 100.0% / 99.8% | 100.0% / 100.0% |
| Quality | 100.0% / 94.0% | 99.3% / 97.6% | 100.0% / 98.3% | 99.8% / 97.7% | 100.0% / 97.9% | 99.7% / 99.8% | 99.9% / 100.0% |
| Valuation | 100.0% / 81.9% | 99.8% / 93.6% | 100.0% / 97.4% | 100.0% / 97.7% | 99.8% / 97.9% | 99.5% / 99.8% | 99.6% / 100.0% |
| members per month-end | 131 / 18 | 159 / 35 | 203 / 70 | 216 / 54 | 246 / 52 | 296 / 64 | 316 / 36 |

**Factor inputs** (share of eligible members, mean over month-ends; current / former)

| Field | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| input sales_yoy | 100.0% / 83.8% | 99.6% / 95.3% | 100.0% / 96.5% | 99.8% / 97.7% | 100.0% / 97.9% | 99.7% / 99.8% | 100.0% / 100.0% |
| input sales_qoq | 99.4% / 85.6% | 99.8% / 96.2% | 99.8% / 97.9% | 100.0% / 97.7% | 100.0% / 97.9% | 100.0% / 99.8% | 100.0% / 100.0% |
| input eps_yoy | 93.6% / 78.1% | 94.8% / 90.2% | 95.1% / 90.2% | 95.1% / 94.0% | 94.9% / 94.7% | 95.2% / 93.8% | 95.4% / 95.0% |
| input eps_qoq | 94.1% / 84.0% | 94.3% / 87.8% | 96.2% / 93.0% | 95.4% / 94.5% | 95.3% / 93.9% | 96.5% / 95.4% | 94.4% / 93.4% |
| input sales_cagr_3y | 100.0% / 94.0% | 99.7% / 97.4% | 99.2% / 97.4% | 99.0% / 97.5% | 98.2% / 97.3% | 97.8% / 98.2% | 98.4% / 99.4% |
| input roce | 100.0% / 94.0% | 99.6% / 98.4% | 99.6% / 98.3% | 99.4% / 97.5% | 99.8% / 97.9% | 99.7% / 99.8% | 100.0% / 100.0% |
| input neg_de | 99.9% / 94.0% | 80.1% / 79.4% | 99.5% / 97.2% | 99.8% / 97.3% | 99.7% / 97.9% | 99.8% / 99.7% | 98.9% / 98.8% |
| input piotroski | 96.1% / 83.0% | 80.1% / 79.1% | 99.5% / 97.2% | 99.6% / 97.3% | 99.0% / 97.9% | 99.1% / 99.7% | 98.6% / 98.4% |
| input cash_conversion | 96.8% / 88.0% | 97.0% / 94.7% | 95.0% / 92.1% | 93.9% / 84.9% | 93.6% / 89.2% | 94.5% / 90.9% | 95.9% / 93.4% |
| input earnings_yield | 100.0% / 81.9% | 99.8% / 93.6% | 100.0% / 97.4% | 100.0% / 97.7% | 99.8% / 97.9% | 99.5% / 99.8% | 99.6% / 100.0% |
| input ebitda_ev | 99.7% / 81.9% | 99.7% / 93.4% | 100.0% / 97.4% | 100.0% / 97.7% | 99.8% / 97.5% | 99.5% / 97.0% | 99.3% / 99.4% |
| input earnings_yield_vs_own | 0.0% / 0.0% | 48.2% / 41.5% | 97.0% / 87.1% | 96.0% / 84.7% | 96.1% / 88.1% | 96.3% / 95.7% | 94.7% / 94.9% |
| input ebitda_ev_vs_own | 0.0% / 0.0% | 38.1% / 37.8% | 95.3% / 85.1% | 96.0% / 84.7% | 96.1% / 87.9% | 96.3% / 93.4% | 94.4% / 93.9% |
| input roa | 99.9% / 94.0% | 80.1% / 79.4% | 99.5% / 97.2% | 99.8% / 97.3% | 99.7% / 97.9% | 99.8% / 99.7% | 98.9% / 98.8% |
| input cfroa | 51.1% / 50.5% | 80.1% / 79.3% | 99.5% / 97.2% | 99.8% / 97.3% | 99.7% / 97.9% | 99.8% / 99.7% | 98.9% / 98.8% |
| input cfo_minus_ni | 51.1% / 50.5% | 80.1% / 79.3% | 99.5% / 97.2% | 99.9% / 97.3% | 99.7% / 97.9% | 99.8% / 99.7% | 98.9% / 98.8% |
| input earnings_var | 99.8% / 78.2% | 79.9% / 75.3% | 99.4% / 95.8% | 99.3% / 96.1% | 99.6% / 97.9% | 99.6% / 99.5% | 98.7% / 98.6% |
| input sales_growth_var | 99.1% / 76.0% | 78.1% / 67.8% | 96.9% / 88.7% | 96.8% / 87.2% | 96.7% / 90.7% | 97.7% / 98.0% | 95.7% / 95.6% |
| input capex_intensity | 50.6% / 39.2% | 79.4% / 58.1% | 98.6% / 79.1% | 98.9% / 85.3% | 98.3% / 92.3% | 98.7% / 93.8% | 98.0% / 88.2% |
| members per month-end | 131 / 18 | 159 / 35 | 203 / 70 | 216 / 54 | 246 / 52 | 296 / 64 | 316 / 36 |

**Stored fields** (share of eligible members, mean over month-ends; current / former)

| Field | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| quarterly revenue | 100.0% / 87.9% | 99.8% / 96.9% | 100.0% / 98.1% | 100.0% / 97.7% | 100.0% / 97.9% | 100.0% / 99.8% | 100.0% / 100.0% |
| quarterly EPS | 100.0% / 87.9% | 99.8% / 97.2% | 100.0% / 98.5% | 100.0% / 98.1% | 100.0% / 97.9% | 100.0% / 99.8% | 100.0% / 100.0% |
| quarterly profit | 100.0% / 87.9% | 99.8% / 97.2% | 100.0% / 98.5% | 100.0% / 98.1% | 100.0% / 97.9% | 100.0% / 99.8% | 100.0% / 100.0% |
| quarterly EBITDA | 100.0% / 87.9% | 99.8% / 97.2% | 100.0% / 98.5% | 100.0% / 98.1% | 100.0% / 97.9% | 100.0% / 99.3% | 100.0% / 100.0% |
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
- Cash King picks' mean primary percentile: 17.6.

## Definitions and departures

- EPS is profit attributable to owners over a share count on one basis: Tapetide's EPS mixes pre- and post-split bases, so each quarter's count (profit / EPS) is re-based with the stored split and bonus factors (2018 on). Market cap = raw close x that count on the date's basis.
- EV = market cap + borrowings - cash from the latest annual balance sheet. About 300 stocks have no cash line in Tapetide's balance sheet; they get no EV/EBITDA input rather than a zero-cash guess, and Valuation rests on their earnings yield.
- Piotroski's margin signal uses operating margin (Tapetide reports material cost as 0 for service companies); its share signal compares counts on one basis. Mohanram G uses 6 of its 8 signals (no R&D or advertising data).
- Own-history valuation inputs need 24 earlier month-ends of prices (stored from 2018-07), so they start around mid-2020.
- Beneish M, pledge and shareholding are not scored yet (deferred until Quality and Valuation pass).

Audit corrections applied in this run (recorded in `docs/research/hypotheses.md` on 2026-12-11, before it):

- Forward returns are total returns: NSE cash dividends reinvested on the ex-date. A dozen NSE dividend records name no amount (e.g. VEDL's March 2022 interim) and are left out, never guessed.
- A filing is usable from the trading day after its filing date (filing_date < D).
- The share count on D is built only from quarters filed before D and splits and bonuses with ex-date on or before D; nothing later is read.
- Corporate actions re-read from the stored NSE records: JBCHEPHARM's 2:1 split of 2023-09-18 was missing and showed as a -50% day; it is now stored. The other named ISIN changes were already linked with their splits and bonuses.
- Today's members' older ISINs count as current in the coverage split.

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
