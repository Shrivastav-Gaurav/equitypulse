"""A price-only rebalancing backtest for research and the demo pack.

Deterministic: picks, exposure and dates come from the caller; this module only books the
trades. Costs are half the round trip on each side of every trade. Realised gains are short
term (the 20% STCG rate, applied to every hold, which overstates tax on any name held past 12
months), netted per financial year (April-March) with losses carried forward; a year's tax is
owed from its last trading day and paid at the next rebalance or the end. Cash earns nothing.
No dividends: a price-only result understates a total-return one.
"""

import datetime as dt
from collections.abc import Sequence

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field

EPS = 1e-12


class CostTax(BaseModel):
    round_trip_cost: float = Field(ge=0, le=0.05)
    stcg_rate: float = Field(ge=0, le=1)


class Rebalance(BaseModel):
    day: dt.date  # trades at this day's close
    picks: list[str]  # equal weight
    invested: float = Field(default=1.0, gt=0, le=1)  # share of equity in the picks


class BacktestResult(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    equity: pd.Series  # by day, net of tax owed; the last value is after liquidation
    turnover: pd.Series  # by rebalance day: traded value / equity
    taxes: dict[int, float]  # financial year (starting April of) -> tax


def financial_year(day: dt.date) -> int:
    return day.year if day.month >= 4 else day.year - 1


def run_backtest(closes: pd.DataFrame, rebalances: Sequence[Rebalance], *, end: dt.date,
                 cost_tax: CostTax) -> BacktestResult:
    """`closes`: adjusted closes, one column per stock, indexed by trading day. A stock that
    stops trading keeps its last close."""
    half = cost_tax.round_trip_cost / 2
    by_day = {r.day: r for r in rebalances}
    start = min(by_day)
    px = closes.sort_index().ffill()
    days = [d for d in px.index if start <= d <= end]
    cash, owed, carry = 1.0, 0.0, 0.0
    shares: dict[str, float] = {}
    basis: dict[str, float] = {}
    realised: dict[int, float] = {}
    taxes: dict[int, float] = {}
    equity, turnover = {}, {}

    def value(stock: str, day: dt.date) -> float:
        return shares[stock] * float(px.at[day, stock])

    def sell(stock: str, day: dt.date, amount: float) -> float:
        held = value(stock, day)
        frac = min(1.0, amount / held) if held > EPS else 1.0
        proceeds = held * frac * (1 - half)
        gain = proceeds - basis[stock] * frac
        realised[financial_year(day)] = realised.get(financial_year(day), 0.0) + gain
        shares[stock] *= 1 - frac
        basis[stock] *= 1 - frac
        if shares[stock] * float(px.at[day, stock]) <= EPS:
            del shares[stock], basis[stock]
        return proceeds

    for i, day in enumerate(days):
        if day in by_day:
            reb = by_day[day]
            cash -= owed
            owed = 0.0
            total = cash + sum(value(s, day) for s in shares)
            target = {s: total * reb.invested / len(reb.picks) for s in reb.picks}
            traded = 0.0
            for s in list(shares):
                excess = value(s, day) - target.get(s, 0.0)
                if excess > EPS:
                    traded += excess
                    cash += sell(s, day, excess)
            buys = {s: t - (value(s, day) if s in shares else 0.0) for s, t in target.items()}
            buys = {s: b for s, b in buys.items() if b > EPS}
            scale = min(1.0, cash / sum(buys.values())) if buys else 1.0
            for s, b in buys.items():
                spend = b * scale
                price = float(px.at[day, s])
                if not price == price:  # no close yet: the money stays in cash
                    continue
                shares[s] = shares.get(s, 0.0) + spend * (1 - half) / price
                basis[s] = basis.get(s, 0.0) + spend
                cash -= spend
                traded += spend
            turnover[day] = traded / total if total > EPS else 0.0
        if day == days[-1]:
            for s in list(shares):
                cash += sell(s, day, value(s, day))
        nxt = days[i + 1] if i + 1 < len(days) else None
        fy = financial_year(day)
        if (nxt is None or financial_year(nxt) != fy) and fy in realised:
            net = realised[fy] - carry
            taxes[fy] = cost_tax.stcg_rate * net if net > 0 else 0.0
            carry = 0.0 if net > 0 else -net
            owed += taxes[fy]
        if nxt is None:
            cash -= owed
            owed = 0.0
        equity[day] = cash + sum(value(s, day) for s in shares) - owed
    return BacktestResult(equity=pd.Series(equity), turnover=pd.Series(turnover, dtype=float),
                          taxes=taxes)
