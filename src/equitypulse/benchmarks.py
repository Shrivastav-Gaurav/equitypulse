"""Benchmark total-return indices: Nifty 500 TRI and Nifty500 Value 50 TRI (hypotheses.md).

TRI goes into `index_levels.tri_close`. A Nifty 500 day already loaded from NSE's daily file
keeps NSE's price close and only gains its TRI. A day without a row (all of Nifty500 Value 50)
is added with the price close from niftyindices. A stored TRI is never overwritten: a different
value is counted as a conflict. The two sources' price closes are compared as a check.
"""

import datetime as dt
from collections.abc import Callable, Mapping

import pandas as pd
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from equitypulse.audit import AuditContext
from equitypulse.calendar import today_ist
from equitypulse.db.models import IndexLevel
from equitypulse.snapshots import store_snapshot
from equitypulse.sources.indices import (
    BENCHMARKS,
    NIFTYINDICES_SOURCE,
    PRICE_ENDPOINT,
    TRI_ENDPOINT,
    fetch_niftyindices,
    parse_niftyindices,
)
from equitypulse.sources.nse import NseFetchError, NseFormatError

JOB = "benchmarks"
TOLERANCE = 1e-4  # relative; both sources print closes to the paisa


class IndexResult(BaseModel):
    index_name: str
    first: dt.date | None = None
    last: dt.date | None = None
    tri_rows: int = 0
    tri_filled: int = 0
    added: int = 0
    tri_conflicts: int = 0
    close_mismatches: int = 0
    without_price: int = 0


class BenchmarksResult(BaseModel):
    indices: list[IndexResult] = Field(default_factory=list)
    failed: dict[str, str] = Field(default_factory=dict)


Fetch = Callable[[str, str, dt.date, dt.date], str]


def load_benchmarks(
    session: Session,
    start: dt.date,
    end: dt.date,
    *,
    fetch: Fetch = fetch_niftyindices,
    now: dt.datetime | None = None,
    indices: Mapping[str, str] = BENCHMARKS,
) -> BenchmarksResult:
    """Fetch both series for each benchmark, store the raw responses, then fill. An index
    whose fetch fails or returns no TRI is listed in `failed` and the run is DEGRADED.
    `indices` ({ours: niftyindices name}) loads others, e.g. a comparison index for a demo."""
    result = BenchmarksResult()
    with AuditContext(session, job=JOB, source=NIFTYINDICES_SOURCE, as_of=today_ist(now),
                      now=now) as ctx:
        for ours, theirs in indices.items():
            try:
                texts = {ep: fetch(ep, theirs, start, end) for ep in (TRI_ENDPOINT, PRICE_ENDPOINT)}
                tri = parse_niftyindices(texts[TRI_ENDPOINT], TRI_ENDPOINT)
                price = parse_niftyindices(texts[PRICE_ENDPOINT], PRICE_ENDPOINT)
                if not tri:
                    raise NseFormatError(f"no TRI rows for {theirs} {start}..{end}")
            except (NseFetchError, NseFormatError) as exc:
                result.failed[ours] = str(exc)[:300]
                continue
            for ep, text in texts.items():
                store_snapshot(session, source=NIFTYINDICES_SOURCE, endpoint=ep,
                               entity=f"{theirs}:{start}:{end}", as_of=end,
                               payload={"text": text}, fetched_at=now)
            result.indices.append(_apply(session, ours, tri, price))
            session.commit()
        ctx.rows_written = sum(r.tri_filled + r.added for r in result.indices)
        ctx.anomaly_count = sum(r.tri_conflicts + r.close_mismatches + r.without_price
                                for r in result.indices)
        ctx.degraded = bool(result.failed)
        if result.failed:
            ctx.note = "; ".join(f"{k}: {v}" for k, v in result.failed.items())[:500]
    session.commit()
    return result


# ── reading them for reports ──────────────────────────────────────────────────

# NSE's index launch dates (factsheet "Launch Date"); values before them are NSE's
# back-calculation from the base date, not a live index. Nifty500 Value 50: base 2005-04-01,
# launched 2018-10-24 (niftyindices.com/Factsheet/FactsheetNIFTY500Value50.pdf, read 2026-12-02).
# Nifty200 Momentum 30: base 2005-04-01, launched 2020-08-25 (NSE Indices press release
# ind_prs25082020, read 2026-12-12).
LAUNCH_DATES: dict[str, dt.date] = {"NIFTY500VALUE50": dt.date(2018, 10, 24),
                                    "NIFTY200MOMENTUM30": dt.date(2020, 8, 25)}
ALWAYS = "NIFTY500"  # every benchmark is shown alongside Nifty 500 TRI (decided 2026-12-02)


def benchmark_tri(
    session: Session, start: dt.date, end: dt.date, *, names: tuple[str, ...] = ()
) -> pd.DataFrame:
    """Daily TRI by date, one column per benchmark. Nifty 500 TRI is always the first column,
    whatever is asked for. Each benchmark with a launch date gains `<name>_back_calculated`
    (True before launch). A stored day without a TRI raises: no report silently mixes price
    and total return."""
    wanted = [ALWAYS, *[n for n in names if n != ALWAYS]]
    rows = session.execute(select(IndexLevel.index_name, IndexLevel.date, IndexLevel.tri_close)
                           .where(IndexLevel.index_name.in_(wanted),
                                  IndexLevel.date.between(start, end))).all()
    missing = sorted({(n, d) for n, d, tri in rows if tri is None})
    if missing:
        raise ValueError(f"no TRI for {len(missing)} benchmark days, first {missing[0]}")
    frame = (pd.DataFrame(rows, columns=["index_name", "date", "tri"])
             .pivot(index="date", columns="index_name", values="tri"))
    frame = frame.reindex(columns=wanted)
    for name in wanted:
        if name in LAUNCH_DATES:
            frame[f"{name}_back_calculated"] = frame.index < LAUNCH_DATES[name]
    return frame


def back_calculated_note(name: str, start: dt.date, end: dt.date) -> str | None:
    """The sentence a report prints when its window reaches before a benchmark's launch."""
    launch = LAUNCH_DATES.get(name)
    if launch is None or start >= launch:
        return None
    last = min(end, launch - dt.timedelta(days=1))
    return (f"{name} from {start} to {last} is back-calculated by NSE (launched {launch}); "
            f"it was not a live index then.")


def _apply(session: Session, ours: str, tri: dict[dt.date, float],
           price: dict[dt.date, float]) -> IndexResult:
    out = IndexResult(index_name=ours, first=min(tri), last=max(tri), tri_rows=len(tri))
    for day, value in sorted(tri.items()):
        row = session.get(IndexLevel, (ours, day))
        if row is None:
            if day not in price:
                out.without_price += 1
                continue
            session.add(IndexLevel(index_name=ours, date=day, close=price[day], tri_close=value,
                                   source=NIFTYINDICES_SOURCE))
            out.added += 1
            continue
        if day in price and abs(row.close - price[day]) > TOLERANCE * row.close:
            out.close_mismatches += 1
        if row.tri_close is None:
            row.tri_close = value
            out.tri_filled += 1
        elif abs(row.tri_close - value) > TOLERANCE * row.tri_close:
            out.tri_conflicts += 1
    session.flush()
    return out
