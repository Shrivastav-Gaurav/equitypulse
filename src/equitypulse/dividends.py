"""Cash dividends and total returns (audit correction, 2026-12-11).

Forward returns that ignore dividends understate high-yield stocks (cheap stocks pay more), so
the fundamentals IC uses total returns: each cash dividend is reinvested at the close of its
ex-date. Dividends come from NSE's corporate-actions records already stored in `snapshots`
(free; `ep nse-actions` fetched them), resolved to ISINs exactly as splits and bonuses are
(issuer code + symbol, `corporate_actions_nse._Resolver`). Point in time by ex-date: a return
window reads only dividends with ex-date inside it.
"""

from __future__ import annotations

import datetime as dt
import json
from collections.abc import Sequence

import pandas as pd
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from equitypulse.corporate_actions_nse import _Resolver
from equitypulse.db.models import Dividend, Snapshot
from equitypulse.sources.nse_actions import SOURCE_ACTIONS, parse_dividends

ENDPOINT = "corporates-corporateActions"


class LoadDividendsResult(BaseModel):
    records: int = 0  # distinct dividend records with an amount, across all snapshots
    inserted: int = 0
    already_present: int = 0
    corrected: int = 0  # stored amount differed from today's parse of the same record
    not_in_universe: int = 0
    unparsed: int = 0  # equity records naming a dividend without an amount


def load_dividends(session: Session) -> LoadDividendsResult:
    """Every stored NSE corporate-actions snapshot -> `dividends`. Idempotent; no network. A
    stored amount that today's parser reads differently from the same record is corrected
    (the raw record in `snapshots` is the source of truth)."""
    result = LoadDividendsResult()
    rows: dict[tuple[str, str, str, str], dict] = {}
    for (payload,) in session.execute(
        select(Snapshot.payload_json).where(Snapshot.source == "NSE",
                                            Snapshot.endpoint == ENDPOINT)
        .order_by(Snapshot.fetched_at)
    ):
        for row in json.loads(payload):
            key = (str(row.get("symbol")), str(row.get("series")), str(row.get("exDate")),
                   str(row.get("subject")))
            rows[key] = row  # the same record in overlapping fetches counts once
    parsed, result.unparsed = parse_dividends(list(rows.values()))
    result.records = len(parsed)
    resolver = _Resolver(session)
    existing = {(d.isin, d.ex_date, d.subject): d for d in session.scalars(select(Dividend))}
    for div in parsed:
        isin = resolver.resolve(div)
        if isin is None:
            result.not_in_universe += 1
            continue
        key = (isin, div.ex_date, div.subject)
        if key in existing:
            stored = existing[key]
            if abs(stored.amount - div.amount) > 1e-9:  # derived from the snapshot: re-derive
                stored.amount = div.amount
                result.corrected += 1
            else:
                result.already_present += 1
            continue
        existing[key] = Dividend(isin=isin, ex_date=div.ex_date, amount=div.amount,
                                 subject=div.subject, source=SOURCE_ACTIONS)
        session.add(existing[key])
        result.inserted += 1
    session.flush()
    return result


def dividends_for(session: Session, chain: Sequence[str], end: dt.date
                  ) -> list[tuple[dt.date, float]]:
    """(ex_date, rupees per share) for an ISIN chain, ex-date <= end, one per ex-date."""
    out: dict[dt.date, float] = {}
    seen: set[tuple[dt.date, str]] = set()
    for ex, amount, subject in session.execute(
        select(Dividend.ex_date, Dividend.amount, Dividend.subject).where(
            Dividend.isin.in_(list(chain)), Dividend.ex_date <= end).order_by(Dividend.ex_date)
    ):
        if (ex, subject) in seen:  # one record stored on two chain ISINs counts once
            continue
        seen.add((ex, subject))
        out[ex] = out.get(ex, 0.0) + float(amount)
    return sorted(out.items())


def with_dividends(prices: pd.DataFrame, dividends: Sequence[tuple[dt.date, float]]
                   ) -> pd.Series:
    """Dividend per share on each bar of `adjusted_prices` output, on the adjusted basis.

    A dividend lands on the first bar on or after its ex-date (a stock may not trade that
    day) and is multiplied by that bar's split/bonus factor, as its close is. One before the
    first bar is dropped."""
    out = pd.Series(0.0, index=prices.index)
    if prices.empty:
        return out
    dates = list(prices["date"])
    for ex, amount in dividends:
        pos = next((i for i, d in enumerate(dates) if d >= ex), None)
        if pos is None or (pos == 0 and dates[0] > ex):
            continue
        label = prices.index[pos]
        out.loc[label] += amount * float(prices["factor"].iloc[pos])
    return out


def total_return_index(close: pd.Series, dividends: pd.Series) -> pd.Series:
    """Index of close with dividends reinvested on the ex-date bar: r_t = (P_t + D_t) / P_{t-1}.
    Starts at 1.0 on the first bar."""
    gross = (close + dividends.reindex(close.index, fill_value=0.0)) / close.shift(1)
    return gross.fillna(1.0).cumprod()
