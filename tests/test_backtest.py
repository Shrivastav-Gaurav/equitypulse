"""Price-only rebalancing backtest: costs, the regime-gate exposure and STCG by financial year."""

import datetime as dt

import pandas as pd
import pytest

from equitypulse.research.backtest import CostTax, Rebalance, financial_year, run_backtest

D = [dt.date(2020, 1, 1) + dt.timedelta(days=i) for i in range(0, 600, 30)]
FREE = CostTax(round_trip_cost=0.0, stcg_rate=0.0)


def closes(**series: list[float]) -> pd.DataFrame:
    n = len(next(iter(series.values())))
    return pd.DataFrame(series, index=D[:n])


def test_financial_year_runs_april_to_march():
    assert financial_year(dt.date(2020, 3, 31)) == 2019
    assert financial_year(dt.date(2020, 4, 1)) == 2020


def test_one_pick_that_doubles_doubles_the_portfolio():
    px = closes(A=[10, 15, 20])
    res = run_backtest(px, [Rebalance(day=D[0], picks=["A"])], end=D[2], cost_tax=FREE)
    assert res.equity.iloc[-1] == pytest.approx(2.0)
    assert res.equity.index[0] == D[0]


def test_costs_are_half_the_round_trip_on_each_side():
    px = closes(A=[10, 20])
    res = run_backtest(px, [Rebalance(day=D[0], picks=["A"])], end=D[1],
                       cost_tax=CostTax(round_trip_cost=0.01, stcg_rate=0.0))
    assert res.equity.iloc[-1] == pytest.approx(0.995 * 2 * 0.995)  # liquidated at the end


def test_risk_off_invests_half_and_keeps_the_rest_in_cash():
    px = closes(A=[10, 20])
    res = run_backtest(px, [Rebalance(day=D[0], picks=["A"], invested=0.5)], end=D[1],
                       cost_tax=FREE)
    assert res.equity.iloc[-1] == pytest.approx(1.5)


def test_a_name_kept_at_the_same_weight_is_not_traded():
    px = closes(A=[10, 20, 20])
    rebs = [Rebalance(day=D[0], picks=["A"]), Rebalance(day=D[1], picks=["A"])]
    res = run_backtest(px, rebs, end=D[2], cost_tax=CostTax(round_trip_cost=0.01, stcg_rate=0.0))
    assert res.equity.iloc[-1] == pytest.approx(0.995 * 2 * 0.995)
    assert res.turnover.loc[D[1]] == pytest.approx(0.0)


def test_rotation_sells_the_old_pick_and_buys_the_new_one():
    px = closes(A=[10, 20, 20], B=[5, 5, 10])
    rebs = [Rebalance(day=D[0], picks=["A"]), Rebalance(day=D[1], picks=["B"])]
    res = run_backtest(px, rebs, end=D[2], cost_tax=FREE)
    assert res.equity.iloc[-1] == pytest.approx(4.0)


def test_stcg_is_paid_on_the_last_day_of_the_financial_year():
    days = [dt.date(2020, 1, 1), dt.date(2020, 3, 31), dt.date(2020, 4, 1)]
    px = pd.DataFrame({"A": [10.0, 20.0, 20.0], "B": [5.0, 5.0, 5.0]}, index=days)
    rebs = [Rebalance(day=days[0], picks=["A"]), Rebalance(day=days[1], picks=["B"])]
    res = run_backtest(px, rebs, end=days[2], cost_tax=CostTax(round_trip_cost=0.0, stcg_rate=0.2))
    assert res.equity.loc[days[1]] == pytest.approx(2.0 - 0.2)  # gain 1.0 taxed at 20%
    assert res.taxes == {2019: pytest.approx(0.2), 2020: 0.0}  # B sold flat at the end


def test_a_loss_is_carried_forward_against_later_gains():
    days = [dt.date(2020, 1, 1), dt.date(2020, 3, 31), dt.date(2020, 6, 1), dt.date(2021, 3, 31)]
    px = pd.DataFrame({"A": [10.0, 5.0, 5.0, 5.0], "B": [10.0, 10.0, 10.0, 40.0]}, index=days)
    rebs = [Rebalance(day=days[0], picks=["A"]), Rebalance(day=days[1], picks=["B"])]
    res = run_backtest(px, rebs, end=days[3], cost_tax=CostTax(round_trip_cost=0.0, stcg_rate=0.2))
    # FY2019: -0.5 realised, no tax. FY2020: 0.5 in B grows 4x, +1.5 realised at the end,
    # less the 0.5 carried loss = 1.0 taxed.
    assert res.taxes == {2019: 0.0, 2020: pytest.approx(0.2)}
    assert res.equity.iloc[-1] == pytest.approx(2.0 - 0.2)


def test_a_stock_that_stops_trading_keeps_its_last_price():
    px = closes(A=[10, 20, float("nan")])
    res = run_backtest(px, [Rebalance(day=D[0], picks=["A"])], end=D[2], cost_tax=FREE)
    assert res.equity.iloc[-1] == pytest.approx(2.0)
