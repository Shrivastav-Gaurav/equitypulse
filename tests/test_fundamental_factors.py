"""T25: fundamentals as known on a date, share counts on one basis, and the factor inputs.

Every number here is hand-computed in the comments, so a test documents its formula.
"""

import datetime as dt
import math

import pandas as pd
import pytest

from equitypulse.factors import frameworks, growth, quality, valuation
from equitypulse.factors.shares import share_counts, shares_on
from equitypulse.factors.statements import Book

D = dt.date


def rows(*items: tuple) -> pd.DataFrame:
    """(statement, period_end, field, filing_date, value)."""
    return pd.DataFrame(items, columns=["statement", "period_end", "field", "filing_date",
                                        "value"])


def quarters(field_values: dict[str, list[float]], ends: list[dt.date],
             statement: str = "quarterly", lag: int = 45) -> list[tuple]:
    out = []
    for field, values in field_values.items():
        for end, v in zip(ends, values, strict=True):
            out.append((statement, end, field, end + dt.timedelta(days=lag), v))
    return out


Q_ENDS = [D(2022, 6, 30), D(2022, 9, 30), D(2022, 12, 31), D(2023, 3, 31), D(2023, 6, 30),
          D(2023, 9, 30), D(2023, 12, 31), D(2024, 3, 31), D(2024, 6, 30)]


# ── the point-in-time view ────────────────────────────────────────────────────


def test_a_filing_is_usable_only_after_its_filing_date():
    # Audit correction (2026-12-11): a result filed on D (often after the close) is usable
    # from the next trading day, so on a trading day D only filing_date < D is read.
    book = Book(rows(("quarterly", D(2024, 3, 31), "revenue", D(2024, 5, 10), 100.0),
                     ("quarterly", D(2024, 3, 31), "revenue", D(2024, 8, 10), 90.0)))
    assert book.as_of(D(2024, 5, 9)).quarterly.empty
    assert book.as_of(D(2024, 5, 10)).quarterly.empty
    assert book.as_of(D(2024, 5, 13)).quarterly.loc[D(2024, 3, 31), "revenue"] == 100.0
    assert book.as_of(D(2024, 8, 10)).quarterly.loc[D(2024, 3, 31), "revenue"] == 100.0
    assert book.as_of(D(2024, 8, 12)).quarterly.loc[D(2024, 3, 31), "revenue"] == 90.0


def test_a_zero_attributable_profit_is_treated_as_missing():
    book = Book(rows(("quarterly", D(2024, 3, 31), "net_profit", D(2024, 5, 1), 50.0),
                     ("quarterly", D(2024, 3, 31), "net_profit_attributable_to_owners",
                      D(2024, 5, 1), 0.0),
                     ("quarterly", D(2024, 6, 30), "net_profit", D(2024, 8, 1), 60.0),
                     ("quarterly", D(2024, 6, 30), "net_profit_attributable_to_owners",
                      D(2024, 8, 1), 55.0)))
    q = book.as_of(D(2024, 9, 1)).quarterly
    assert q["profit"].tolist() == [50.0, 55.0]


# ── shares on one basis ───────────────────────────────────────────────────────


def test_shares_follow_each_quarters_own_basis_and_a_restated_eps_is_recognised():
    # 10 crore shares; a 1:5 split on 2023-10-01. The source restated Jun 2023's EPS to the
    # new basis (as Tapetide does for the comparative), but not Mar 2023's.
    ends = [D(2023, 3, 31), D(2023, 6, 30), D(2023, 9, 30), D(2023, 12, 31)]
    q = pd.DataFrame({"profit": [100.0, 100.0, 100.0, 100.0],
                      "eps": [10.0, 2.0, 10.0, 2.0]}, index=pd.Index(ends, name="period_end"))
    # Sep 2023: EPS 10 is pre-split (filed after the split but unrestated here on purpose)
    counts = share_counts(q, [(D(2023, 10, 1), 5.0)])
    assert counts.tolist() == pytest.approx([50.0, 50.0, 50.0, 50.0])  # today's basis
    # On a date before the split the price is pre-split, so the count is too.
    assert shares_on(counts, D(2023, 6, 30), D(2023, 8, 1), [(D(2023, 10, 1), 5.0)]) == 10.0
    assert shares_on(counts, D(2023, 12, 31), D(2024, 2, 1), [(D(2023, 10, 1), 5.0)]) == 50.0


def test_a_tiny_or_sign_mismatched_eps_gives_no_count():
    ends = [D(2023, 3, 31), D(2023, 6, 30), D(2023, 9, 30)]
    q = pd.DataFrame({"profit": [1.0, -5.0, 100.0], "eps": [0.05, 2.0, 10.0]},
                     index=pd.Index(ends, name="period_end"))
    counts = share_counts(q, [])
    assert math.isnan(counts.iloc[0]) and math.isnan(counts.iloc[1])
    assert counts.iloc[2] == 10.0


# ── reported growth ───────────────────────────────────────────────────────────


def growth_book() -> Book:
    revenue = [80, 85, 90, 95, 100, 104, 108, 112, 120]
    profit = [8, 8, 9, 9, 10, 10, 11, 11, 15]
    eps = [p / 10 for p in profit]  # 10 crore shares throughout
    items = quarters({"revenue": revenue, "net_profit": profit, "eps": eps}, Q_ENDS)
    items += [("profit_loss", D(2021, 3, 31), "revenue", D(2021, 5, 30), 250.0),
              ("profit_loss", D(2024, 3, 31), "revenue", D(2024, 5, 30), 432.0)]
    return Book(rows(*items))


def test_growth_inputs_from_the_latest_quarter_and_three_years_of_sales():
    book = growth_book()
    st = book.as_of(D(2024, 9, 1))
    counts = share_counts(st.quarterly, [])
    got = growth.growth_inputs(st, counts)
    assert got["sales_yoy"] == pytest.approx(120 / 100 - 1)   # Jun 2024 vs Jun 2023
    assert got["sales_qoq"] == pytest.approx(120 / 112 - 1)
    assert got["eps_yoy"] == pytest.approx(1.5 / 1.0 - 1)
    assert got["eps_qoq"] == pytest.approx(1.5 / 1.1 - 1)
    assert got["sales_cagr_3y"] == pytest.approx((432 / 250) ** (1 / 3) - 1)
    assert got["_quarter_end"] == D(2024, 6, 30)


def test_growth_from_a_negative_base_keeps_its_direction():
    assert growth.change(5.0, -10.0) == pytest.approx(1.5)   # a smaller loss... to a profit
    assert growth.change(-20.0, -10.0) == pytest.approx(-1.0)  # a bigger loss is worse
    assert math.isnan(growth.change(5.0, 0.0))


def test_before_the_june_filing_the_march_quarter_is_the_latest():
    for day in (D(2024, 8, 13), D(2024, 8, 14)):  # Jun 2024 is filed on 2024-08-14
        st = growth_book().as_of(day)
        assert growth.growth_inputs(st, share_counts(st.quarterly, []))["_quarter_end"] == D(
            2024, 3, 31)


# ── quality and Piotroski ─────────────────────────────────────────────────────


def annual_book() -> Book:
    """Three fiscal years, hand-scored below."""
    fy = [D(2022, 3, 31), D(2023, 3, 31), D(2024, 3, 31)]
    pl = {"revenue": [1000, 1100, 1300], "net_profit": [80, 90, 120],
          "ebit": [130, 150, 190], "operating_profit": [150, 170, 220]}
    bs = {"total_assets": [1000, 1050, 1100], "borrowings": [300, 280, 250],
          "share_capital": [10, 10, 10], "reserves": [490, 570, 680],
          "current_assets": [400, 420, 480], "current_liabilities": [300, 300, 320],
          "cash_equivalents": [50, 60, 90]}
    cf = {"cash_from_operations": [100, 110, 150], "capex": [-60, -70, -80]}
    items = (quarters(pl, fy, "profit_loss", 60) + quarters(bs, fy, "balance_sheet", 60)
             + quarters(cf, fy, "cash_flow", 60))
    items += quarters({"net_profit": [30, 30, 30], "eps": [3.0, 3.0, 3.0]}, fy)  # 10 cr shares
    return Book(rows(*items))


def test_quality_inputs_by_hand():
    st = annual_book().as_of(D(2024, 7, 1))
    got = quality.quality_inputs(st, share_counts(st.quarterly, []))
    # ROCE = EBIT / (equity + borrowings): 130/800, 150/860, 190/940
    assert got["roce"] == pytest.approx((130 / 800 + 150 / 860 + 190 / 940) / 3)
    assert got["neg_de"] == pytest.approx(-250 / 690)
    assert got["cash_conversion"] == pytest.approx((100 + 110 + 150) / (80 + 90 + 120))
    assert got["piotroski"] == 9.0
    assert got["_year_end"] == D(2024, 3, 31)


def test_piotroski_worked_example_signal_by_signal():
    st = annual_book().as_of(D(2024, 7, 1))
    signals = frameworks.piotroski_signals(quality.annual_frame(st, share_counts(st.quarterly,
                                                                                 [])))
    # FY2024 vs FY2023, beginning-of-year assets:
    # ROA 120/1050 > 0; CFO 150 > 0; ROA up from 90/1000; CFO 150 > NI 120;
    # leverage 250/1100 < 280/1050; current ratio 480/320 > 420/300; shares flat;
    # operating margin 220/1300 > 170/1100; turnover 1300/1050 > 1100/1000.
    assert signals == {"roa_positive": True, "cfo_positive": True, "roa_up": True,
                       "accruals": True, "leverage_down": True, "liquidity_up": True,
                       "no_new_shares": True, "margin_up": True, "turnover_up": True}


def test_piotroski_needs_seven_signals_and_scales_to_nine():
    assert frameworks.piotroski_score({"a": True, "b": False, "c": True, "d": True, "e": True,
                                       "f": True, "g": None, "h": True, "i": True}) == (
        pytest.approx(9 * 7 / 8))
    assert math.isnan(frameworks.piotroski_score({"a": True, "b": None, "c": None, "d": True,
                                                  "e": True, "f": True, "g": None, "h": True,
                                                  "i": True}))


def test_negative_equity_ranks_worst_on_debt_to_equity():
    assert quality.neg_debt_to_equity(100.0, -5.0) == -math.inf
    assert quality.neg_debt_to_equity(0.0, 50.0) == 0.0


def test_cash_conversion_is_missing_when_three_year_profit_is_not_positive():
    assert math.isnan(quality.cash_conversion([10.0, 10.0, 10.0], [-5.0, 2.0, 3.0]))


# ── valuation ─────────────────────────────────────────────────────────────────


def test_ttm_needs_four_consecutive_quarters():
    q = pd.DataFrame({"profit": [10.0, 11.0, 12.0, 13.0]},
                     index=pd.Index(Q_ENDS[:4], name="period_end"))
    assert valuation.ttm(q, "profit") == 46.0
    gap = q.drop(index=Q_ENDS[1])
    assert math.isnan(valuation.ttm(gap, "profit"))


def test_yields_by_hand():
    # market cap = 200 x 10 crore shares = 2000 Cr; EV = 2000 + 250 - 90 = 2160
    got = valuation.yields(price=200.0, shares=10.0, ttm_profit=120.0, ttm_ebitda=216.0,
                           borrowings=250.0, cash=90.0)
    assert got == {"earnings_yield": pytest.approx(0.06),
                   "ebitda_ev": pytest.approx(0.1), "market_cap": pytest.approx(2000.0)}


def test_without_cash_there_is_no_ev_input_not_a_zero_cash_guess():
    got = valuation.yields(price=200.0, shares=10.0, ttm_profit=120.0, ttm_ebitda=216.0,
                           borrowings=250.0, cash=float("nan"))
    assert math.isnan(got["ebitda_ev"]) and got["earnings_yield"] == pytest.approx(0.06)


def test_own_history_relative_uses_only_earlier_month_ends_and_needs_24():
    s = pd.Series([0.05] * 30 + [0.08], index=range(31), dtype=float)
    rel = valuation.vs_own_history(s, window=60, min_periods=24)
    assert rel.iloc[-1] == pytest.approx(0.03)
    assert rel.iloc[:24].isna().all() and rel.iloc[24] == pytest.approx(0.0)


# ── Mohanram ──────────────────────────────────────────────────────────────────


def test_mohanram_counts_signals_against_sector_medians():
    parts = pd.DataFrame({
        "roa": [0.10, 0.02, 0.05], "cfroa": [0.12, 0.01, 0.05], "cfo_minus_ni": [0.2, -0.5, 0.0],
        "earnings_var": [0.01, 0.05, 0.03], "sales_growth_var": [0.02, 0.10, 0.05],
        "capex_intensity": [0.08, 0.01, 0.05]}, index=["A", "B", "C"])
    sectors = pd.Series({"A": "X", "B": "X", "C": "X"})
    g = frameworks.mohanram_g(parts, sectors, min_size=2)
    # medians: roa .05, cfroa .05, var .03, sales var .05, capex .05; CFO > NI: A only
    assert g.to_dict() == {"A": 6.0, "B": 0.0, "C": 0.0}


# ── the monthly panel ─────────────────────────────────────────────────────────


def test_stock_inputs_are_priced_on_each_dates_share_basis_and_go_stale():
    from equitypulse.factors.fundamental_panel import stock_inputs

    ends = Q_ENDS[:8]  # Jun 2022 .. Mar 2024, 10 crore shares; a 1:2 bonus on 2024-01-15
    profit = [10.0] * 8
    eps = [1.0] * 6 + [0.5, 0.5]  # Dec 2023 filed after the bonus: on the new basis
    items = quarters({"revenue": [100.0] * 8, "net_profit": profit, "eps": eps,
                      "operating_profit": [20.0] * 8}, ends)
    actions = [(D(2024, 1, 15), 2.0)]
    closes = pd.Series({D(2023, 12, 29): 100.0, D(2024, 2, 29): 50.0, D(2025, 6, 30): 50.0})
    out = stock_inputs(Book(rows(*items)), actions, closes)
    # Before the bonus: 10 crore shares at 100 = 1,000 Cr; after: 20 crore at 50 = 1,000 Cr.
    assert out.loc[D(2023, 12, 29), "market_cap"] == pytest.approx(1000.0)
    assert out.loc[D(2024, 2, 29), "market_cap"] == pytest.approx(1000.0)
    assert out.loc[D(2024, 2, 29), "earnings_yield"] == pytest.approx(40.0 / 1000.0)
    # By mid-2025 the last quarter (Dec 2023 on 2024-02-29... Mar 2024) is over 200 days old.
    assert math.isnan(out.loc[D(2025, 6, 30), "earnings_yield"])
    assert math.isnan(out.loc[D(2025, 6, 30), "sales_yoy"])


def test_the_count_comes_from_the_recent_quarter_with_the_largest_eps():
    from equitypulse.factors.shares import latest_count

    ends = [D(2024, 3, 31), D(2024, 6, 30), D(2024, 9, 30)]
    counts = pd.Series([1247.0, 1250.0, 1249.0], index=ends)
    eps = pd.Series([0.49, 0.42, 0.12], index=ends)
    assert latest_count(counts, ends, eps=eps) == D(2024, 3, 31)
    assert latest_count(counts, ends) == D(2024, 9, 30)


def test_a_count_far_from_its_neighbours_is_a_bad_figure_and_dropped():
    ends = [D(2024, 3, 31), D(2024, 6, 30), D(2024, 9, 30), D(2024, 12, 31), D(2025, 3, 31)]
    q = pd.DataFrame({"profit": [91.93, 84.18, 0.01, 41.10, 40.16],
                      "eps": [5.00, 4.58, 2.93, 2.23, 2.17]},
                     index=pd.Index(ends, name="period_end"))
    counts = share_counts(q, [])
    assert math.isnan(counts[D(2024, 9, 30)])
    assert counts.drop(D(2024, 9, 30)).between(18.3, 18.6).all()


def test_a_count_from_an_older_quarter_still_prices_a_fresh_stock():
    from equitypulse.factors.fundamental_panel import stock_inputs

    ends = Q_ENDS[:8]
    eps = [5.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0]  # largest EPS is a year before the latest
    items = quarters({"revenue": [100.0] * 8, "net_profit": [p * 10 for p in eps], "eps": eps,
                      "operating_profit": [20.0] * 8}, ends)
    out = stock_inputs(Book(rows(*items)), [], pd.Series({D(2024, 6, 28): 100.0}))
    assert out.loc[D(2024, 6, 28), "market_cap"] == pytest.approx(1000.0)


def test_the_share_count_on_a_date_reads_no_later_quarter_or_action():
    # Audit correction (2026-12-11). Six quarters of 10 crore shares, then 16 crore in Dec
    # 2023 (an issue). On 2024-01-31 the jump is 1.6x its known neighbours, so the outlier rule
    # drops it and the count stays 10. Two later quarters at 16, and a 1:1 bonus in 2024, are
    # not known then and must not change that (reading them, the jump looks normal).
    from equitypulse.factors.fundamental_panel import stock_inputs

    ends = Q_ENDS[:9]  # Jun 2022 .. Jun 2024
    profit = [10.0] * 6 + [32.0, 32.0, 32.0]
    eps = [1.0] * 6 + [2.0, 2.0, 1.0]  # Jun 2024 filed after the bonus: on the new basis
    items = quarters({"revenue": [100.0] * 9, "net_profit": profit, "eps": eps,
                      "operating_profit": [20.0] * 9}, ends, lag=20)
    actions = [(D(2024, 5, 15), 2.0)]
    day = D(2024, 1, 31)  # Dec 2023 filed 2024-01-20
    out = stock_inputs(Book(rows(*items)), actions, pd.Series({day: 100.0}))
    assert out.loc[day, "market_cap"] == pytest.approx(10.0 * 100.0)
