"""Share counts on one basis, from net profit / EPS per quarter.

No share count is stored, and Tapetide's EPS mixes bases: a comparative it took from a later
filing is restated for a split or bonus that happened after the period (TATASTEEL FY2022, IRCTC
FY2020), the rest is not. Each quarter's count profit / EPS is therefore put on today's basis
(every split and bonus applied) by choosing how many of the actions after its period end the
EPS already reflects: the choice that lands closest to the next quarter's count. Splits and
bonuses multiply the count by k = 1 / adj_factor (at least 1.1 for the ratios NSE lists), well
above quarter-to-quarter issuance, so the choice is clear. On a date D the panel passes only
the quarters filed before D and the actions with ex-date on or before D, so "today's basis" is
D's basis and neither the basis choice nor the outlier rule reads anything later.
"""

from __future__ import annotations

import datetime as dt
import math
from collections.abc import Sequence

import pandas as pd

MIN_ABS_EPS = 0.1  # EPS rounds to 2 decimals: below this the count is off by over 5%

OUTLIER_WINDOW, OUTLIER_RATIO = 5, 1.5
Action = tuple[dt.date, float]  # (ex_date, k): shares multiply by k on the ex-date


def share_counts(quarterly: pd.DataFrame, actions: Sequence[Action]) -> pd.Series:
    """Shares (crore, as profit is in crore and EPS in rupees) per quarter, on today's basis."""
    if quarterly.empty or "eps" not in quarterly or "profit" not in quarterly:
        return pd.Series(dtype=float, index=quarterly.index)
    profit, eps = quarterly["profit"], quarterly["eps"]
    valid = (eps.abs() >= MIN_ABS_EPS) & (profit * eps > 0)
    raw = (profit / eps).where(valid)
    ordered = sorted(actions)
    out = pd.Series(float("nan"), index=quarterly.index)
    reference: float | None = None
    for end in reversed(list(quarterly.index)):
        s = raw.loc[end]
        if not math.isfinite(s):
            continue
        later = [k for ex, k in ordered if ex > end]
        candidates = [s * math.prod(later[j:]) for j in range(len(later) + 1)]
        if reference is None:
            pick = candidates[0]  # no later count to compare: assume its own basis
        else:
            ref = reference
            pick = min(candidates, key=lambda c: abs(math.log(c / ref)))
        out.loc[end] = pick
        reference = pick
    return _drop_outliers(out)


def _drop_outliers(counts: pd.Series) -> pd.Series:
    """A count far from its neighbours' median is a bad profit or EPS figure (PRAJIND Sep 2024:
    profit 0.01 Cr against EPS 2.93), not a change in shares: it is dropped."""
    valid = counts.dropna()
    if len(valid) < 3:
        return counts
    med = valid.rolling(OUTLIER_WINDOW, center=True, min_periods=3).median()
    ok = (valid / med).between(1 / OUTLIER_RATIO, OUTLIER_RATIO)
    return counts.where(ok.reindex(counts.index, fill_value=False))


def shares_on(counts: pd.Series, quarter_end: dt.date, day: dt.date,
              actions: Sequence[Action]) -> float:
    """The count of `quarter_end` on `day`'s basis: today's basis less the actions after day."""
    value = counts.get(quarter_end, float("nan"))
    return float(value) / math.prod(k for ex, k in actions if ex > day)


def latest_count(counts: pd.Series, visible_quarters: Sequence[dt.date], *, last: int = 4,
                 eps: pd.Series | None = None) -> dt.date | None:
    """Of the last `last` visible quarters with a count, the one with the largest |EPS| (the
    least rounding error), else the latest."""
    recent = [end for end in list(visible_quarters)[::-1][:last]
              if math.isfinite(counts.get(end, float("nan")))]
    if not recent:
        return None
    if eps is None:
        return recent[0]
    return max(recent, key=lambda end: abs(float(eps.get(end, 0.0) or 0.0)))
