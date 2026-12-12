# One stock, one date: KEC on 2024-09-27

Every price, volume, factor and return below is computed from NSE data only (bhavcopy prices and volumes, NSE's archived Nifty 500 list, NSE's sector label), using data dated on or before 2024-09-27 for the factor and data after it only for the forward return. The filing dates in the last section are dates only, from the fundamentals source; no fundamental figure is shown.

## Who is in the universe

- ISIN INE389H01022, sector Construction (NSE industry label).
- Universe: NSE's archived Nifty 500 list dated 2024-02-27, the latest on or before 2024-09-27; 501 names, 451 pass the gates that day; 14 of them are in Construction.
- Regime gate on 2024-09-27: normal.

## Gates (all must pass)

| Gate | Rule | KEC |
| --- | --- | --- |
| Series | EQ | EQ |
| Raw close | >= Rs 50 | Rs 1,025.10 |
| 20-day median traded value | >= Rs 10 Cr | Rs 100.9 Cr |
| History | >= 200 trading days | 1532 trading days stored |

## Inputs and the momentum factor

Each input is ranked within the sector (0-100); the factor is the within-sector percentile of the mean of those ranks (at least 4 of 6 inputs needed).

| Input | Meaning | Value | Within-sector percentile |
| --- | --- | --- | --- |
| ret_1m | 1-month return (21 trading days) | +13.8% | 92.3 |
| ret_3m | 3-month return (63) | +15.6% | 84.6 |
| ret_6m | 6-month return (126) | +52.3% | 84.6 |
| dist_52w_high | Distance from 52-week high | -1.4% | 100.0 |
| trend_template | Trend template checks met (of 4) | 4 | 88.5 |
| breakout | 20-day breakout on 1.5x volume (1 = yes) | 0 | 50.0 |

**Momentum factor (pct_momentum): 100.0**, rank 1 of 14 in Construction.

## What happened next (not visible on the date)

Close-to-close, split-adjusted, price only; percentile against the same sector peers.

| Horizon | Exit day | KEC return | Within-sector percentile | Sector median |
| --- | --- | --- | --- | --- |
| 1m | 2024-10-29 | -9.8% | 76.9 | -13.0% |
| 3m | 2024-12-31 | +16.9% | 100.0 | -11.7% |
| 6m | 2025-04-01 | -22.8% | 92.3 | -30.6% |

## Filing dates around the date

When each quarter's results became usable (dates only, no figures). A filing is usable from the trading day after its filing date, so on 2024-09-27 only rows marked yes could be read. Rule: reported = the filing date the data source gave; deadline = SEBI's results deadline used when none was given.

| Quarter end | Filing date | Rule | Usable from | Visible on the date |
| --- | --- | --- | --- | --- |
| 2023-09-30 | 2023-11-01 | reported | 2023-11-02 | yes |
| 2023-12-31 | 2024-01-30 | reported | 2024-01-31 | yes |
| 2024-03-31 | 2024-05-07 | reported | 2024-05-08 | yes |
| 2024-06-30 | 2024-07-26 | reported | 2024-07-29 | yes |
| 2024-09-30 | 2024-11-04 | reported | 2024-11-05 | no |
| 2024-12-31 | 2025-02-03 | reported | 2025-02-04 | no |
| 2025-03-31 | 2025-05-26 | reported | 2025-05-27 | no |
