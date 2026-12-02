# Point-in-time IC: do price factors predict returns? [point-in-time]

Generated 2026-12-02. Universe: **NIFTY500 point-in-time (archived lists + Tapetide)**. Window 2019-01-01 to 2025-11-01; the locked holdout starts 2025-12-01 and was not read.

Stocks ranked on the whole-universe fallback (no sector, or a sector under 8 stocks; sector_source = fallback): median 20 per formation date (max 58).

## Verdict against gate check 4 [point-in-time]

Gate check 4 (docs/phase1a_spec.md): walk-forward within-sector rank IC at each horizon (1m, 3m, 6m) has mean > 0.02 and is positive in at least 60% of months; a factor that fails is dropped. For 3m and 6m the bar is read on non-overlapping windows and significance is shown both non-overlapping and Newey-West (|t| >= 2 = significant at about 5%).

- **Momentum: FAIL** (dropped from the params file under the rule)
  - 1m: mean IC -0.014, 42% positive over 77 periods, t -0.83: bar not met; not statistically significant
  - 3m: mean IC 0.006, 56% positive over 25 periods, t 0.18 non-overlapping, 0.37 Newey-West over 74 month-ends (mean 0.008, 53% positive): bar not met; not statistically significant
  - 6m: mean IC 0.037, 67% positive over 12 periods, t 0.78 non-overlapping, 1.64 Newey-West over 72 month-ends (mean 0.049, 69% positive): bar met; not statistically significant
- **Volume and delivery: FAIL** (dropped from the params file under the rule)
  - 1m: mean IC 0.019, 66% positive over 77 periods, t 2.52: bar not met
  - 3m: mean IC -0.005, 44% positive over 25 periods, t -0.40 non-overlapping, 1.05 Newey-West over 74 month-ends (mean 0.009, 54% positive): bar not met; not statistically significant
  - 6m: mean IC 0.015, 58% positive over 12 periods, t 0.70 non-overlapping, 1.83 Newey-West over 72 month-ends (mean 0.012, 53% positive): bar not met; not statistically significant

Membership agreement (archived lists vs Tapetide): overlap 98.4% to 100.0% across 14 list dates (lowest 2018-10-04); 163 list-date disagreements logged. Detail under "Membership coverage".

## Summary by factor and horizon [point-in-time]

| Factor | Horizon | Evaluated on | Periods | Mean IC | % positive | t | Top-bottom decile spread | Top decile minus EW | Passes bar |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Momentum | 1m | monthly | 77 | -0.014 | 41.6% | -0.83 | 0.1% | 0.2% | no |
| Momentum | 3m | non-overlapping (every 3 months) | 25 | 0.006 | 56.0% | 0.18 | 0.8% | 0.9% | no |
| Momentum | 6m | non-overlapping (every 6 months) | 12 | 0.037 | 66.7% | 0.78 | 4.4% | 2.8% | yes |
| Momentum | 10d (research) | monthly | 77 | -0.022 | 46.8% | -1.34 | -0.4% | -0.0% | no |
| Volume and delivery | 1m | monthly | 77 | 0.019 | 66.2% | 2.52 | 0.3% | 0.3% | no |
| Volume and delivery | 3m | non-overlapping (every 3 months) | 25 | -0.005 | 44.0% | -0.40 | -0.4% | 0.3% | no |
| Volume and delivery | 6m | non-overlapping (every 6 months) | 12 | 0.015 | 58.3% | 0.70 | -0.4% | 1.1% | no |
| Volume and delivery | 10d (research) | monthly | 77 | 0.016 | 53.2% | 2.15 | 0.2% | 0.2% | no |

Bar: mean IC > 0.02 and positive in at least 60% of evaluated periods. Spreads and excess returns are mean forward returns per period over the horizon, before costs and tax.

## 3m and 6m on every month-end, Newey-West t [point-in-time]

Consecutive month-ends share most of a 3m or 6m forward window, so these ICs are autocorrelated; t uses Newey-West (Bartlett) errors with horizon months - 1 lags. Shown alongside the non-overlapping view above, not instead of it.

| Factor | Horizon | Evaluated on | Periods | Mean IC | % positive | t | Top-bottom decile spread | Top decile minus EW | Passes bar |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Momentum | 3m | monthly, overlapping (Newey-West, 2 lags) | 74 | 0.008 | 52.7% | 0.37 | 1.2% | 1.1% | no |
| Momentum | 6m | monthly, overlapping (Newey-West, 5 lags) | 72 | 0.049 | 69.4% | 1.64 | 5.1% | 3.8% | yes |
| Volume and delivery | 3m | monthly, overlapping (Newey-West, 2 lags) | 74 | 0.009 | 54.1% | 1.05 | 0.4% | 0.9% | no |
| Volume and delivery | 6m | monthly, overlapping (Newey-West, 5 lags) | 72 | 0.012 | 52.8% | 1.83 | 0.4% | 1.4% | no |

## Top-decile momentum vs the equal-weight universe [point-in-time]

| Horizon | Periods | Top decile, compounded | Equal weight, compounded | Mean excess per period |
| --- | --- | --- | --- | --- |
| 1m | 77 | 289.0% | 234.6% | 0.2% |
| 3m | 25 | 279.4% | 217.8% | 0.9% |
| 6m | 12 | 289.7% | 200.1% | 2.8% |
| 10d | 77 | 116.7% | 124.3% | -0.0% |

Compounded over the evaluated (non-overlapping for 3m/6m) periods; 1m and 10d compound monthly, so 10d leaves cash idle between formation dates.

## IC by regime-gate state [point-in-time]

State on the formation date: risk_off when the Nifty 500 is below its 200-day average and India VIX > 20; unknown before 200 closes exist. Every month-end; 3m/6m t is Newey-West.

| Factor | Horizon | State | Periods | Mean IC | % positive | t | Top-bottom spread |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Momentum | 1m | normal | 69 | -0.009 | 42.0% | -0.54 | 0.4% |
| Momentum | 1m | risk_off | 8 | -0.053 | 37.5% | -0.88 | -1.9% |
| Momentum | 3m | normal | 66 | 0.024 | 57.6% | 1.15 | 2.0% |
| Momentum | 3m | risk_off | 8 | -0.123 | 12.5% | -2.20 | -5.2% |
| Momentum | 6m | normal | 64 | 0.072 | 75.0% | 2.90 | 6.5% |
| Momentum | 6m | risk_off | 8 | -0.135 | 25.0% | -2.84 | -5.8% |
| Momentum | 10d | normal | 69 | -0.020 | 46.4% | -1.28 | -0.2% |
| Momentum | 10d | risk_off | 8 | -0.039 | 50.0% | -0.49 | -2.0% |
| Volume and delivery | 1m | normal | 69 | 0.020 | 65.2% | 2.52 | 0.3% |
| Volume and delivery | 1m | risk_off | 8 | 0.008 | 75.0% | 0.41 | 0.1% |
| Volume and delivery | 3m | normal | 66 | 0.008 | 54.5% | 0.86 | 0.1% |
| Volume and delivery | 3m | risk_off | 8 | 0.017 | 50.0% | 0.51 | 2.6% |
| Volume and delivery | 6m | normal | 64 | 0.011 | 51.6% | 1.54 | 0.2% |
| Volume and delivery | 6m | risk_off | 8 | 0.016 | 62.5% | 0.62 | 2.7% |
| Volume and delivery | 10d | normal | 69 | 0.014 | 50.7% | 1.91 | 0.1% |
| Volume and delivery | 10d | risk_off | 8 | 0.031 | 75.0% | 1.03 | 0.8% |

## Volatility-scaled momentum (report-only) [point-in-time]

1m/3m/6m returns divided by 126-day volatility before ranking. Report-only: never part of the gate or the params file.

| Factor | Horizon | Evaluated on | Periods | Mean IC | % positive | t | Top-bottom decile spread | Top decile minus EW | Passes bar |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Volatility-scaled momentum | 1m (research) | monthly | 77 | -0.015 | 45.5% | -0.96 | -0.1% | 0.1% | no |
| Volatility-scaled momentum | 3m (research) | non-overlapping (every 3 months) | 25 | 0.007 | 56.0% | 0.22 | 0.7% | 1.0% | no |
| Volatility-scaled momentum | 3m (research) | monthly, overlapping (Newey-West, 2 lags) | 74 | 0.009 | 58.1% | 0.43 | 1.0% | 0.9% | no |
| Volatility-scaled momentum | 6m (research) | non-overlapping (every 6 months) | 12 | 0.044 | 75.0% | 0.94 | 5.9% | 4.0% | yes |
| Volatility-scaled momentum | 6m (research) | monthly, overlapping (Newey-West, 5 lags) | 72 | 0.052 | 70.8% | 1.77 | 5.1% | 3.7% | yes |
| Volatility-scaled momentum | 10d (research) | monthly | 77 | -0.023 | 48.1% | -1.44 | -0.5% | -0.1% | no |

## Momentum: results by year [point-in-time]

Evaluation dates as above (3m and 6m: non-overlapping, so 4 and 2 per year).

| Year | 1m mean IC (n) | 3m mean IC (n) | 6m mean IC (n) | 10d mean IC (n) |
| --- | --- | --- | --- | --- |
| 2019 | 0.078 (8) | 0.181 (3) | 0.247 (2) | 0.036 (8) |
| 2020 | -0.062 (12) | -0.040 (4) | -0.117 (2) | -0.058 (12) |
| 2021 | -0.019 (12) | 0.035 (4) | 0.075 (2) | -0.023 (12) |
| 2022 | 0.028 (12) | 0.027 (4) | 0.003 (2) | -0.013 (12) |
| 2023 | -0.010 (12) | 0.002 (4) | 0.087 (2) | -0.024 (12) |
| 2024 | -0.027 (12) | -0.043 (4) | -0.074 (2) | -0.007 (12) |
| 2025 | -0.068 (9) | -0.163 (2) |  | -0.053 (9) |

## Volume and delivery: results by year [point-in-time]

Evaluation dates as above (3m and 6m: non-overlapping, so 4 and 2 per year).

| Year | 1m mean IC (n) | 3m mean IC (n) | 6m mean IC (n) | 10d mean IC (n) |
| --- | --- | --- | --- | --- |
| 2019 | 0.034 (8) | -0.024 (3) | 0.055 (2) | 0.011 (8) |
| 2020 | -0.015 (12) | -0.024 (4) | -0.095 (2) | 0.019 (12) |
| 2021 | 0.020 (12) | 0.003 (4) | -0.016 (2) | 0.014 (12) |
| 2022 | 0.003 (12) | -0.014 (4) | 0.031 (2) | 0.006 (12) |
| 2023 | 0.053 (12) | -0.023 (4) | 0.012 (2) | 0.027 (12) |
| 2024 | 0.012 (12) | 0.064 (4) | 0.103 (2) | 0.009 (12) |
| 2025 | 0.031 (9) | -0.041 (2) |  | 0.023 (9) |

## Membership coverage [point-in-time]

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
- Point-in-time members per formation date: median 500 (min 496, max 505).

## Setup [point-in-time]

- Gates: series EQ; raw price >= 50; 20-day median traded value >= Rs 10 Cr; >= 200 trading days of history. Eligible stocks on the 78 scored formation dates (2019-05-31 to 2025-10-31): median 334 (min 183, max 457).
- Formation on each month-end trading day; forward return from that close to the close 1m = 21, 3m = 63, 6m = 126, 10d = 10 trading days later (a stock that stops trading keeps its last price). Split/bonus-adjusted, ISIN-stitched prices.
- IC: Spearman correlation of the factor's within-sector percentile with the forward return's within-sector percentile. Deciles on the factor percentile (top >= 90, bottom <= 10).
- Momentum: equal-weight mean of within-sector percentiles of 1m/3m/6m return, distance from the 52-week high, trend template (price > 50 > 150 > 200-day average, 200-day rising) and 20-day breakout on 1.5x volume; masked for 252 bars after a demerger. Volume and delivery: 5-day vs 20-day volume and 5-day vs 60-day delivery %.
- Universe: each formation date's point-in-time Nifty 500 (archived official lists on their dates, Tapetide spells between them; docs/phase1a_spec.md, "Point-in-time membership rule"), delisted members included. Price factors only, so the restated-fundamentals caveat does not apply. Not yet in place: the full T23 gates, golden files, costs and tax. The first ~12 months of the window build history, so formation starts once 200+ bars exist.
