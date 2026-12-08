"""T22: fundamentals, pledge, shareholding and lender metrics from Tapetide, filing-date lagged.

Every number lands in `fundamentals` with the date it became public (`available_from`), so a
factor for date D can read only rows with `filing_date <= D`. Without a filing date the SEBI
results deadline stands in (quarter end + 45 days, Q4 and annual + 60; cash flow from before it
was filed with the results, + 180) and the row is marked estimated: later than reality at
worst, never earlier. Raw responses stay in `snapshots` (via call_tool). A restatement filed
later is a new row; the original stays.
"""

from __future__ import annotations

import calendar
import datetime as dt
import functools
import re
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session, aliased

from equitypulse.audit import AuditContext
from equitypulse.calendar import today_ist
from equitypulse.db.models import ApiUsage, Fundamental, Security, Snapshot
from equitypulse.snapshots import store_snapshot
from equitypulse.sources import tapetide
from equitypulse.sources.tapetide import (
    ANNUAL_SECTIONS,
    FINANCIAL_SECTIONS,
    BudgetExceededError,
    TapetideError,
    TapetideQuotaError,
)

JOB = "fundamentals"
SOURCE = tapetide.SOURCE
HISTORY_FROM = dt.date(2015, 1, 1)  # the tools' history starts at FY2015
LENDER_FROM = dt.date(2021, 1, 1)  # NBFCs from 2021, banks from 2022
MAX_PAGES = 10
NOT_FOUND = "not found"
RESTATEMENT_CAVEAT = (
    "Restatement look-ahead: Tapetide gives each period's original available_from, but a "
    "figure may already include a later restatement. Every output using fundamentals states it."
)

# Order of the run and the plan: quarterly P&L first for every stock (Reported growth needs
# it), then the annual statements, lender metrics (lenders only), pledge, shareholding.
KINDS: tuple[str, ...] = (*FINANCIAL_SECTIONS, "lender", "pledge", "shareholding")
TOOLS = {**{s: "get_financials" for s in FINANCIAL_SECTIONS}, "lender": "get_lender_metrics",
         "pledge": "get_promoter_pledge", "shareholding": "get_shareholding"}

# The first pull (decided 2026-12-02, Starter plan): only what Growth, Quality and Valuation
# for non-financials need. Ratios, shareholding, pledge and lender metrics wait until those
# factors pass gate check 4.
CORE_KINDS: tuple[str, ...] = ("quarterly", "profit_loss", "balance_sheet", "cash_flow")
FINANCIAL_SECTOR = "Financial Services"


def core_universe(sectors: dict[str, str | None]) -> set[str]:
    """Every stock but Financial Services. A stock without a sector stays in: the 72 former
    members without one carried non-financial labels on the archived lists, or none."""
    return {isin for isin, sector in sectors.items() if sector != FINANCIAL_SECTOR}


# ── filing dates ──────────────────────────────────────────────────────────────


def estimated_filing_date(period_end: dt.date, statement: str) -> dt.date:
    """SEBI results deadlines: 45 days after a quarter, 60 after Q4 (March) or a full year."""
    annual = statement in ANNUAL_SECTIONS or period_end.month == 3
    return period_end + dt.timedelta(days=60 if annual else 45)


DEADLINES_PATH = Path("config/filing_deadlines.yaml")
REPORTED, DEADLINE, COVID_DEADLINE = "reported", "deadline", "covid_deadline"
ANNUAL_REPORT_DEADLINE = "annual_report_deadline"


class DeadlineExtension(BaseModel):
    period_end: dt.date
    deadline: dt.date
    circular: str


@functools.cache
def load_deadline_extensions(path: Path = DEADLINES_PATH) -> tuple[DeadlineExtension, ...]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return tuple(DeadlineExtension.model_validate(e) for e in raw.get("extensions") or [])


class CashFlowRule(BaseModel):
    first_period_end: dt.date
    annual_report_days: int
    circular: str


@functools.cache
def load_cash_flow_rule(path: Path = DEADLINES_PATH) -> CashFlowRule:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return CashFlowRule.model_validate(raw["cash_flow_with_results"])


def filing_deadline(period_end: dt.date, statement: str) -> tuple[dt.date, str]:
    """(date, rule) for a period with no reported filing date. SEBI's COVID extensions
    (config/filing_deadlines.yaml) apply to the financial statements, which Regulation 33
    governs; other filings keep the usual deadline. A cash flow statement from before SEBI
    required it with the results was public only in the annual report, so it waits for that."""
    if statement == "cash_flow":
        rule = load_cash_flow_rule()
        if period_end < rule.first_period_end:
            return (period_end + dt.timedelta(days=rule.annual_report_days),
                    ANNUAL_REPORT_DEADLINE)
    usual = estimated_filing_date(period_end, statement)
    if statement in FINANCIAL_SECTIONS:
        for ext in load_deadline_extensions():
            if ext.period_end == period_end and ext.deadline > usual:
                return ext.deadline, COVID_DEADLINE
    return usual, DEADLINE


def _month_end(year: int, month: int) -> dt.date:
    return dt.date(year, month, calendar.monthrange(year, month)[1])


_MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_abbr) if m}


def period_end_of(label: str) -> dt.date:
    """'2024-03-31', '2024-03', 'Mar 2024', 'Mar-24', 'FY2024' or 'FY24' (year to March)."""
    text = str(label).strip()
    try:
        return dt.date.fromisoformat(text)
    except ValueError:
        pass
    if m := re.fullmatch(r"(\d{4})-(\d{2})", text):
        return _month_end(int(m[1]), int(m[2]))
    if m := re.fullmatch(r"([A-Za-z]{3})[a-z]*[ -](\d{2}|\d{4})", text):
        month = _MONTHS.get(m[1].lower())
        if month:
            year = int(m[2]) + (2000 if len(m[2]) == 2 else 0)
            return _month_end(year, month)
    if m := re.fullmatch(r"FY ?(\d{2}|\d{4})", text, re.IGNORECASE):
        return dt.date(int(m[1]) + (2000 if len(m[1]) == 2 else 0), 3, 31)
    raise TapetideError(f"unreadable period label {label!r}")


def _date(value: Any) -> dt.date | None:
    if not value:
        return None
    try:
        return dt.date.fromisoformat(str(value)[:10])
    except ValueError as exc:
        raise TapetideError(f"unreadable available_from {value!r}") from exc


def _field(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(name).lower()).strip("_")[:64]


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if out == out else None  # NaN is no number


# ── parsing ───────────────────────────────────────────────────────────────────


class Row(BaseModel):
    period_end: dt.date
    statement: str
    field: str
    filing_date: dt.date
    filing_rule: str  # reported / deadline / covid_deadline / annual_report_deadline
    value: float

    @property
    def filing_date_estimated(self) -> bool:
        return self.filing_rule != REPORTED


def _row(period_end: dt.date, statement: str, field: str, value: float,
         available: dt.date | None, *, source_estimated: bool = False) -> Row:
    """A reported available_from always wins. A date the source flags as its own estimate
    counts as no date (the spec's rule, decided 2026-12-02), and so does an impossible one,
    before the period ended: the SEBI deadline (or its COVID extension) stands in."""
    if available is not None and available > period_end and not source_estimated:
        filing, rule = available, REPORTED
    else:
        filing, rule = filing_deadline(period_end, statement)
    return Row(period_end=period_end, statement=statement, field=field, value=value,
               filing_date=filing, filing_rule=rule)


def parse_financials(payload: dict[str, Any], section: str) -> list[Row]:
    """The recorded layout (live check 2026-12-02): `data` holds `periods` with parallel
    `available_from`, `available_from_estimated` and `basis` lists, and `metrics`
    {name: {unit, values}}, one value per period. Percent units become fractions (`_pct`
    dropped from the name). The basis is kept per period as `basis_consolidated` (1 or 0):
    some companies switch between consolidated and standalone, which breaks growth rates."""
    body = payload.get("data") or {}
    if not isinstance(body, dict):
        raise TapetideError(f"get_financials {section}: data is not an object")
    labels = body.get("periods") or []
    n = len(labels)
    ends = [period_end_of(label) for label in labels]

    def column(key: str, default: Any) -> list[Any]:
        values = body.get(key)
        if values is None:
            return [default] * n
        if not isinstance(values, list) or len(values) != n:
            raise TapetideError(f"get_financials {section}: {key} does not match the periods")
        return values

    available = [_date(v) for v in column("available_from", None)]
    estimated = [bool(v) for v in column("available_from_estimated", False)]
    basis = column("basis", None)
    rows: list[Row] = []

    def add(i: int, field: str, value: float) -> None:
        rows.append(_row(ends[i], section, field, value, available[i],
                         source_estimated=estimated[i]))

    for name, metric in (body.get("metrics") or {}).items():
        values = (metric or {}).get("values") or []
        if len(values) != n:
            raise TapetideError(f"get_financials {section}: {name} has {len(values)} values "
                                f"for {n} periods")
        percent = (metric or {}).get("unit") == "percent"
        field = _field(re.sub(r"_pct$", "", name) if percent else name)
        for i, raw in enumerate(values):
            value = _number(raw)
            if value is not None:
                add(i, field, value / 100 if percent else value)
    for i, b in enumerate(basis):
        if b in ("consolidated", "standalone"):
            add(i, "basis_consolidated", 1.0 if b == "consolidated" else 0.0)
    return rows


def _dated_records(records: Iterable[Any], statement: str, *, date_keys: tuple[str, ...],
                   skip: frozenset[str]) -> list[Row]:
    rows = []
    for rec in records:
        if not isinstance(rec, dict):
            continue
        label = next((rec[k] for k in date_keys if rec.get(k)), None)
        if label is None:
            raise TapetideError(f"{statement}: a record has no period ({sorted(rec)})")
        end = period_end_of(label)
        available = _date(rec.get("available_from"))
        for key, raw in rec.items():
            value = _number(raw)
            if key in skip or value is None:
                continue
            rows.append(_row(end, statement, _field(key), value, available))
    return rows


_PERIOD_KEYS = ("quarter_end", "period_end", "period", "quarter", "date")
_NOT_VALUES = frozenset(_PERIOD_KEYS) | {"available_from", "type"}


def parse_pledge(payload: dict[str, Any]) -> list[Row]:
    return _dated_records(payload.get("quarters") or [], "pledge", date_keys=_PERIOD_KEYS,
                          skip=_NOT_VALUES)


def parse_shareholding(payload: dict[str, Any]) -> list[Row]:
    records = [r for r in payload.get("data") or [] if (r.get("type") or "quarterly")
               == "quarterly"]
    return _dated_records(records, "shareholding", date_keys=_PERIOD_KEYS, skip=_NOT_VALUES)


def parse_lender(payload: dict[str, Any]) -> tuple[list[Row], int]:
    """Long rows (period_end, metric, value, basis, available_from, quality). A value Tapetide
    marks doubtful (`quality`) is skipped and counted, never stored."""
    rows, doubtful = [], 0
    for rec in payload.get("data") or []:
        value = _number(rec.get("value"))
        if value is None:
            continue
        if rec.get("quality"):
            doubtful += 1
            continue
        end = period_end_of(next(rec[k] for k in _PERIOD_KEYS if rec.get(k)))
        name = _field(rec["metric"])
        field = f"{rec['basis']}:{name}" if rec.get("basis") else name
        rows.append(_row(end, "lender", field, value, _date(rec.get("available_from"))))
    return rows, doubtful


# ── fetching one task ─────────────────────────────────────────────────────────


class Task(BaseModel):
    isin: str
    kind: str


def plan_tasks(isins: Iterable[str], *, lenders: frozenset[str],
               kinds: Iterable[str] = KINDS) -> list[Task]:
    """Endpoint by endpoint, stocks in ISIN order, lender metrics only for lenders."""
    chosen = [k for k in KINDS if k in set(kinds)]
    stocks = sorted(set(isins))
    return [Task(isin=i, kind=k) for k in chosen for i in stocks
            if k != "lender" or i in lenders]


def _first_entity(task: Task) -> str:
    """The snapshot entity of a task's first page (the wrappers' keys)."""
    if task.kind in FINANCIAL_SECTIONS:
        return f"{task.isin}:{task.kind}:from={HISTORY_FROM.isoformat()}"
    return {"lender": f"{task.isin}:{LENDER_FROM.isoformat()}",
            "pledge": f"{task.isin}:q60", "shareholding": f"{task.isin}:quarterly"}[task.kind]


def _fetch(session: Session, task: Task, **kw: Any) -> list[dict[str, Any]]:
    """Every page of one task (each page a budgeted call unless stored since the run began)."""
    isin, kind = task.isin, task.kind
    if kind == "pledge":
        return [tapetide.get_promoter_pledge(session, isin, **kw)]
    if kind == "shareholding":
        return [tapetide.get_shareholding(session, isin, **kw)]
    pages: list[dict[str, Any]] = []
    cursor: Any = None
    for _ in range(MAX_PAGES):
        if kind == "lender":
            page = tapetide.get_lender_metrics(session, isin, date_from=LENDER_FROM,
                                               cursor=cursor, **kw)
        else:
            page = tapetide.get_financials(session, isin, kind, date_from=HISTORY_FROM,
                                           date_to=cursor, **kw)
        pages.append(page)
        meta = page.get("meta") or {}
        if kind == "lender":
            nxt = meta.get("next_cursor") if meta.get("has_more") else None
        else:
            nxt = meta.get("next_to")  # recorded pages carry no has_more: next_to alone
        if not nxt or "not_found" in page:
            return pages
        cursor = nxt if kind == "lender" else _date(nxt)
    raise TapetideError(f"{TOOLS[kind]} {kind} for {isin} still has more after {MAX_PAGES} pages")


def _parse(task: Task, pages: list[dict[str, Any]]) -> tuple[list[Row], int]:
    rows: list[Row] = []
    doubtful = 0
    for page in pages:
        if task.kind in FINANCIAL_SECTIONS:
            rows += parse_financials(page, task.kind)
        elif task.kind == "pledge":
            rows += parse_pledge(page)
        elif task.kind == "shareholding":
            rows += parse_shareholding(page)
        else:
            got, bad = parse_lender(page)
            rows, doubtful = rows + got, doubtful + bad
    return rows, doubtful


def _write(session: Session, isin: str, rows: list[Row], now: dt.datetime | None) -> tuple[int,
                                                                                         int]:
    """Insert rows not yet stored. The same key with another value keeps the original (counted
    as a conflict): a correction must arrive with a later filing date to count."""
    written = conflicts = 0
    seen: set[tuple[Any, ...]] = set()
    for r in rows:
        key = (isin, r.period_end, r.statement, r.field, r.filing_date)
        if key in seen:
            continue
        seen.add(key)
        old = session.get(Fundamental, key)
        if old is not None:
            conflicts += int(abs(old.value - r.value) > 1e-9 * max(1.0, abs(old.value)))
            continue
        extra = {"fetched_at": now} if now is not None else {}
        session.add(Fundamental(isin=isin, period_end=r.period_end, statement=r.statement,
                                field=r.field, filing_date=r.filing_date,
                                filing_date_estimated=r.filing_date_estimated,
                                filing_rule=r.filing_rule, value=r.value,
                                source=SOURCE, **extra))
        written += 1
    return written, conflicts


class RecomputeResult(BaseModel):
    checked: int = 0  # stored values without a reported date
    moved: int = 0
    dropped: int = 0


def recompute_filing_dates(session: Session) -> RecomputeResult:
    """Bring every stored estimated date under the current rules, without a fetch.

    filing_date is part of the key, so after a rule change a plain reload would add a second
    row and leave the old, possibly too early, one visible. A stale row moves to its new date,
    or goes if that key is already stored. Reported dates are never touched."""
    result = RecomputeResult()
    groups = session.execute(
        select(Fundamental.period_end, Fundamental.statement, Fundamental.filing_date,
               Fundamental.filing_rule, func.count())
        .where(Fundamental.source == SOURCE, Fundamental.filing_rule != REPORTED)
        .group_by(Fundamental.period_end, Fundamental.statement, Fundamental.filing_date,
                  Fundamental.filing_rule)).all()
    for period_end, statement, filing, rule, count in groups:
        result.checked += count
        new_filing, new_rule = filing_deadline(period_end, statement)
        if (filing, rule) == (new_filing, new_rule):
            continue
        stale = (Fundamental.source == SOURCE, Fundamental.period_end == period_end,
                 Fundamental.statement == statement, Fundamental.filing_date == filing,
                 Fundamental.filing_rule == rule)
        dropped = 0
        if filing != new_filing:
            other = aliased(Fundamental)
            taken = select(other.isin).where(
                other.isin == Fundamental.isin, other.period_end == period_end,
                other.statement == statement, other.field == Fundamental.field,
                other.filing_date == new_filing).exists()
            dropped = session.execute(delete(Fundamental).where(*stale, taken).execution_options(
                synchronize_session=False)).rowcount  # type: ignore[attr-defined]
        session.execute(update(Fundamental).where(*stale).values(
            filing_date=new_filing, filing_rule=new_rule, filing_date_estimated=True,
        ).execution_options(synchronize_session=False))
        result.dropped += dropped
        result.moved += count - dropped
    session.expire_all()
    return result


# ── the run ───────────────────────────────────────────────────────────────────


class FundamentalsRunResult(BaseModel):
    tasks: int
    fetched: int = 0
    reused: int = 0
    calls: int = 0
    rows_written: int = 0
    estimated_dates: int = 0
    rules: dict[str, int] = Field(default_factory=dict)  # rows read, by filing rule
    conflicts: int = 0
    doubtful: int = 0
    remaining: int = 0
    budget_stopped: bool = False
    quota_stopped: bool = False
    not_found: list[str] = Field(default_factory=list)
    errors: dict[str, str] = Field(default_factory=dict)


def _calls_so_far(session: Session) -> int:
    return int(session.scalar(select(func.coalesce(func.sum(ApiUsage.calls), 0)).where(
        ApiUsage.source == SOURCE)) or 0)


def load_fundamentals(
    session: Session,
    isins: Iterable[str],
    *,
    since: dt.date,
    lenders: frozenset[str] = frozenset(),
    kinds: Iterable[str] = KINDS,
    now: dt.datetime | None = None,
    progress: Callable[[str], None] = lambda _msg: None,
    **kw: Any,
) -> FundamentalsRunResult:
    """Run the plan, committing after each task so a run can stop at the budget (ours or
    Tapetide's quota) and resume another day. `since` is the run's first day: any page stored
    on or after it is reused, so re-running is free and writes nothing new. A tool error for one
    stock is recorded and the run moves on; "not found" is stored once and never retried."""
    tasks = plan_tasks(isins, lenders=lenders, kinds=kinds)
    result = FundamentalsRunResult(tasks=len(tasks))
    known = set(session.scalars(select(Security.isin)))
    with AuditContext(session, job=JOB, source=SOURCE, as_of=today_ist(now), now=now) as ctx:
        ctx.note = RESTATEMENT_CAVEAT
        recompute_filing_dates(session)
        session.commit()
        for n, task in enumerate(tasks):
            key = f"{task.isin} {task.kind}"
            if task.isin not in known:
                result.errors[key] = "no securities row"
                continue
            before = _calls_so_far(session)
            try:
                pages = _fetch(session, task, now=now, reuse_since=since, **kw)
            except TapetideQuotaError as exc:
                result.quota_stopped, result.remaining = True, len(tasks) - n
                ctx.note = (f"Tapetide quota reached with {result.remaining} tasks left. "
                            f"{RESTATEMENT_CAVEAT}")
                progress(f"Tapetide quota reached with {result.remaining} left: {exc}")
                break
            except BudgetExceededError as exc:
                result.budget_stopped, result.remaining = True, len(tasks) - n
                progress(f"stopped at the budget with {result.remaining} left: {exc}")
                break
            except TapetideError as exc:
                result.calls += _calls_so_far(session) - before
                if NOT_FOUND in str(exc).lower():
                    store_snapshot(session, source=SOURCE, endpoint=TOOLS[task.kind],
                                   entity=_first_entity(task), as_of=today_ist(now),
                                   payload={"not_found": str(exc)[:300]}, fetched_at=now)
                    result.not_found.append(task.isin)
                else:
                    result.errors[key] = str(exc)[:300]
                session.commit()
                continue
            calls = _calls_so_far(session) - before
            result.calls += calls
            if calls:
                result.fetched += 1
            else:
                result.reused += 1
            if any("not_found" in p for p in pages):
                result.not_found.append(task.isin)
                continue
            try:
                rows, doubtful = _parse(task, pages)
            except TapetideError as exc:
                result.errors[key] = str(exc)[:300]
                session.commit()
                continue
            written, conflicts = _write(session, task.isin, rows, now)
            session.commit()
            result.rows_written += written
            result.conflicts += conflicts
            result.doubtful += doubtful
            result.estimated_dates += sum(r.filing_date_estimated for r in rows)
            for r in rows:
                result.rules[r.filing_rule] = result.rules.get(r.filing_rule, 0) + 1
            if calls:
                progress(f"{n + 1}/{len(tasks)} {key}: {len(rows)} values, {written} new")
        result.not_found = sorted(set(result.not_found))
        ctx.rows_in = result.fetched + result.reused
        ctx.rows_written = result.rows_written
        ctx.anomaly_count = len(result.errors) + result.conflicts + result.doubtful
        ctx.degraded = bool(result.errors) or result.budget_stopped or result.quota_stopped
    session.commit()
    return result


def fundamental_on(
    session: Session, isin: str, statement: str, field: str, day: dt.date,
    *, period_end: dt.date | None = None,
) -> tuple[dt.date, float] | None:
    """(period_end, value) of the latest period public on `day` (or of `period_end`), as known
    on `day`: its latest filing with filing_date <= day. Nothing filed later is visible."""
    query = select(Fundamental.period_end, Fundamental.value).where(
        Fundamental.isin == isin, Fundamental.statement == statement, Fundamental.field == field,
        Fundamental.filing_date <= day,
    )
    if period_end is not None:
        query = query.where(Fundamental.period_end == period_end)
    row = session.execute(query.order_by(
        Fundamental.period_end.desc(), Fundamental.filing_date.desc()).limit(1)).first()
    return None if row is None else (row[0], row[1])


# ── the call plan ─────────────────────────────────────────────────────────────

# Pages per task, before the live checks: 60 periods per page cover FY2015 on (about 47
# quarters, 12 years); lender metrics are long rows (metric x quarter x basis), so 2 assumed.
PAGES = {**{s: 1 for s in FINANCIAL_SECTIONS}, "lender": 2, "pledge": 1, "shareholding": 1}
PLANS = {"Starter": (400, 5000), "Pro": (1200, 20000)}  # (per day, per rolling 30 days)


def days_needed(calls: int, *, daily: int, monthly: int | None, start: dt.date,
                used: dict[dt.date, int] | None = None) -> int:
    """Days from `start` until `calls` more calls fit under the daily budget and the monthly
    budget counted over a rolling 30 days (the guard's rule), given calls already `used`."""
    spent = dict(used or {})
    day, n = start, 0
    while calls > 0:
        n += 1
        room = daily - spent.get(day, 0)
        if monthly is not None:
            window = sum(v for d, v in spent.items()
                         if day - dt.timedelta(days=tapetide.MONTHLY_WINDOW_DAYS - 1) <= d <= day)
            room = min(room, monthly - window)
        take = max(0, min(room, calls))
        spent[day] = spent.get(day, 0) + take
        calls -= take
        day += dt.timedelta(days=1)
        if n > 3650:
            raise ValueError("plan never finishes: a budget is zero")
    return n


class CallPlan(BaseModel):
    stocks: int
    lenders: int
    tasks: int
    calls: dict[str, int]
    total: int
    days: dict[str, int]
    order: list[str]


def plan_calls(
    isins: Iterable[str],
    *,
    lenders: frozenset[str],
    start: dt.date,
    used: dict[dt.date, int] | None = None,
    session: Session | None = None,
    since: dt.date | None = None,
    kinds: Iterable[str] = KINDS,
) -> CallPlan:
    """Calls per endpoint and days needed on each plan. With a session and the run's `since`,
    tasks whose first page is already stored are left out (resume-safe)."""
    stocks = sorted(set(isins))
    order = [k for k in KINDS if k in set(kinds)]
    tasks = plan_tasks(stocks, lenders=lenders, kinds=order)
    if session is not None and since is not None:
        stored = {(e, t) for e, t in session.execute(select(Snapshot.entity, Snapshot.endpoint)
                  .where(Snapshot.source == SOURCE, Snapshot.as_of >= since))}
        tasks = [t for t in tasks if (_first_entity(t), TOOLS[t.kind]) not in stored]
    calls = {k: 0 for k in order}
    for t in tasks:
        calls[t.kind] += PAGES[t.kind]
    total = sum(calls.values())
    days = {name: days_needed(total, daily=d, monthly=m, start=start, used=used)
            for name, (d, m) in PLANS.items()}
    return CallPlan(stocks=len(stocks), lenders=len(lenders & set(stocks)), tasks=len(tasks),
                    calls=calls, total=total, days=days, order=order)
