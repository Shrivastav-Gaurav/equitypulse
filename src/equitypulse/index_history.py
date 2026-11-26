"""Point-in-time index membership from Tapetide's per-stock spells (T19).

`get_stock_index_memberships` returns, per stock, every spell in each tracked index with the
dates that bound its join and exit: the last day it was seen absent before joining and the
first day absent after leaving. Between those bounds and the spell itself membership is
unknown, so those dates go to `membership_brackets` and `members_on` excludes them, counting
them separately: an uncertain date is never treated as member or non-member.

Spells are stored under the ISIN asked about, which is the latest ISIN of its chain: that is
the key `adjusted_prices` stitches a security's history on.
"""

import datetime as dt
import json
from collections.abc import Callable, Iterable
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from equitypulse.audit import AuditContext
from equitypulse.calendar import today_ist
from equitypulse.db.models import (
    IndexCoverage,
    IndexMembership,
    IsinLink,
    MembershipBracket,
    Snapshot,
)
from equitypulse.master import ensure_security
from equitypulse.snapshots import store_snapshot
from equitypulse.sources import indices
from equitypulse.sources.tapetide import (
    SOURCE,
    BudgetExceededError,
    TapetideError,
    TapetideQuotaError,
    call_tool,
)

TOOL = "get_stock_index_memberships"
JOB = "index_history"
INDEX_SLUGS = {"nifty-500": "NIFTY500"}  # Tapetide slug -> our index_name
MAX_PAGES = 10
NOT_FOUND = "stock not found"  # Tapetide's tool error for an identifier it does not know
ONE_DAY = dt.timedelta(days=1)


class OutOfCoverageError(RuntimeError):
    """The date is outside what the loaded membership history can answer."""


class Spell(BaseModel):
    index_name: str
    date_from: dt.date
    date_to: dt.date | None  # None: still a member


class Bracket(BaseModel):
    index_name: str
    date_from: dt.date
    date_to: dt.date
    reason: str


class ParsedMemberships(BaseModel):
    symbol: str
    spells: list[Spell] = Field(default_factory=list)
    brackets: list[Bracket] = Field(default_factory=list)
    coverage_starts: dict[str, dt.date] = Field(default_factory=dict)
    answerable_through: dt.date | None = None


def _date(value: Any) -> dt.date | None:
    return dt.date.fromisoformat(str(value)) if value else None


def parse_memberships(payload: dict[str, Any]) -> ParsedMemberships:
    """Spells and uncertain brackets for the indices in INDEX_SLUGS; other indices are ignored
    (their raw rows stay in the snapshot)."""
    meta = payload.get("meta") or {}
    record_start = _date(meta.get("coverage_from"))
    through = _date(meta.get("answerable_through"))
    out = ParsedMemberships(symbol=str(payload.get("symbol") or ""), answerable_through=through)

    def bracket(index_name: str, start: dt.date | None, end: dt.date | None, reason: str) -> None:
        if start is None or end is None:
            raise TapetideError(f"{out.symbol}: cannot bound a {reason} bracket ({start}, {end})")
        if start <= end:
            out.brackets.append(Bracket(index_name=index_name, date_from=start, date_to=end,
                                        reason=reason))

    for row in payload.get("data") or []:
        index_name = INDEX_SLUGS.get(row.get("index_slug"))
        if index_name is None:
            continue
        since, until = _date(row["member_since"]), _date(row["member_through"])
        absent_before = _date(row.get("last_absent_before"))
        absent_after = _date(row.get("first_absent_after"))
        current = bool(row.get("current"))
        if row.get("state"):
            start = absent_before + ONE_DAY if absent_before else since
            end = absent_after - ONE_DAY if absent_after else until
            bracket(index_name, start, end, f"state:{row['state']}")
            continue
        out.spells.append(Spell(index_name=index_name, date_from=since,
                                date_to=None if current else until))
        if row.get("joined_before_coverage"):
            # Its start is where the index's record starts, not when it joined.
            known = out.coverage_starts.get(index_name)
            out.coverage_starts[index_name] = min(known, since) if known else since
        else:
            start = absent_before + ONE_DAY if absent_before else record_start
            bracket(index_name, start, since - ONE_DAY, "join")
        if not current:
            end = absent_after - ONE_DAY if absent_after else through
            bracket(index_name, until + ONE_DAY, end, "exit")

    for item in meta.get("out_of_coverage_indices") or []:
        slug = item if isinstance(item, str) else (item.get("index_slug") or item.get("slug"))
        if (index_name := INDEX_SLUGS.get(slug)) is not None:
            bracket(index_name, record_start, through, "out_of_coverage")
    return out


def store_memberships(
    session: Session, isin: str, parsed: ParsedMemberships, *, now: dt.datetime | None = None
) -> None:
    """Replace this ISIN's Tapetide rows with `parsed` and widen/narrow coverage. The raw
    response stays in `snapshots`; these rows are derived from it, so replacing them is safe
    and makes a re-run idempotent."""
    indexes = list(INDEX_SLUGS.values())
    for model in (IndexMembership, MembershipBracket):
        session.execute(delete(model).where(
            model.isin == isin, model.source == SOURCE, model.index_name.in_(indexes)))
    if parsed.spells or parsed.brackets:
        ensure_security(session, isin, parsed.symbol or isin, source=SOURCE,
                        as_of=today_ist(now))
        session.flush()
    for s in parsed.spells:
        session.add(IndexMembership(index_name=s.index_name, isin=isin, date_from=s.date_from,
                                    date_to=s.date_to, source=SOURCE))
    for b in parsed.brackets:
        session.add(MembershipBracket(index_name=b.index_name, isin=isin, date_from=b.date_from,
                                      date_to=b.date_to, reason=b.reason, source=SOURCE))
    for index_name in indexes:
        cov = session.get(IndexCoverage, (index_name, SOURCE))
        if cov is None:
            cov = IndexCoverage(index_name=index_name, source=SOURCE)
            session.add(cov)
        start = parsed.coverage_starts.get(index_name)
        if start is not None:
            cov.coverage_from = min(cov.coverage_from, start) if cov.coverage_from else start
        if parsed.answerable_through is not None:
            cov.answerable_through = (min(cov.answerable_through, parsed.answerable_through)
                                      if cov.answerable_through else parsed.answerable_through)
    session.flush()


# ── members on a date ─────────────────────────────────────────────────────────


class IndexMembers(BaseModel):
    index_name: str
    date: dt.date
    members: frozenset[str]
    uncertain: frozenset[str]  # excluded: neither member nor non-member on this date


def members_on(
    session: Session, index_name: str, date: dt.date, *, source: str = SOURCE
) -> IndexMembers:
    cov = session.get(IndexCoverage, (index_name, source))
    if cov is None or cov.coverage_from is None or cov.answerable_through is None:
        raise OutOfCoverageError(f"no {source} membership history loaded for {index_name}")
    if not cov.coverage_from <= date <= cov.answerable_through:
        raise OutOfCoverageError(
            f"{index_name} {date}: {source} history covers {cov.coverage_from} to "
            f"{cov.answerable_through}"
        )

    def covering(model: Any) -> set[str]:
        return set(session.scalars(select(model.isin).where(
            model.index_name == index_name, model.source == source, model.date_from <= date,
            or_(model.date_to.is_(None), model.date_to >= date),
        )))

    uncertain = covering(MembershipBracket)
    return IndexMembers(index_name=index_name, date=date,
                        members=frozenset(covering(IndexMembership) - uncertain),
                        uncertain=frozenset(uncertain))


def history_members(session: Session, index_name: str, *, source: str = SOURCE) -> set[str]:
    """Every ISIN the history places in the index (or possibly in it) on any date: whose
    prices a point-in-time study needs."""
    found: set[str] = set()
    for model in (IndexMembership, MembershipBracket):
        found |= set(session.scalars(select(model.isin).where(
            model.index_name == index_name, model.source == source)))
    return found


# ── candidates and the run ────────────────────────────────────────────────────


def history_candidates(
    session: Session,
    ranks: dict[dt.date, dict[str, int]],
    *,
    max_rank: int,
    index_name: str = "NIFTY500",
) -> list[str]:
    """Today's members plus every ISIN ever ranked <= max_rank, one (the latest) ISIN per
    chain, sorted. A stock that left the index must have been large enough to be in it."""
    current = session.scalars(select(IndexMembership.isin).where(
        IndexMembership.index_name == index_name, IndexMembership.source == indices.SOURCE,
        IndexMembership.date_to.is_(None)))
    ranked = {isin for lst in ranks.values() for isin, r in lst.items() if r <= max_rank}
    latest = latest_isin(session)
    return sorted({latest(i) for i in {*current, *ranked}})


def latest_isin(session: Session) -> Callable[[str], str]:
    """Maps any ISIN to the latest ISIN of its chain (itself if it has no successor)."""
    links = session.execute(select(IsinLink.old_isin, IsinLink.new_isin))
    forward = {old: new for old, new in links}

    def latest(isin: str) -> str:
        seen = {isin}
        while isin in forward and forward[isin] not in seen:
            isin = forward[isin]
            seen.add(isin)
        return isin

    return latest


class CrossCheckRow(BaseModel):
    date: dt.date
    archived: int
    tapetide: int
    uncertain: int
    missing: set[str]  # in the archived list, not a Tapetide member (nor uncertain)
    extra: set[str]  # a Tapetide member, not in the archived list


def cross_check(
    session: Session, archived: dict[dt.date, set[str]], *, index_name: str = "NIFTY500"
) -> list[CrossCheckRow]:
    """Compare `members_on` with independent constituent lists (ISINs as published, on the
    date captured). Both sides are put on latest-ISIN terms first."""
    latest = latest_isin(session)
    rows = []
    for day, isins in sorted(archived.items()):
        listed = {latest(i) for i in isins}
        got = members_on(session, index_name, day)
        rows.append(CrossCheckRow(
            date=day, archived=len(listed), tapetide=len(got.members),
            uncertain=len(got.uncertain), missing=listed - got.members - got.uncertain,
            extra=set(got.members - listed),
        ))
    return rows


class HistoryRunResult(BaseModel):
    requested: int
    fetched: int = 0
    cached: int = 0
    calls: int = 0
    remaining: int = 0
    members_found: int = 0
    budget_stopped: bool = False
    quota_stopped: bool = False  # Tapetide refused (its quota, not ours): resume next run
    not_found: list[str] = Field(default_factory=list)  # unknown to Tapetide: status unknown
    errors: dict[str, str] = Field(default_factory=dict)


def _stored_page(session: Session, entity: str, since: dt.date) -> dict[str, Any] | None:
    row = session.scalar(select(Snapshot).where(
        Snapshot.source == SOURCE, Snapshot.endpoint == TOOL, Snapshot.entity == entity,
        Snapshot.as_of >= since,
    ).order_by(Snapshot.id.desc()).limit(1))
    return None if row is None else json.loads(row.payload_json)


def fetch_memberships(
    session: Session, isin: str, *, since: dt.date, now: dt.datetime | None = None, **kw: Any
) -> tuple[dict[str, Any], int]:
    """All pages for one ISIN, merged; reuses any page already fetched on or after `since`
    (so a run spread over several days never pays twice). Returns (payload, calls made)."""
    merged: dict[str, Any] | None = None
    calls, cursor = 0, None
    for _ in range(MAX_PAGES):
        entity = isin if cursor is None else f"{isin}|{cursor}"
        page = _stored_page(session, entity, since)
        if page is None:
            args: dict[str, Any] = {"symbol": isin} | ({"cursor": cursor} if cursor else {})
            page = call_tool(session, TOOL, args, entity=entity, now=now, **kw)
            calls += 1
        if merged is None:
            merged = page
        else:
            merged = merged | {"data": [*merged.get("data", []), *page.get("data", [])]}
        meta = page.get("meta") or {}
        cursor = meta.get("next_cursor")
        if not meta.get("has_more") or not cursor:
            assert merged is not None
            return merged, calls
    raise TapetideError(f"{TOOL} for {isin} still has more after {MAX_PAGES} pages")


def load_index_history(
    session: Session,
    isins: Iterable[str],
    *,
    since: dt.date,
    now: dt.datetime | None = None,
    progress: Callable[[str], None] = lambda _msg: None,
    **kw: Any,
) -> HistoryRunResult:
    """Fetch and store each ISIN's spells, committing after each so a run can stop at the
    budget and resume another day.
    Tapetide's own quota or rate-limit refusal stops it the same way (it is no answer about
    the stock, so it is never stored as not found).
    `since` is the run's first day: responses fetched on or
    after it are reused. A tool error for one stock is recorded and the run moves on; any
    other error (network, auth) stops it, so an outage cannot burn the budget stock by stock.
    A stock Tapetide does not know is stored as such and listed in `not_found`: its membership
    is unknown, not "never". The run is DEGRADED while any stock is missing or failed."""
    todo = list(isins)
    result = HistoryRunResult(requested=len(todo))
    with AuditContext(session, job=JOB, source=SOURCE, as_of=today_ist(now), now=now) as ctx:
        for n, isin in enumerate(todo):
            try:
                payload, calls = fetch_memberships(session, isin, since=since, now=now, **kw)
            except TapetideQuotaError as exc:
                result.quota_stopped, result.remaining = True, len(todo) - n
                ctx.note = f"Tapetide quota reached with {result.remaining} left"
                progress(f"{ctx.note}: {exc}")
                break
            except BudgetExceededError as exc:
                result.budget_stopped, result.remaining = True, len(todo) - n
                progress(f"stopped at the budget with {result.remaining} left: {exc}")
                break
            except TapetideError as exc:
                result.calls += 1
                if NOT_FOUND in str(exc).lower():
                    # Permanent: store it so no later day of the run pays for it again.
                    store_snapshot(session, source=SOURCE, endpoint=TOOL, entity=isin,
                                   as_of=today_ist(now), payload={"not_found": str(exc)[:300]},
                                   fetched_at=now)
                    result.not_found.append(isin)
                else:
                    result.errors[isin] = str(exc)[:300]
                session.commit()
                progress(f"{isin} {'NOT FOUND' if NOT_FOUND in str(exc).lower() else 'ERROR'}")
                continue
            result.calls += calls
            if calls:
                result.fetched += 1
            else:
                result.cached += 1
            if "not_found" in payload:
                result.not_found.append(isin)
                continue
            parsed = parse_memberships(payload)
            store_memberships(session, isin, parsed, now=now)
            if parsed.spells:
                result.members_found += 1
            session.commit()
            if calls:
                progress(f"{n + 1}/{len(todo)} {isin} {parsed.symbol}: {len(parsed.spells)} "
                         f"spells, {len(parsed.brackets)} brackets")
        ctx.rows_in = result.fetched + result.cached
        ctx.rows_written = result.members_found
        ctx.anomaly_count = len(result.errors)
        ctx.degraded = bool(result.errors) or result.budget_stopped or result.quota_stopped
    session.commit()
    return result
