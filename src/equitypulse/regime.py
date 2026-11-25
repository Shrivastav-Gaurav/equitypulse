"""The regime gate (spec, scan rule 5): Nifty 500 below its 200-day average AND India VIX
above 20 means risk-off (no new 1-month trades; 3m/6m risk per trade halved).

Deterministic and point-in-time: a day's state uses closes up to and including that day.
A day with fewer than 200 prior closes, or no VIX print, has no state: unknown is never
reported as normal.
"""

import datetime as dt
from collections import deque
from collections.abc import Iterable, Mapping

from sqlalchemy import select
from sqlalchemy.orm import Session

from equitypulse.db.models import IndexLevel

SMA_DAYS = 200
VIX_THRESHOLD = 20.0
REGIME_RISK_OFF = "risk_off"
REGIME_NORMAL = "normal"


def regime_states(
    days: Iterable[dt.date], index_close: Mapping[dt.date, float], vix: Mapping[dt.date, float]
) -> dict[dt.date, str]:
    """State per day over `days` (ascending trading days). The 200-day average counts the
    days that have an index close."""
    window: deque[float] = deque(maxlen=SMA_DAYS)
    out: dict[dt.date, str] = {}
    for day in days:
        close = index_close.get(day)
        if close is None:
            continue
        window.append(close)
        if len(window) < SMA_DAYS or day not in vix:
            continue
        below = close < sum(window) / SMA_DAYS
        out[day] = REGIME_RISK_OFF if below and vix[day] > VIX_THRESHOLD else REGIME_NORMAL
    return out


def stored_regime_states(session: Session, end: dt.date) -> dict[dt.date, str]:
    """States from `index_levels` up to `end` (nothing after it is read)."""
    rows = session.execute(select(IndexLevel.index_name, IndexLevel.date, IndexLevel.close).where(
        IndexLevel.index_name.in_(("NIFTY500", "INDIAVIX")), IndexLevel.date <= end))
    closes: dict[str, dict[dt.date, float]] = {"NIFTY500": {}, "INDIAVIX": {}}
    for name, day, close in rows:
        closes[name][day] = close
    return regime_states(sorted(closes["NIFTY500"]), closes["NIFTY500"], closes["INDIAVIX"])
