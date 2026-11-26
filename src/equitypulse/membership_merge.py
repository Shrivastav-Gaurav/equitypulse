"""Point-in-time Nifty 500: archived official lists first, Tapetide spells between them.

The rule is in docs/phase1a_spec.md, "Point-in-time membership rule". In short: on a list date
the list is the truth; between two lists Tapetide's exact dates are used only for a stock whose
Tapetide status matches both lists, because a Tapetide history that disagrees with an official
list on its ends cannot be trusted in its middle. Otherwise a stock that is on one list only is
assumed to have moved at the nearest semi-annual reconstitution.

Tapetide's history has holes for some delisted stocks (RELCAPITAL is on the Feb 2019 list and
unknown to Tapetide); this rule is what keeps such a stock in the universe.
"""

import bisect
import datetime as dt
import json
import uuid
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from equitypulse.audit import AuditContext
from equitypulse.calendar import today_ist
from equitypulse.db.models import (
    DataAudit,
    IndexCoverage,
    IndexMembership,
    MembershipBracket,
    Security,
    Snapshot,
)
from equitypulse.index_history import INDEX_SLUGS, TOOL, latest_isin
from equitypulse.master import ensure_security
from equitypulse.sources.indices import WAYBACK_SOURCE
from equitypulse.sources.tapetide import SOURCE as TAPETIDE

MERGED = "PIT_MERGED"
JOB = "membership_merge"
DISAGREEMENT_JOB = "membership_disagreement"
INDEX = "NIFTY500"

Status = Literal["member", "non", "uncertain", "unknown"]
Interval = tuple[dt.date, dt.date | None]


def _covers(intervals: Iterable[Interval], day: dt.date) -> bool:
    return any(a <= day and (b is None or day <= b) for a, b in intervals)


class TapetideStatus:
    """Tapetide's view of one stock on one date. `unknown` means Tapetide cannot say: the stock
    was never fetched, Tapetide does not know it, or the date is outside its coverage."""

    def __init__(
        self,
        *,
        spells: Mapping[str, list[Interval]],
        brackets: Mapping[str, list[Interval]],
        known: set[str],
        covers: tuple[dt.date, dt.date] | None,
    ) -> None:
        self.spells, self.brackets, self.known, self.covers = spells, brackets, known, covers

    @classmethod
    def from_session(cls, session: Session, index_name: str = INDEX) -> "TapetideStatus":
        spells: dict[str, list[Interval]] = defaultdict(list)
        brackets: dict[str, list[Interval]] = defaultdict(list)
        for isin, a, b in session.execute(select(
                IndexMembership.isin, IndexMembership.date_from, IndexMembership.date_to).where(
                IndexMembership.index_name == index_name, IndexMembership.source == TAPETIDE)):
            spells[isin].append((a, b))
        for isin, a, b in session.execute(select(
                MembershipBracket.isin, MembershipBracket.date_from,
                MembershipBracket.date_to).where(
                MembershipBracket.index_name == index_name,
                MembershipBracket.source == TAPETIDE)):
            brackets[isin].append((a, b))
        # Known: rows stored, or a complete response with nothing for this index (a definite
        # non-member). A response that has spells but no stored rows was not processed yet,
        # and a stock Tapetide does not know stays unknown.
        known: set[str] = set(spells) | set(brackets)
        slugs = {s for s, name in INDEX_SLUGS.items() if name == index_name}
        for entity, raw in session.execute(select(Snapshot.entity, Snapshot.payload_json).where(
                Snapshot.source == TAPETIDE, Snapshot.endpoint == TOOL)):
            payload = json.loads(raw)
            if "|" in entity or "not_found" in payload or (payload.get("meta") or {}).get(
                    "has_more"):
                continue
            if not any(r.get("index_slug") in slugs for r in payload.get("data") or []):
                known.add(entity)
        cov = session.get(IndexCoverage, (index_name, TAPETIDE))
        covers = (cov.coverage_from, cov.answerable_through) if (
            cov and cov.coverage_from and cov.answerable_through) else None
        return cls(spells=dict(spells), brackets=dict(brackets), known=known, covers=covers)

    def __call__(self, isin: str, day: dt.date) -> Status:
        if self.covers is None or not self.covers[0] <= day <= self.covers[1]:
            return "unknown"
        if _covers(self.brackets.get(isin, ()), day):
            return "uncertain"
        if _covers(self.spells.get(isin, ()), day):
            return "member"
        return "non" if isin in self.known else "unknown"

    def members(self, day: dt.date) -> set[str]:
        return {i for i in self.spells if self(i, day) == "member"}

    def isins(self) -> set[str]:
        return set(self.spells) | set(self.brackets)


def reconstitution_dates(trading_days: Iterable[dt.date]) -> list[dt.date]:
    """The semi-annual reviews take effect on the last trading day of March and September."""
    last: dict[tuple[int, int], dt.date] = {}
    for d in trading_days:
        if d.month in (3, 9):
            last[(d.year, d.month)] = max(d, last.get((d.year, d.month), d))
    return sorted(last.values())


class Run(BaseModel):
    date_from: dt.date
    date_to: dt.date
    status: Literal["member", "uncertain"]


class Disagreement(BaseModel):
    date: dt.date
    isin: str
    kind: Literal["listed_not_tapetide", "tapetide_not_listed"]
    tapetide: Status


class MergeOutcome(BaseModel):
    runs: dict[str, list[Run]] = Field(default_factory=dict)
    disagreements: list[Disagreement] = Field(default_factory=list)


def _agrees(listed: bool, t: Status) -> bool:
    return t == "uncertain" or (t != "unknown" and (t == "member") == listed)


def _disagreements(lists: Mapping[dt.date, frozenset[str]], tap: TapetideStatus
                   ) -> list[Disagreement]:
    out = []
    for day, listed in sorted(lists.items()):
        for isin in sorted(listed):
            if (t := tap(isin, day)) in ("non", "unknown"):
                out.append(Disagreement(date=day, isin=isin, kind="listed_not_tapetide",
                                        tapetide=t))
        for isin in sorted(tap.members(day) - listed):
            out.append(Disagreement(date=day, isin=isin, kind="tapetide_not_listed",
                                    tapetide="member"))
    return out


def merge(
    lists: Mapping[dt.date, frozenset[str]],
    tap: TapetideStatus,
    days: Iterable[dt.date],
    reconstitutions: Sequence[dt.date],
) -> MergeOutcome:
    """Member and uncertain runs per ISIN over `days` (trading days) plus the list dates,
    clipped to the first and last list date."""
    dates = sorted(lists)
    first, last = dates[0], dates[-1]
    seq = sorted({d for d in days if first <= d <= last} | set(dates))
    recon = sorted(reconstitutions)

    def next_recon(d: dt.date) -> dt.date:
        i = bisect.bisect_right(recon, d)
        return recon[i] if i < len(recon) else dt.date.max

    def last_recon(d: dt.date) -> dt.date:
        i = bisect.bisect_right(recon, d)
        return recon[i - 1] if i else dt.date.min

    def status(isin: str, d: dt.date) -> str:
        if d in lists:
            return "member" if isin in lists[d] else "non"
        k = bisect.bisect_right(dates, d) - 1
        l1, l2 = dates[k], dates[k + 1]
        on1, on2 = isin in lists[l1], isin in lists[l2]
        t1, t2 = tap(isin, l1), tap(isin, l2)
        if _agrees(on1, t1) and _agrees(on2, t2):
            t = tap(isin, d)
            return "uncertain" if t == "unknown" else t
        if on1 and on2:
            proven_exit = (t1 == "member" or t2 == "member") and tap(isin, d) == "non"
            return "non" if proven_exit else "member"
        if on1:
            return "member" if d < next_recon(l1) else "non"
        if on2:
            return "member" if d >= last_recon(l2) else "non"
        return "non"

    out = MergeOutcome(disagreements=_disagreements(lists, tap))
    for isin in sorted(set().union(*lists.values()) | tap.isins()):
        runs: list[Run] = []
        for d in seq:
            s = status(isin, d)
            if s not in ("member", "uncertain"):
                continue
            if runs and runs[-1].status == s and _next(seq, runs[-1].date_to) == d:
                runs[-1].date_to = d
            else:
                runs.append(Run(date_from=d, date_to=d, status=s))  # type: ignore[arg-type]
        if runs:
            out.runs[isin] = runs
    return out


def _next(seq: list[dt.date], d: dt.date) -> dt.date | None:
    i = bisect.bisect_right(seq, d)
    return seq[i] if i < len(seq) else None


class ListAgreement(BaseModel):
    date: dt.date
    listed: int
    tapetide: int  # Tapetide members on the date
    uncertain: int  # listed, Tapetide uncertain
    both: int
    overlap: float  # both / listed
    missing: list[tuple[str, Status]]  # listed; Tapetide non-member or unknown
    extra: list[str]  # Tapetide members not listed


def agreement(lists: Mapping[dt.date, frozenset[str]], tap: TapetideStatus
              ) -> list[ListAgreement]:
    rows = []
    for day, listed in sorted(lists.items()):
        members = tap.members(day)
        both = listed & members
        missing = [(i, t) for i in sorted(listed) if (t := tap(i, day)) in ("non", "unknown")]
        rows.append(ListAgreement(
            date=day, listed=len(listed), tapetide=len(members),
            uncertain=sum(tap(i, day) == "uncertain" for i in listed), both=len(both),
            overlap=len(both) / len(listed) if listed else 0.0, missing=missing,
            extra=sorted(members - listed)))
    return rows


def latest_lists(session: Session, symbols: Mapping[dt.date, Mapping[str, str]]
                 ) -> tuple[dict[dt.date, frozenset[str]], dict[str, str]]:
    """Archived lists on latest-ISIN terms, and a symbol for each latest ISIN."""
    latest = latest_isin(session)
    lists = {d: frozenset(latest(i) for i in m) for d, m in symbols.items()}
    names = {latest(i): s for _d, m in sorted(symbols.items()) for i, s in m.items()}
    return lists, names


class MergeResult(BaseModel):
    members: int = 0  # ISINs with a member run
    spells: int = 0
    uncertain_runs: int = 0
    disagreements: list[Disagreement] = Field(default_factory=list)
    agreement: list[ListAgreement] = Field(default_factory=list)


def build_merged(
    session: Session,
    symbols: Mapping[dt.date, Mapping[str, str]],
    days: Iterable[dt.date],
    reconstitutions: Sequence[dt.date],
    *,
    now: dt.datetime | None = None,
) -> MergeResult:
    """Rebuild the PIT_MERGED history from the archived lists ({date: {ISIN: symbol}}) and the
    stored Tapetide spells. The rows are derived, so replacing them makes a re-run idempotent.
    Each list-date disagreement gets its own data_audit row. Does not commit."""
    lists, names = latest_lists(session, symbols)
    tap = TapetideStatus.from_session(session, INDEX)
    outcome = merge(lists, tap, days, reconstitutions)
    result = MergeResult(disagreements=outcome.disagreements, agreement=agreement(lists, tap))
    stamp = now or dt.datetime.now(tz=dt.UTC)
    with AuditContext(session, job=JOB, source=MERGED, as_of=today_ist(now), now=now) as ctx:
        for model in (IndexMembership, MembershipBracket):
            session.execute(delete(model).where(model.index_name == INDEX,
                                                model.source == MERGED))
        for isin in outcome.runs:
            if session.get(Security, isin) is None:
                ensure_security(session, isin, names.get(isin, isin), source=WAYBACK_SOURCE,
                                as_of=min(lists))
        session.flush()
        for isin, runs in outcome.runs.items():
            for r in runs:
                if r.status == "member":
                    session.add(IndexMembership(index_name=INDEX, isin=isin,
                                                date_from=r.date_from, date_to=r.date_to,
                                                source=MERGED))
                    result.spells += 1
                else:
                    session.add(MembershipBracket(index_name=INDEX, isin=isin,
                                                  date_from=r.date_from, date_to=r.date_to,
                                                  reason="uncertain", source=MERGED))
                    result.uncertain_runs += 1
            result.members += any(r.status == "member" for r in runs)
        cov = session.get(IndexCoverage, (INDEX, MERGED))
        if cov is None:
            cov = IndexCoverage(index_name=INDEX, source=MERGED)
            session.add(cov)
        cov.coverage_from, cov.answerable_through = min(lists), max(lists)
        for x in outcome.disagreements:
            symbol = names.get(x.isin) or (s.symbol if (s := session.get(Security, x.isin))
                                           else x.isin)
            what = ("on the archived list; Tapetide " + x.tapetide
                    if x.kind == "listed_not_tapetide" else "Tapetide member; not on the list")
            session.add(DataAudit(
                run_id=str(uuid.uuid4()), job=DISAGREEMENT_JOB, source=WAYBACK_SOURCE,
                as_of=x.date, started_at=stamp, finished_at=stamp, status="DEGRADED",
                anomaly_count=1,
                error=f"{symbol} {x.isin} {x.kind}: {what} (merge run {ctx.run_id})"))
        ctx.rows_written = result.spells + result.uncertain_runs
        ctx.anomaly_count = len(outcome.disagreements)
        ctx.degraded = bool(outcome.disagreements)
    session.flush()
    return result
