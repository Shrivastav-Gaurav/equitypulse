# Coverage

## Price rows missing (point-in-time Nifty 500 members, NSE bhavcopy)

A member-day is a trading day on which the stock was a member (the month-end's point-in-time list). Missing = no NSE row for any ISIN of the stock that day (suspensions, delistings mid-month, gaps). Explained = covered by a gap note in config/manual_data.yaml.

| Year | Member-days | Missing | Missing % | Explained | Stocks affected |
| --- | --- | --- | --- | --- | --- |
| 2019 | 122,048 | 23 | 0.019% | 0 | 1 |
| 2020 | 125,624 | 0 | 0.000% | 0 | 0 |
| 2021 | 123,195 | 0 | 0.000% | 0 | 0 |
| 2022 | 124,170 | 0 | 0.000% | 0 | 0 |
| 2023 | 123,268 | 13 | 0.011% | 0 | 1 |
| 2024 | 124,460 | 0 | 0.000% | 0 | 0 |
| 2025 | 113,480 | 22 | 0.019% | 0 | 2 |

## Membership agreement per archived list date

NSE's archived official Nifty 500 lists against the second source's membership spells on the same date (counts only).

| List date | Listed | Second source | Both | Overlap | Missing there | Only there |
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

## Filing-date rule mix (stock x period, all stored statements)

reported = the filing date the source gave; deadline = SEBI results deadline (quarter end + 45 days, Q4 + 60); covid_deadline = SEBI's extended 2020 deadlines; annual_report_deadline = cash flow published with the annual report (+180). A filing is used only from the trading day after its date.

| Statement | Rule | Periods | Share |
| --- | --- | --- | --- |
| balance_sheet | covid_deadline | 663 | 8.4% |
| balance_sheet | deadline | 3,629 | 45.9% |
| balance_sheet | reported | 3,608 | 45.7% |
| cash_flow | annual_report_deadline | 3,074 | 39.2% |
| cash_flow | covid_deadline | 657 | 8.4% |
| cash_flow | deadline | 519 | 6.6% |
| cash_flow | reported | 3,594 | 45.8% |
| profit_loss | covid_deadline | 141 | 1.8% |
| profit_loss | deadline | 1,003 | 12.7% |
| profit_loss | reported | 6,756 | 85.5% |
| quarterly | covid_deadline | 104 | 0.4% |
| quarterly | deadline | 1,509 | 5.4% |
| quarterly | reported | 26,408 | 94.2% |
