"""`ep` command-line entry point."""

import datetime as dt
from typing import Any

import typer

from equitypulse import __version__

app = typer.Typer(
    name="ep",
    help="EquityPulse: personal Indian-equity trade planner.",
    no_args_is_help=True,
    add_completion=False,
)


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"equitypulse {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: bool = typer.Option(
        False,
        "--version",
        "-V",
        help="Show the version and exit.",
        callback=_version_callback,
        is_eager=True,
    ),
) -> None:
    """EquityPulse: personal Indian-equity trade planner."""


HISTORY_UNIVERSE = "NIFTY500_HISTORY"


@app.command()
def backfill(
    from_date: dt.date = typer.Option(  # noqa: B008
        ..., "--from", formats=["%Y-%m-%d"], help="Start date (inclusive)"
    ),
    to_date: dt.date = typer.Option(  # noqa: B008
        ..., "--to", formats=["%Y-%m-%d"], help="End date (inclusive)"
    ),
    universe: str = typer.Option(  # noqa: B008
        None, "--universe",
        help=f"Only load current members of this index, e.g. NIFTY500; {HISTORY_UNIVERSE}: "
        "every ISIN with a Nifty 500 spell in the T19 history",
    ),
    refresh: bool = typer.Option(
        False, "--refresh", help="Re-download dates already loaded (upsert; unchanged rows skip)"
    ),
) -> None:
    """Download and store daily bhavcopy for a date range.

    Skips non-trading days and dates already loaded; never uses the Tapetide fallback;
    stops if NSE refuses three dates in a row. One audit run is written per date.
    Run the calendar, equity master and (for --universe) index membership first.
    """
    from equitypulse.calendar import NseCalendar
    from equitypulse.config import get_settings
    from equitypulse.db.session import session_factory
    from equitypulse.index_load import open_members
    from equitypulse.isin_links import ChainUniverse
    from equitypulse.jobs.backfill import run_backfill

    delay = get_settings().nse_request_delay_seconds

    with session_factory()() as session:
        try:
            cal = NseCalendar.from_session(session)
        except Exception:
            typer.echo("Calendar not loaded: refresh the trading calendar first.", err=True)
            raise typer.Exit(1) from None

        members = None
        if universe == HISTORY_UNIVERSE:
            from equitypulse.index_history import history_members
            from equitypulse.membership_merge import MERGED

            # Every past and present member: Tapetide's spells and the merged history (which
            # adds listed stocks Tapetide does not know, such as RELCAPITAL).
            members = (history_members(session, "NIFTY500")
                       | history_members(session, "NIFTY500", source=MERGED))
        elif universe:
            members = open_members(session, universe)
        if universe:
            if not members:
                typer.echo(f"No members loaded for index {universe}.", err=True)
                raise typer.Exit(1)
            typer.echo(f"Universe {universe}: {len(members)} ISINs (following ISIN changes)")
            members = ChainUniverse.following_chains(session, members)

        result = run_backfill(
            session, cal, from_date, to_date, universe=members, delay_seconds=delay,
            refresh=refresh, progress=lambda msg: typer.echo(f"  {msg}"),
        )

    typer.echo(
        f"Backfill: loaded {result.loaded} dates ({result.rows_written} rows), "
        f"already loaded {result.already_loaded}, failed {len(result.failed)}, "
        f"ISIN changes linked {result.isin_links_added}, "
        f"calendar mismatches {len(result.calendar_mismatches)}"
    )
    for d in result.calendar_mismatches:
        typer.echo(f"  calendar mismatch {d} (see data_audit job calendar_check)", err=True)
    if result.blocked:
        typer.echo("STOPPED: NSE refused repeated downloads; it may be blocking us.", err=True)
        raise typer.Exit(2)
    if result.failed or result.calendar_mismatches:
        raise typer.Exit(1)


@app.command()
def nightly(
    date: dt.date = typer.Option(  # noqa: B008
        None, "--date", formats=["%Y-%m-%d"], help="Market date to run for (default: today IST)"
    ),
) -> None:
    """Run nightly ingest: calendar check → master → bhavcopy → surveillance."""
    from equitypulse.db.session import session_factory
    from equitypulse.jobs.nightly import run_nightly

    with session_factory()() as session:
        result = run_nightly(session, date=date)
        session.commit()

    if result.skipped:
        typer.echo(f"Skipped {result.date}: not a trading day.")
        return
    typer.echo(f"Nightly {result.date}: master +{result.master_rows}, "
               f"prices +{result.bhavcopy_rows}, surveillance +{result.surveillance_rows}"
               + (" [DEGRADED]" if result.degraded else ""))


@app.command("symbol-changes")
def symbol_changes() -> None:
    """Load NSE's symbol-change list into symbol_history, then re-run ISIN link detection."""
    from equitypulse.audit import AuditContext
    from equitypulse.calendar import today_ist
    from equitypulse.db.session import session_factory
    from equitypulse.isin_links import detect_links
    from equitypulse.sources.nse_actions import SOURCE_SYMBOLS
    from equitypulse.symbol_changes import load_symbol_changes

    with session_factory()() as session:
        with AuditContext(
            session, job="symbol_changes", source=SOURCE_SYMBOLS, as_of=today_ist()
        ) as ctx:
            result = load_symbol_changes(session)
            links = detect_links(session)
            ctx.rows_in = result.changes_in_file
            ctx.rows_written = result.inserted + links
        session.commit()
    typer.echo(
        f"Symbol changes: {result.changes_in_file} in file, {result.inserted} history rows "
        f"added, {result.already_present} already present; ISIN links added {links}"
    )


@app.command("corporate-actions")
def corporate_actions(
    from_date: dt.date = typer.Option(  # noqa: B008
        ..., "--from", formats=["%Y-%m-%d"], help="First ex-date (inclusive)"
    ),
    to_date: dt.date = typer.Option(  # noqa: B008
        ..., "--to", formats=["%Y-%m-%d"], help="Last ex-date (inclusive)"
    ),
) -> None:
    """Load NSE split/bonus/rights/demerger actions for securities we hold prices for."""
    from equitypulse.audit import AuditContext
    from equitypulse.corporate_actions_nse import load_nse_corporate_actions
    from equitypulse.db.session import session_factory
    from equitypulse.sources.nse_actions import SOURCE_ACTIONS

    with session_factory()() as session:
        with AuditContext(
            session, job="corporate_actions", source=SOURCE_ACTIONS, as_of=to_date
        ) as ctx:
            result = load_nse_corporate_actions(session, from_date, to_date)
            ctx.rows_in = result.rows_in
            ctx.rows_written = result.inserted
            ctx.anomaly_count = result.unparsed
            ctx.degraded = result.unparsed > 0
        session.commit()
    typer.echo(
        f"Corporate actions {from_date}..{to_date}: {result.rows_in} rows, {result.inserted} "
        f"stored, {result.already_present} already present, {result.not_in_universe} outside "
        f"our securities, {result.skipped_kinds} dividends/other skipped, {result.unparsed} "
        "unparsed split/bonus mentions (stored as OTHER, no factor)"
    )


@app.command("corporate-actions-reload")
def corporate_actions_reload() -> None:
    """Re-read the stored NSE corporate-actions snapshots (no network) and add actions missing
    from corporate_actions, never a second copy on another ISIN of the same issuer."""
    from equitypulse.audit import AuditContext
    from equitypulse.calendar import today_ist
    from equitypulse.corporate_actions_nse import load_from_snapshots
    from equitypulse.db.session import session_factory
    from equitypulse.sources.nse_actions import SOURCE_ACTIONS

    with session_factory()() as session:
        with AuditContext(session, job="corporate_actions", source=SOURCE_ACTIONS,
                          as_of=today_ist()) as ctx:
            result = load_from_snapshots(session)
            ctx.rows_in = result.rows_in
            ctx.rows_written = result.inserted
        session.commit()
    typer.echo(f"Corporate actions from stored snapshots: {result.rows_in} records, "
               f"{result.inserted} added, {result.already_present} already stored on the issuer, "
               f"{result.not_in_universe} outside our securities")


@app.command("dividends")
def dividends() -> None:
    """Load cash dividends from the stored NSE corporate-actions snapshots (no network), for
    total-return forward returns. Idempotent."""
    from equitypulse.audit import AuditContext
    from equitypulse.calendar import today_ist
    from equitypulse.db.session import session_factory
    from equitypulse.dividends import load_dividends
    from equitypulse.sources.nse_actions import SOURCE_ACTIONS

    with session_factory()() as session:
        with AuditContext(session, job="dividends", source=SOURCE_ACTIONS,
                          as_of=today_ist()) as ctx:
            result = load_dividends(session)
            ctx.rows_in = result.records
            ctx.rows_written = result.inserted
            ctx.anomaly_count = result.unparsed
        session.commit()
    typer.echo(
        f"Dividends: {result.records} records with an amount, {result.inserted} stored, "
        f"{result.already_present} already present, {result.corrected} amounts corrected, "
        f"{result.not_in_universe} outside our "
        f"securities, {result.unparsed} equity records naming a dividend without an amount "
        "(not stored)")


@app.command("manual-data")
def manual_data() -> None:
    """Apply config/manual_data.yaml: explained gaps and links, hand-added demergers."""
    from equitypulse.db.session import session_factory
    from equitypulse.manual_data import apply_manual_data, load_manual_data

    with session_factory()() as session:
        result = apply_manual_data(session, load_manual_data())
        session.commit()
    typer.echo(
        f"Manual data: {result.actions_added} actions added, {result.links_added} links "
        f"added, {result.links_updated} links explained, {result.audit_rows_added} data_audit "
        f"rows written"
    )


@app.command()
def coverage(
    from_date: dt.date = typer.Option(  # noqa: B008
        ..., "--from", formats=["%Y-%m-%d"], help="First day (inclusive)"
    ),
    to_date: dt.date = typer.Option(  # noqa: B008
        ..., "--to", formats=["%Y-%m-%d"], help="Last day (inclusive)"
    ),
    index: str = typer.Option("NIFTY500", "--index", help="Current members of this index"),
) -> None:
    """Missing price rows for an index's current members, and which gaps are explained."""
    from equitypulse.coverage import price_coverage
    from equitypulse.db.session import session_factory
    from equitypulse.index_load import open_members
    from equitypulse.manual_data import load_manual_data

    with session_factory()() as session:
        report = price_coverage(
            session, open_members(session, index), from_date, to_date,
            gap_notes=load_manual_data().gaps,
        )
    typer.echo(
        f"{index} {from_date}..{to_date}: {report.securities} securities, expected "
        f"{report.expected} rows, missing {report.missing} ({report.missing_pct:.4%}), "
        f"explained {report.explained}, unexplained {report.unexplained} "
        f"({report.unexplained_pct:.4%})"
    )
    typer.echo(f"  no equity rows: {', '.join(report.no_rows) or 'none'}")
    for g in report.late_starts:
        typer.echo(
            f"  late start: {g.symbol} expected from {g.expected_start}, first row {g.first_row}"
        )
    for g in report.gaps:
        typer.echo(
            f"  gap: {g.symbol} {g.missing} days ({g.first_missing}..{g.last_missing}), "
            f"explained {g.explained}"
        )
    if report.unexplained:
        raise typer.Exit(1)


@app.command("benchmarks")
def benchmarks(
    from_date: dt.date = typer.Option(  # noqa: B008
        dt.date(2018, 1, 1), "--from", formats=["%Y-%m-%d"], help="Start date (inclusive)"
    ),
    to_date: dt.date = typer.Option(  # noqa: B008
        None, "--to", formats=["%Y-%m-%d"], help="End date (inclusive; default today)"
    ),
) -> None:
    """Nifty 500 TRI and Nifty500 Value 50 TRI (and price) from niftyindices.com. No Tapetide."""
    from equitypulse.benchmarks import load_benchmarks
    from equitypulse.calendar import today_ist
    from equitypulse.db.session import session_factory

    end = to_date or today_ist()
    with session_factory()() as session:
        result = load_benchmarks(session, from_date, end)
    for r in result.indices:
        typer.echo(
            f"{r.index_name}: TRI {r.first}..{r.last} ({r.tri_rows} days), TRI filled on "
            f"{r.tri_filled} NSE rows, {r.added} rows added, {r.tri_conflicts} TRI conflicts, "
            f"{r.close_mismatches} price-close mismatches vs NSE, {r.without_price} without price"
        )
    for name, err in result.failed.items():
        typer.echo(f"  FAILED {name}: {err}", err=True)
    if result.failed:
        raise typer.Exit(1)


@app.command("index-levels")
def index_levels(
    from_date: dt.date = typer.Option(  # noqa: B008
        ..., "--from", formats=["%Y-%m-%d"], help="Start date (inclusive)"
    ),
    to_date: dt.date = typer.Option(  # noqa: B008
        ..., "--to", formats=["%Y-%m-%d"], help="End date (inclusive)"
    ),
) -> None:
    """Nifty 500 and India VIX daily closes from NSE's all-indices file (regime-gate inputs)."""
    import time

    from equitypulse.calendar import NseCalendar
    from equitypulse.config import get_settings
    from equitypulse.db.session import session_factory
    from equitypulse.index_levels import load_index_levels
    from equitypulse.sources.indices import fetch_index_close

    delay = get_settings().nse_request_delay_seconds

    def fetch(day: dt.date) -> str:
        time.sleep(delay)
        return fetch_index_close(day)

    with session_factory()() as session:
        cal = NseCalendar.from_session(session)
        days = [from_date + dt.timedelta(days=i) for i in range((to_date - from_date).days + 1)]
        result = load_index_levels(session, [d for d in days if cal.is_trading_day(d)],
                                   fetch=fetch, progress=typer.echo)
    typer.echo(f"Index levels: loaded {result.loaded} days, already loaded "
               f"{result.already_loaded}, failed {len(result.failed)}")
    for d in result.failed:
        typer.echo(f"  failed {d}", err=True)
    if result.failed:
        raise typer.Exit(1)


def _reconstitution_days(session: Any) -> tuple[list[dt.date], list[dt.date]]:
    from equitypulse.calendar import NseCalendar
    from equitypulse.membership_merge import reconstitution_dates

    cal = NseCalendar.from_session(session)
    days = [cal.start + dt.timedelta(n) for n in range((cal.end - cal.start).days + 1)]
    trading = [d for d in days if cal.is_trading_day(d)]
    return trading, reconstitution_dates(trading)


def _print_agreement(rows: Any, names: dict[str, str]) -> None:
    typer.echo("list date    listed  Tapetide  both  uncertain  overlap  missing  extra")
    for r in rows:
        typer.echo(f"{r.date}  {r.listed:6d}  {r.tapetide:8d}  {r.both:4d}  {r.uncertain:9d}  "
                   f"{r.overlap:6.1%}  {len(r.missing):7d}  {len(r.extra):5d}")
    for r in rows:
        if r.missing:
            listed = ", ".join(f"{names.get(i, i)}{'' if t == 'non' else '?'}"
                               for i, t in r.missing)
            typer.echo(f"  {r.date} missing from Tapetide ({len(r.missing)}; ? = unknown to "
                       f"Tapetide): {listed}")


@app.command("membership-check")
def membership_check() -> None:
    """Per archived Nifty 500 list: members per source, overlap and the names Tapetide misses."""
    from equitypulse.db.session import session_factory
    from equitypulse.membership_merge import TapetideStatus, agreement, latest_lists
    from equitypulse.sources.indices import load_archived_lists

    with session_factory()() as session:
        symbols = load_archived_lists(session)
        session.commit()
        lists, names = latest_lists(session, symbols)
        rows = agreement(lists, TapetideStatus.from_session(session))
    _print_agreement(rows, names)


@app.command("membership-merge")
def membership_merge() -> None:
    """Rebuild the point-in-time Nifty 500 (archived lists primary, Tapetide between them)."""
    from equitypulse.db.session import session_factory
    from equitypulse.membership_merge import build_merged, latest_lists
    from equitypulse.sources.indices import load_archived_lists

    with session_factory()() as session:
        symbols = load_archived_lists(session)
        trading, recon = _reconstitution_days(session)
        result = build_merged(session, symbols, trading, recon)
        session.commit()
        _lists, names = latest_lists(session, symbols)
    _print_agreement(result.agreement, names)
    by_kind: dict[str, int] = {}
    for x in result.disagreements:
        by_kind[x.kind] = by_kind.get(x.kind, 0) + 1
    typer.echo(f"Merged: {result.members} ISINs, {result.spells} member spells, "
               f"{result.uncertain_runs} uncertain runs; {len(result.disagreements)} list-date "
               f"disagreements logged to data_audit {by_kind}")


@app.command("sector-fill")
def sector_fill() -> None:
    """Sectors for past members without one, from the archived lists' Industry column."""
    from equitypulse.db.session import session_factory
    from equitypulse.index_history import history_members, latest_isin
    from equitypulse.membership_merge import MERGED
    from equitypulse.sector_fill import fill_sectors
    from equitypulse.sources.indices import load_archived_constituents

    with session_factory()() as session:
        lists = load_archived_constituents(session)
        isins = (history_members(session, "NIFTY500")
                 | history_members(session, "NIFTY500", source=MERGED))
        result = fill_sectors(session, lists, isins, latest=latest_isin(session))
        session.commit()
    typer.echo(f"Sectors: {result.filled} filled, {result.already} already had one, "
               f"{len(result.unknown)} left UNKNOWN of {len(isins)} past and present members")
    for old, new in sorted(result.mapping.items()):
        typer.echo(f"  mapped {old!r} -> {new!r}")
    for old, counts in sorted(result.ambiguous.items()):
        typer.echo(f"  ambiguous {old!r}: {counts}")
    if result.unknown:
        typer.echo(f"  UNKNOWN: {', '.join(result.unknown)}")


@app.command("index-history")
def index_history(
    since: dt.date = typer.Option(  # noqa: B008
        ..., "--since", formats=["%Y-%m-%d"],
        help="First day of this run: responses fetched on or after it are reused",
    ),
    max_rank: int = typer.Option(900, "--max-rank", help="AMFI rank that makes a candidate"),
) -> None:
    """T19: Nifty 500 membership spells from Tapetide for every candidate, within the budget.
    Safe to re-run daily until it reports nothing left."""
    from equitypulse.db.session import session_factory
    from equitypulse.index_history import history_candidates, load_index_history
    from equitypulse.sources.amfi import load_ranks

    with session_factory()() as session:
        ranks = load_ranks(session)
        session.commit()
        candidates = history_candidates(session, ranks, max_rank=max_rank)
        typer.echo(f"{len(candidates)} candidates, {len(ranks)} AMFI lists, rank <= {max_rank}")
        result = load_index_history(session, candidates, since=since, progress=typer.echo)
    typer.echo(
        f"Index history: {result.fetched} fetched, {result.cached} reused, {result.calls} calls, "
        f"{result.members_found} with Nifty 500 spells, {result.remaining} left, "
        f"{len(result.not_found)} not found, {len(result.errors)} errors"
    )
    if result.quota_stopped:
        typer.echo(f"  Tapetide quota reached: {result.remaining} left for the next run")
    if result.not_found:
        typer.echo(f"  not found (membership unknown): {', '.join(result.not_found)}")
    for isin, err in result.errors.items():
        typer.echo(f"  error {isin}: {err}")
    if result.remaining or result.errors:
        raise typer.Exit(2)


_SCOPE_HELP = ("core: non-financials, quarterly + profit_loss + balance_sheet + cash_flow; "
               "full: every member and every endpoint")


def _fundamentals_scope(
    session: Any, scope: str
) -> tuple[set[str], frozenset[str], tuple[str, ...]]:
    """(stocks, lenders, endpoints) for a scope: the core pull first, the rest deferred."""
    from sqlalchemy import select

    from equitypulse.db.models import Security
    from equitypulse.fundamentals import CORE_KINDS, KINDS, core_universe

    isins, lenders = _fundamentals_universe(session)
    if scope == "full":
        return isins, lenders, KINDS
    if scope != "core":
        raise typer.BadParameter(f"scope must be core or full, got {scope!r}")
    sectors: dict[str, str | None] = {i: s for i, s in session.execute(
        select(Security.isin, Security.sector).where(Security.isin.in_(isins)))}
    sectors.update({i: None for i in isins if i not in sectors})
    return core_universe(sectors), frozenset(), CORE_KINDS


def _fundamentals_universe(session: Any) -> tuple[set[str], frozenset[str]]:
    """Every Nifty 500 member of the point-in-time history (the merged history, first to last
    archived list), and the lenders among them. Tapetide's spells reach back to 2006; members
    that left before the first list are no use to a 2019+ study and would cost ~7 calls each.
    "Financial Services" also holds insurers, AMCs and exchanges, so lender calls are
    over-counted; their empty answers cost one call each."""
    from sqlalchemy import select

    from equitypulse.db.models import Security
    from equitypulse.index_history import history_members
    from equitypulse.membership_merge import MERGED

    isins = history_members(session, "NIFTY500", source=MERGED)
    lenders = frozenset(session.scalars(select(Security.isin).where(
        Security.isin.in_(isins), Security.sector == "Financial Services")))
    return isins, lenders


@app.command("fundamentals-plan")
def fundamentals_plan(
    since: dt.date = typer.Option(  # noqa: B008
        ..., "--since", formats=["%Y-%m-%d"],
        help="First day of the run: pages stored on or after it count as done",
    ),
    scope: str = typer.Option("core", "--scope", help=_SCOPE_HELP),
) -> None:
    """T22: calls per endpoint, their order and the days needed on Starter and Pro. Reads only."""
    from sqlalchemy import select

    from equitypulse.calendar import today_ist
    from equitypulse.db.models import ApiUsage
    from equitypulse.db.session import session_factory
    from equitypulse.fundamentals import PAGES, plan_calls

    with session_factory()() as session:
        isins, lenders, kinds = _fundamentals_scope(session, scope)
        used = {d: c for d, c in session.execute(select(ApiUsage.date, ApiUsage.calls).where(
            ApiUsage.source == "TAPETIDE"))}
        plan = plan_calls(isins, lenders=lenders, start=today_ist(), used=used,
                          session=session, since=since, kinds=kinds)
    window_from = today_ist() - dt.timedelta(days=29)
    spent = sum(c for d, c in used.items() if d >= window_from)
    typer.echo(f"Scope {scope}: {plan.stocks} stocks ({plan.lenders} lenders), "
               f"{plan.tasks} tasks left")
    typer.echo(f"  Tapetide calls in the 30 days from {window_from}: {spent}")
    for kind in plan.order:
        typer.echo(f"  {kind:<13} {plan.calls[kind]:>6} calls ({PAGES[kind]} page(s) each)")
    typer.echo(f"  total         {plan.total:>6} calls")
    for name, days in plan.days.items():
        typer.echo(f"  {name}: {days} days")


@app.command("fundamentals")
def fundamentals(
    since: dt.date = typer.Option(  # noqa: B008
        ..., "--since", formats=["%Y-%m-%d"],
        help="First day of this run: responses fetched on or after it are reused",
    ),
    scope: str = typer.Option("core", "--scope", help=_SCOPE_HELP),
) -> None:
    """T22: load fundamentals, lender metrics, pledge and shareholding for the point-in-time
    universe, within the budget. Safe to re-run daily until nothing is left."""
    from equitypulse.db.session import session_factory
    from equitypulse.fundamentals import RESTATEMENT_CAVEAT, load_fundamentals

    with session_factory()() as session:
        isins, lenders, kinds = _fundamentals_scope(session, scope)
        if not isins:
            typer.echo("No point-in-time universe loaded (T19).", err=True)
            raise typer.Exit(1)
        result = load_fundamentals(session, isins, since=since, lenders=lenders, kinds=kinds,
                                   progress=typer.echo)
    typer.echo(
        f"Fundamentals: {result.fetched} fetched, {result.reused} reused, {result.calls} calls, "
        f"{result.rows_written} values written ({result.estimated_dates} with an estimated "
        f"filing date), {result.conflicts} conflicts, {result.doubtful} doubtful skipped, "
        f"{result.remaining} tasks left, {len(result.not_found)} not found, "
        f"{len(result.errors)} errors"
    )
    if result.rules:
        typer.echo("  filing dates by rule: " + ", ".join(
            f"{k} {v}" for k, v in sorted(result.rules.items())))
    if result.quota_stopped:
        typer.echo(f"  Tapetide quota reached: {result.remaining} left for the next run")
    for key, err in result.errors.items():
        typer.echo(f"  error {key}: {err}")
    typer.echo(f"  {RESTATEMENT_CAVEAT}")
    if result.remaining or result.errors:
        raise typer.Exit(2)


@app.command("fundamentals-recompute")
def fundamentals_recompute() -> None:
    """Bring stored estimated filing dates under the current rules. No Tapetide calls."""
    from equitypulse.audit import AuditContext
    from equitypulse.calendar import today_ist
    from equitypulse.db.session import session_factory
    from equitypulse.fundamentals import SOURCE, recompute_filing_dates

    with session_factory()() as session:
        with AuditContext(session, job="fundamentals_recompute", source=SOURCE,
                          as_of=today_ist()) as ctx:
            result = recompute_filing_dates(session)
            ctx.rows_in, ctx.rows_written = result.checked, result.moved
        session.commit()
    typer.echo(f"Filing dates: {result.checked} estimated values checked, {result.moved} moved, "
               f"{result.dropped} duplicates dropped")


@app.command("ic-smoke")
def ic_smoke(
    from_date: dt.date = typer.Option(  # noqa: B008
        dt.date(2019, 1, 1), "--from", formats=["%Y-%m-%d"], help="Window start"
    ),
    to_date: dt.date = typer.Option(  # noqa: B008
        dt.date(2025, 11, 1), "--to", formats=["%Y-%m-%d"], help="Window end (<= holdout start)"
    ),
    out: str = typer.Option("docs/research/smoke_ic_price_factors.md", "--out"),
) -> None:
    """Price-factor IC smoke test on today's Nifty 500 (SURVIVORSHIP-BIASED). No Tapetide."""
    from pathlib import Path

    from equitypulse.calendar import today_ist
    from equitypulse.db.session import session_factory
    from equitypulse.index_load import open_members
    from equitypulse.research.ic import Universe, holdout_start, run_ic_study
    from equitypulse.research.report import write_report

    today = today_ist()
    with session_factory()() as session:
        members = frozenset(open_members(session, "NIFTY500"))
        universe = Universe(
            name=f"NIFTY500 members as of {today}", members=lambda _d: members,
            survivorship_biased=True,
        )
        study = run_ic_study(session, universe, from_date, to_date, holdout=holdout_start(today))
    path = Path(out)
    summaries = write_report(study, path, generated=today)
    study.records.assign(universe=study.universe).to_csv(
        path.with_name(path.stem + "_SURVIVORSHIP-BIASED.csv"), index=False
    )
    for s in summaries:
        typer.echo(
            f"{s.factor:20} {s.horizon:4} IC {s.mean_ic:+.3f}  positive {s.pct_positive:.0%}  "
            f"periods {s.periods:3}  {'PASS' if s.passes else 'fail'}"
        )
    typer.echo(f"Report: {path} (SURVIVORSHIP-BIASED)")


def _membership_note(session: Any, uncertain: dict[dt.date, int]) -> Any:
    """Agreement of the archived lists with Tapetide, for any point-in-time result (spec,
    membership rule 5)."""
    from sqlalchemy import func, select

    from equitypulse.db.models import DataAudit, Security, Snapshot
    from equitypulse.index_history import history_members
    from equitypulse.membership_merge import (
        DISAGREEMENT_JOB,
        MERGED,
        TapetideStatus,
        agreement,
        latest_lists,
    )
    from equitypulse.research.report import MembershipNote
    from equitypulse.sources.indices import load_archived_lists

    symbols = load_archived_lists(session)
    lists, names = latest_lists(session, symbols)
    rows = agreement(lists, TapetideStatus.from_session(session))
    last_merge = session.scalar(select(func.max(DataAudit.started_at)).where(
        DataAudit.job == DISAGREEMENT_JOB))
    disagreements = session.scalar(select(func.count()).select_from(DataAudit).where(
        DataAudit.job == DISAGREEMENT_JOB, DataAudit.started_at == last_merge)) or 0
    not_found = sorted(session.scalars(select(Snapshot.entity).where(
        Snapshot.source == "TAPETIDE", Snapshot.endpoint == "get_stock_index_memberships",
        Snapshot.payload_json.like('%"not_found"%'))))
    everyone = (history_members(session, "NIFTY500")
                | history_members(session, "NIFTY500", source=MERGED))
    no_sector = sum(1 for i in everyone
                    if not ((sec := session.get(Security, i)) and sec.sector))
    for i in everyone:
        if i not in names and (sec := session.get(Security, i)):
            names[i] = sec.symbol
    return MembershipNote(agreement=rows, names=names, disagreements=disagreements,
                          uncertain_excluded={d: n for d, n in uncertain.items() if n},
                          not_found=not_found, sector_unknown=no_sector,
                          members_total=len(everyone))


@app.command("ic")
def ic(
    from_date: dt.date = typer.Option(  # noqa: B008
        dt.date(2019, 1, 1), "--from", formats=["%Y-%m-%d"], help="Window start"
    ),
    to_date: dt.date = typer.Option(  # noqa: B008
        dt.date(2025, 11, 1), "--to", formats=["%Y-%m-%d"], help="Window end (<= holdout start)"
    ),
    out: str = typer.Option(None, "--out", help="Default docs/research/pit_ic_price_factors"
                            "[_known_sectors].md"),
    known_sectors_only: bool = typer.Option(
        False, "--known-sectors-only",
        help="Robustness run: leave out stocks without a sector (by default they are ranked "
        "against the whole universe)",
    ),
) -> None:
    """Price-factor IC on the point-in-time Nifty 500 (merged history), with Newey-West 3m/6m,
    the regime split and the vol-scaled variant; verdict against gate check 4. No Tapetide."""
    out = out or ("docs/research/pit_ic_price_factors"
                  f"{'_known_sectors' if known_sectors_only else ''}.md")
    from pathlib import Path

    from equitypulse.calendar import today_ist
    from equitypulse.db.session import session_factory
    from equitypulse.index_history import members_on
    from equitypulse.membership_merge import MERGED
    from equitypulse.regime import stored_regime_states
    from equitypulse.research.ic import Universe, holdout_start, run_ic_study
    from equitypulse.research.report import write_report

    today = today_ist()
    uncertain: dict[dt.date, int] = {}
    with session_factory()() as session:

        def pit(d: dt.date) -> frozenset[str]:
            got = members_on(session, "NIFTY500", d, source=MERGED)
            uncertain[d] = len(got.uncertain)
            return got.members

        universe = Universe(name="NIFTY500 point-in-time (archived lists + Tapetide)",
                            members=pit, survivorship_biased=False)
        study = run_ic_study(session, universe, from_date, to_date, holdout=holdout_start(today),
                             regimes=stored_regime_states(session, to_date),
                             known_sectors_only=known_sectors_only)
        note = _membership_note(session, uncertain)
    path = Path(out)
    summaries = write_report(study, path, generated=today, membership=note)
    study.records.assign(universe=study.universe).to_csv(
        path.with_name(path.stem + "_point-in-time.csv"), index=False)
    for s in summaries:
        typer.echo(
            f"{s.factor:20} {s.horizon:4} IC {s.mean_ic:+.3f}  positive {s.pct_positive:.0%}  "
            f"t {s.t_stat:+.2f}  periods {s.periods:3}  {'PASS' if s.passes else 'fail'}"
        )
    typer.echo(f"Report: {path} (point-in-time)")


@app.command("ic-fundamentals")
def ic_fundamentals(
    from_date: dt.date = typer.Option(  # noqa: B008
        dt.date(2019, 1, 1), "--from", formats=["%Y-%m-%d"], help="Window start"
    ),
    to_date: dt.date = typer.Option(  # noqa: B008
        None, "--to", formats=["%Y-%m-%d"],
        help="Window end (default: the day before the locked holdout starts)"),
    out: str = typer.Option("docs/research/pit_ic_fundamentals.md", "--out"),
    ev_gross: bool = typer.Option(
        False, "--ev-gross", help="Robustness variant: EV without netting cash for every stock "
        "(Tapetide has cash almost only for today's members)"),
) -> None:
    """T25-T27: fundamentals factors and the two recorded composites, IC at 6m and 12m on the
    point-in-time universe outside Financial Services, on total returns (run `ep dividends`
    first); verdict against the stop rule in docs/research/hypotheses.md. Reads stored data
    only: no Tapetide calls."""
    from pathlib import Path

    import pandas as pd
    from sqlalchemy import select

    from equitypulse.calendar import today_ist
    from equitypulse.db.models import Fundamental, IndexCoverage, TradingCalendar
    from equitypulse.db.session import session_factory
    from equitypulse.factors.fundamental_panel import build_panel
    from equitypulse.index_history import members_on
    from equitypulse.isin_links import chain_of
    from equitypulse.membership_merge import MERGED
    from equitypulse.params import load_params
    from equitypulse.regime import stored_regime_states
    from equitypulse.research import fundamentals_ic as fic
    from equitypulse.research.fundamentals_report import (
        ReportInputs,
        write_fundamentals_report,
    )
    from equitypulse.research.ic import Universe, holdout_start, run_ic_study

    today = today_ist()
    holdout = holdout_start(today)
    end = to_date or holdout - dt.timedelta(days=1)
    uncertain: dict[dt.date, int] = {}
    with session_factory()() as session:
        core, _, _ = _fundamentals_scope(session, "core")
        cov = session.get(IndexCoverage, ("NIFTY500", MERGED))
        current = members_on(session, "NIFTY500", cov.answerable_through, source=MERGED).members
        days = sorted(session.scalars(select(TradingCalendar.date).where(
            TradingCalendar.is_trading_day.is_(True), TradingCalendar.date <= end,
            TradingCalendar.date >= dt.date(2018, 7, 1))))
        month_ends = [d for d, nxt in zip(days, [*days[1:], None], strict=True)
                      if nxt is None or nxt.month != d.month]
        typer.echo(f"Building inputs for {len(core)} stocks on {len(month_ends)} month-ends")
        panel = build_panel(session, core, month_ends, end, ev_gross=ev_gross)
        family_cache: dict[str, list[str]] = {}

        def family(isin: str) -> list[str]:
            if isin not in family_cache:
                family_cache[isin] = chain_of(session, isin)
            return family_cache[isin]

        # A current member's older ISINs are current too (BRITANNIA's pre-2018 split ISIN).
        current_family = {i for c in current for i in family(c)}
        hook = fic.FundamentalHook(panel, load_params().params.factors.weights["6m"],
                                   frozenset(current_family))

        def pit(d: dt.date) -> frozenset[str]:
            got = members_on(session, "NIFTY500", d, source=MERGED)
            uncertain[d] = len(got.uncertain)
            return got.members & frozenset(core)

        universe = Universe(name="NIFTY500 point-in-time (archived lists + Tapetide)",
                            members=pit, survivorship_biased=False)
        typer.echo("Running the IC study")
        study = run_ic_study(session, universe, from_date, end, holdout=holdout,
                             horizons=fic.HORIZONS, regimes=stored_regime_states(session, end),
                             factors=fic.STUDY_FACTORS, extra=hook, total_return=True)
        coverage = pd.concat(hook.coverage)
        flag_cols = [c for c in coverage.columns if c not in ("date", "current")]
        by_year = fic.coverage_by_year(coverage, flag_cols)
        thin = fic.thin_years(by_year)
        judged = fic.judge(study)
        judged_inputs = fic.judge(study, fic.INPUT_FACTORS)
        lean = fic.without_years(study, thin) if thin else None
        judged_lean = fic.judge(lean) if lean is not None else None
        scores = pd.concat(hook.scores)
        cash_king = fic.cash_king(session, scores, family)
        periods = pd.DataFrame(session.execute(select(
            Fundamental.isin, Fundamental.statement, Fundamental.period_end,
            Fundamental.filing_rule).where(Fundamental.isin.in_(sorted(
                {i for c in core for i in family(c)})))).all(),
            columns=["isin", "statement", "period_end", "rule"]).drop_duplicates()
        periods["group"] = ["current" if i in current_family else "former"
                            for i in periods["isin"]]
        filing_rules = periods.groupby(["statement", "rule", "group"]).size().unstack(
            "group").fillna(0)
        note = _membership_note(session, uncertain)
    path = Path(out)
    write_fundamentals_report(ReportInputs(
        study=study, judged=judged, judged_without_thin=judged_lean,
        verdict=fic.verdict(judged),
        verdict_without_thin=fic.verdict(judged_lean) if judged_lean else None, thin=thin,
        coverage=by_year, filing_rules=filing_rules, cash_king=cash_king, membership=note,
        generated=today, total_return=True, judged_inputs=judged_inputs,
        variant=("EV = market cap + borrowings, cash not netted, for every stock. Tapetide's "
                 "balance sheets carry cash almost only for today's members, so the recorded "
                 "rule (no cash, no EV input) gives EV/EBITDA to survivors only.")
        if ev_gross else None), path)
    study.records.assign(universe=study.universe).to_csv(
        path.with_name(path.stem + "_point-in-time.csv"), index=False)
    by_year.to_csv(path.with_name(path.stem + "_coverage.csv"))
    for (f, h), j in judged.items():
        o, n = j.overlapping, j.non_overlapping
        if o and n:
            typer.echo(f"{f:30} {h:4} IC {o.mean_ic:+.3f} ({n.mean_ic:+.3f})  positive "
                       f"{o.pct_positive:.0%} ({n.pct_positive:.0%})  NW t {o.t_stat:+.2f}  "
                       f"{'PASS' if j.passes else 'fail'}")
    for f, h in [k for k in fic.JUDGED_PRIMARY if k[1] in fic.SENSITIVITY_HORIZONS]:
        t = fic.start_month_sensitivity(study, f, h)
        ok = ((t["mean_ic"] > fic.BAR_MEAN_IC) & (t["pct_positive"] >= fic.BAR_POSITIVE)).sum()
        typer.echo(f"{f:30} {h:4} (not used for the verdict) each start month: mean IC "
                   f"{t['mean_ic'].min():+.3f}..{t['mean_ic'].max():+.3f}, bar met from "
                   f"{ok} of {len(t)}")
    typer.echo(fic.verdict(judged).decision)
    typer.echo(f"Report: {path}")


@app.command()
def status() -> None:
    """Show freshness per source and Tapetide calls used today."""
    from equitypulse.audit import status_summary
    from equitypulse.db.session import session_factory

    with session_factory()() as session:
        rows = status_summary(session)

    if not rows:
        typer.echo("No runs recorded yet.")
        return

    typer.echo(f"{'source':<32}  {'last_ok':<24}  {'rows':>10}")
    typer.echo("-" * 72)
    for row in rows:
        if row.get("calls") is not None:
            typer.echo(f"  Tapetide calls today: {row['calls']}")
        else:
            last = str(row.get("last_ok") or "never")[:24]
            rows_str = str(row.get("total_rows") or 0)
            typer.echo(f"{row['source']:<32}  {last:<24}  {rows_str:>10}")
