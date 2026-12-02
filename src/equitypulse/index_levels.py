"""Daily Nifty 500 and India VIX closes into `index_levels`: the regime gate's inputs.

This is the part of T20 the regime gate needs. Nifty200 Momentum 30 (price and TRI) and the
sector indices come with the rest of T20.
"""

import datetime as dt
from collections.abc import Callable, Iterable

from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from equitypulse.audit import AuditContext
from equitypulse.calendar import today_ist
from equitypulse.db.models import IndexLevel
from equitypulse.snapshots import store_snapshot
from equitypulse.sources.indices import (
    INDEX_CLOSE_NAMES,
    INDEX_CLOSE_SOURCE,
    fetch_index_close,
    parse_index_close,
)
from equitypulse.sources.nse import NseFetchError, NseFormatError

JOB = "index_levels"


class IndexLevelsResult(BaseModel):
    loaded: int = 0
    already_loaded: int = 0
    failed: list[dt.date] = Field(default_factory=list)


def load_index_levels(
    session: Session,
    trading_days: Iterable[dt.date],
    *,
    fetch: Callable[[dt.date], str] = fetch_index_close,
    refresh: bool = False,
    now: dt.datetime | None = None,
    progress: Callable[[str], None] = lambda _msg: None,
) -> IndexLevelsResult:
    """Load each trading day's closes, committing per day. A day already holding every index
    is skipped unless `refresh`. A missing or malformed file is listed in `failed` and makes
    the run DEGRADED; that day gets no rows rather than a partial set."""
    names = list(INDEX_CLOSE_NAMES.values())
    result = IndexLevelsResult()
    with AuditContext(session, job=JOB, source=INDEX_CLOSE_SOURCE, as_of=today_ist(now),
                      now=now) as ctx:
        for day in trading_days:
            have = session.scalar(select(func.count()).select_from(IndexLevel).where(
                IndexLevel.date == day, IndexLevel.index_name.in_(names)))
            if have == len(names) and not refresh:
                result.already_loaded += 1
                continue
            try:
                closes = parse_index_close(fetch(day), day)
            except (NseFetchError, NseFormatError) as exc:
                result.failed.append(day)
                progress(f"{day} FAILED {exc}")
                continue
            store_snapshot(session, source=INDEX_CLOSE_SOURCE, endpoint="ind_close_all",
                           entity="", as_of=day, payload=closes, fetched_at=now)
            for name, close in closes.items():
                row = session.get(IndexLevel, (name, day))
                if row is None:
                    session.add(IndexLevel(index_name=name, date=day, close=close,
                                           tri_close=None, source=INDEX_CLOSE_SOURCE))
                else:  # the NSE file has no TRI: a stored one (benchmarks.py) is kept
                    row.close, row.source = close, INDEX_CLOSE_SOURCE
            session.commit()
            result.loaded += 1
        ctx.rows_written = result.loaded * len(names)
        ctx.degraded = bool(result.failed)
    session.commit()
    return result
