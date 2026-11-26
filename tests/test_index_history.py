"""T19: point-in-time Nifty 500 from Tapetide's per-stock membership spells."""

import copy
import datetime as dt
from typing import Any

import pytest
from sqlalchemy import func, select

from equitypulse.db.models import (
    ApiUsage,
    DataAudit,
    IndexCoverage,
    IndexMembership,
    MembershipBracket,
    Security,
    Snapshot,
)
from equitypulse.index_history import (
    OutOfCoverageError,
    load_index_history,
    members_on,
    parse_memberships,
)
from tests.conftest import load_json_fixture

NOW = dt.datetime(2026, 11, 25, 6, 0, tzinfo=dt.UTC)
SINCE = dt.date(2026, 11, 25)
DHFL = "INE202B01012"
RELIANCE = "INE002A01018"
NEWCO = "INE000X01011"


def dhfl() -> dict[str, Any]:
    return load_json_fixture("tapetide/memberships_dhfl.json")


def reliance() -> dict[str, Any]:
    return load_json_fixture("tapetide/memberships_reliance.json")


def spell(**over: Any) -> dict[str, Any]:
    base = {
        "index_slug": "nifty-500", "index_name": "Nifty 500", "state": None,
        "member_since": "2021-03-31", "member_through": "2023-09-28", "current": False,
        "joined_before_coverage": False, "last_absent_before": "2021-03-30",
        "first_absent_after": "2023-09-29", "join_basis": "announced", "exit_basis": "announced",
    }
    return base | over


def payload(symbol: str, *spells: dict[str, Any], **meta: Any) -> dict[str, Any]:
    return {
        "symbol": symbol,
        "data": list(spells),
        "meta": {
            "count": len(spells), "has_more": False, "next_cursor": None, "date": None,
            "coverage_from": "2006-11-08", "answerable_through": "2026-11-25",
            "date_status": None, "out_of_coverage_indices": [],
        } | meta,
    }


class FakeTapetide:
    """Answers get_stock_index_memberships from a dict keyed by the identifier sent."""

    def __init__(self, answers: dict[str, Any]) -> None:
        self.answers = answers
        self.calls: list[dict[str, Any]] = []

    def __call__(self, tool: str, args: dict[str, Any]) -> dict[str, Any]:
        assert tool == "get_stock_index_memberships"
        self.calls.append(args)
        key = args["symbol"] + (f"|{args['cursor']}" if "cursor" in args else "")
        answer = self.answers[key]
        if isinstance(answer, Exception):
            raise answer
        return copy.deepcopy(answer)


def run(session, isins, fake, budget=400, **kw):
    return load_index_history(
        session, isins, since=SINCE, now=NOW, _mcp_caller=fake, _budget=budget, **kw
    )


# ── parsing ───────────────────────────────────────────────────────────────────


def test_a_delisted_member_has_one_closed_spell_and_no_brackets():
    parsed = parse_memberships(dhfl())
    assert parsed.symbol == "DHFL"
    assert [(s.index_name, s.date_from, s.date_to) for s in parsed.spells] == [
        ("NIFTY500", dt.date(2011, 10, 10), dt.date(2020, 6, 25))
    ]
    assert parsed.brackets == []  # absent the day before it joined and the day after it left


def test_a_current_member_that_joined_before_coverage_marks_the_index_coverage_start():
    parsed = parse_memberships(reliance())
    assert [(s.index_name, s.date_from, s.date_to) for s in parsed.spells] == [
        ("NIFTY500", dt.date(2010, 1, 2), None)
    ]
    assert parsed.coverage_starts == {"NIFTY500": dt.date(2010, 1, 2)}
    assert parsed.answerable_through == dt.date(2026, 11, 24)


def test_indices_other_than_the_mapped_ones_are_ignored():
    parsed = parse_memberships(reliance())  # also lists Nifty 50
    assert {s.index_name for s in parsed.spells} == {"NIFTY500"}


def test_a_gap_between_last_absent_and_member_since_is_an_uncertain_join_bracket():
    p = payload("NEWCO", spell(last_absent_before="2021-03-24", first_absent_after="2023-10-05"))
    parsed = parse_memberships(p)
    assert [(b.date_from, b.date_to, b.reason) for b in parsed.brackets] == [
        (dt.date(2021, 3, 25), dt.date(2021, 3, 30), "join"),
        (dt.date(2023, 9, 29), dt.date(2023, 10, 4), "exit"),
    ]
    assert [(s.date_from, s.date_to) for s in parsed.spells] == [
        (dt.date(2021, 3, 31), dt.date(2023, 9, 28))
    ]


def test_an_unknown_join_bound_is_uncertain_back_to_coverage_start():
    p = payload("NEWCO", spell(last_absent_before=None))
    (bracket,) = [b for b in parse_memberships(p).brackets if b.reason == "join"]
    assert (bracket.date_from, bracket.date_to) == (dt.date(2006, 11, 8), dt.date(2021, 3, 30))


def test_an_unknown_exit_bound_is_uncertain_up_to_answerable_through():
    p = payload("NEWCO", spell(first_absent_after=None))
    (bracket,) = [b for b in parse_memberships(p).brackets if b.reason == "exit"]
    assert (bracket.date_from, bracket.date_to) == (dt.date(2023, 9, 29), dt.date(2026, 11, 25))


def test_a_spell_with_a_state_is_wholly_uncertain_not_a_membership():
    p = payload("NEWCO", spell(state="uncertain"))
    parsed = parse_memberships(p)
    assert parsed.spells == []
    assert [(b.date_from, b.date_to, b.reason) for b in parsed.brackets] == [
        (dt.date(2021, 3, 31), dt.date(2023, 9, 28), "state:uncertain")
    ]


def test_an_out_of_coverage_index_is_uncertain_for_the_whole_record():
    p = payload("NEWCO", out_of_coverage_indices=["nifty-500"])
    parsed = parse_memberships(p)
    assert [(b.date_from, b.date_to, b.reason) for b in parsed.brackets] == [
        (dt.date(2006, 11, 8), dt.date(2026, 11, 25), "out_of_coverage")
    ]


# ── loading and members_on ────────────────────────────────────────────────────


def test_load_stores_spells_coverage_and_minimal_securities_for_delisted_members(db_session):
    fake = FakeTapetide({DHFL: dhfl(), RELIANCE: reliance()})
    result = run(db_session, [DHFL, RELIANCE], fake)
    assert (result.fetched, result.members_found, result.remaining) == (2, 2, 0)
    assert fake.calls == [{"symbol": DHFL}, {"symbol": RELIANCE}]  # queried by ISIN
    dhfl_row = db_session.get(Security, DHFL)
    assert (dhfl_row.symbol, dhfl_row.status) == ("DHFL", "UNKNOWN_OR_DELISTED")
    cov = db_session.get(IndexCoverage, ("NIFTY500", "TAPETIDE"))
    assert cov.coverage_from == dt.date(2010, 1, 2)
    assert cov.answerable_through == dt.date(2026, 11, 24)
    rows = db_session.scalars(select(IndexMembership).where(IndexMembership.source == "TAPETIDE"))
    assert {(r.isin, r.date_from, r.date_to) for r in rows} == {
        (DHFL, dt.date(2011, 10, 10), dt.date(2020, 6, 25)),
        (RELIANCE, dt.date(2010, 1, 2), None),
    }


def test_a_known_delisted_former_member_is_present_for_its_dates(db_session):
    run(db_session, [DHFL, RELIANCE], FakeTapetide({DHFL: dhfl(), RELIANCE: reliance()}))
    assert members_on(db_session, "NIFTY500", dt.date(2019, 6, 28)).members == {DHFL, RELIANCE}
    assert members_on(db_session, "NIFTY500", dt.date(2020, 6, 25)).members == {DHFL, RELIANCE}
    assert members_on(db_session, "NIFTY500", dt.date(2020, 6, 26)).members == {RELIANCE}


def test_members_on_excludes_uncertain_dates_and_counts_them(db_session):
    fuzzy = payload("NEWCO", spell(last_absent_before="2021-03-24"))
    run(db_session, [RELIANCE, NEWCO], FakeTapetide({RELIANCE: reliance(), NEWCO: fuzzy}))
    inside = members_on(db_session, "NIFTY500", dt.date(2021, 3, 26))
    assert inside.members == {RELIANCE}
    assert inside.uncertain == {NEWCO}
    after = members_on(db_session, "NIFTY500", dt.date(2021, 4, 1))
    assert after.members == {RELIANCE, NEWCO}
    assert after.uncertain == set()


def test_members_on_refuses_dates_outside_coverage(db_session):
    run(db_session, [RELIANCE], FakeTapetide({RELIANCE: reliance()}))
    with pytest.raises(OutOfCoverageError):
        members_on(db_session, "NIFTY500", dt.date(2009, 12, 31))
    with pytest.raises(OutOfCoverageError):
        members_on(db_session, "NIFTY500", dt.date(2026, 11, 25))  # after answerable_through
    with pytest.raises(OutOfCoverageError):
        members_on(db_session, "NIFTY50", dt.date(2020, 1, 1))  # never loaded


def test_members_on_ignores_rows_from_other_sources(db_session):
    run(db_session, [RELIANCE], FakeTapetide({RELIANCE: reliance()}))
    db_session.add(Security(isin=NEWCO, symbol="NEWCO", name="NEWCO", series="EQ",
                            status="ACTIVE", source="T", as_of=SINCE))
    db_session.flush()
    db_session.add(IndexMembership(index_name="NIFTY500", isin=NEWCO,
                                   date_from=dt.date(2026, 11, 1), date_to=None,
                                   source="NIFTYINDICES"))
    db_session.flush()
    assert members_on(db_session, "NIFTY500", dt.date(2026, 11, 20)).members == {RELIANCE}


def test_an_index_csv_row_and_a_tapetide_spell_may_share_a_start_date(db_session):
    db_session.add(Security(isin=RELIANCE, symbol="RELIANCE", name="R", series="EQ",
                            status="ACTIVE", source="T", as_of=SINCE))
    db_session.flush()
    db_session.add(IndexMembership(index_name="NIFTY500", isin=RELIANCE,
                                   date_from=dt.date(2010, 1, 2), date_to=None,
                                   source="NIFTYINDICES"))
    db_session.commit()
    run(db_session, [RELIANCE], FakeTapetide({RELIANCE: reliance()}))
    assert db_session.scalar(select(func.count()).select_from(IndexMembership)) == 2


def test_rerunning_is_idempotent_and_uses_the_stored_response(db_session):
    fake = FakeTapetide({DHFL: dhfl(), NEWCO: payload("NEWCO", spell(last_absent_before=None))})
    run(db_session, [DHFL, NEWCO], fake)
    again = run(db_session, [DHFL, NEWCO], fake)
    assert (again.fetched, again.cached) == (0, 2)
    assert len(fake.calls) == 2
    assert db_session.scalar(select(func.count()).select_from(IndexMembership)) == 2
    assert db_session.scalar(select(func.count()).select_from(MembershipBracket)) == 1


def test_a_response_fetched_on_an_earlier_day_of_the_run_is_reused(db_session):
    fake = FakeTapetide({DHFL: dhfl()})
    load_index_history(db_session, [DHFL], since=SINCE, now=NOW, _mcp_caller=fake, _budget=5)
    next_day = NOW + dt.timedelta(days=1)
    result = load_index_history(db_session, [DHFL], since=SINCE, now=next_day,
                                _mcp_caller=fake, _budget=5)
    assert (result.fetched, result.cached, len(fake.calls)) == (0, 1, 1)


def test_the_run_stops_at_the_budget_and_reports_what_is_left(db_session):
    fake = FakeTapetide({DHFL: dhfl(), RELIANCE: reliance(), NEWCO: payload("NEWCO")})
    result = run(db_session, [DHFL, RELIANCE, NEWCO], fake, budget=2)
    assert (result.fetched, result.remaining, result.budget_stopped) == (2, 1, True)
    used = db_session.scalar(select(ApiUsage.calls).where(ApiUsage.source == "TAPETIDE"))
    assert used == 2  # never more than the budget
    tomorrow = load_index_history(db_session, [DHFL, RELIANCE, NEWCO], since=SINCE,
                                  now=NOW + dt.timedelta(days=1), _mcp_caller=fake, _budget=2)
    assert (tomorrow.fetched, tomorrow.cached, tomorrow.remaining) == (1, 2, 0)


def test_pages_are_followed_and_merged(db_session):
    first = payload("NEWCO", spell(member_since="2012-01-02", member_through="2015-06-30",
                                   last_absent_before="2012-01-01",
                                   first_absent_after="2015-07-01"),
                    has_more=True, next_cursor="c2")
    second = payload("NEWCO", spell())
    fake = FakeTapetide({NEWCO: first, f"{NEWCO}|c2": second})
    run(db_session, [NEWCO], fake)
    assert fake.calls == [{"symbol": NEWCO}, {"symbol": NEWCO, "cursor": "c2"}]
    rows = db_session.scalars(
        select(IndexMembership.date_from).where(IndexMembership.isin == NEWCO)
    )
    assert sorted(rows) == [dt.date(2012, 1, 2), dt.date(2021, 3, 31)]


def test_a_failed_stock_is_reported_and_marks_the_run_degraded(db_session):
    from equitypulse.sources.tapetide import TapetideError

    fake = FakeTapetide({DHFL: dhfl(), NEWCO: TapetideError("server said no")})
    result = run(db_session, [NEWCO, DHFL], fake)
    assert list(result.errors) == [NEWCO]
    assert result.fetched == 1
    status = db_session.scalar(select(DataAudit.status).where(DataAudit.job == "index_history")
                               .order_by(DataAudit.id.desc()))
    assert status == "DEGRADED"


def test_a_stock_in_no_tracked_index_writes_nothing(db_session):
    run(db_session, [NEWCO], FakeTapetide({NEWCO: payload("NEWCO")}))
    assert db_session.get(Security, NEWCO) is None
    assert db_session.scalar(select(func.count()).select_from(IndexMembership)) == 0


def test_a_stock_tapetide_does_not_know_is_recorded_once_and_not_retried(db_session):
    from equitypulse.sources.tapetide import TapetideError

    fake = FakeTapetide({NEWCO: TapetideError(
        "Tapetide tool 'get_stock_index_memberships' returned an error: Error: Stock not found: "
        "INE000X01011. Use search_stocks to find the correct symbol.")})
    first = run(db_session, [NEWCO], fake)
    again = run(db_session, [NEWCO], fake)
    assert (first.not_found, first.errors) == ([NEWCO], {})
    assert (again.not_found, again.fetched, len(fake.calls)) == ([NEWCO], 0, 1)
    status = db_session.scalar(select(DataAudit.status).where(DataAudit.job == "index_history")
                               .order_by(DataAudit.id.desc()))
    assert status == "OK"  # known and reported, not a failure of the run


# ── cross-check against archived constituent lists ────────────────────────────


def test_cross_check_lists_members_tapetide_misses_and_adds(db_session):
    from equitypulse.db.models import IsinLink
    from equitypulse.index_history import cross_check

    old, new = "INE111A01011", "INE111A01029"
    for isin in (old, new):
        db_session.add(Security(isin=isin, symbol="OLDCO", name="OLDCO", series="EQ",
                                status="ACTIVE", source="T", as_of=SINCE))
    db_session.flush()
    db_session.add(IsinLink(old_isin=old, new_isin=new, effective_date=dt.date(2022, 1, 3),
                            reason="T", source="T"))
    oldco = payload("OLDCO", spell(member_since="2015-01-01", member_through="2026-11-25",
                                   current=True, joined_before_coverage=True,
                                   last_absent_before=None, first_absent_after=None))
    run(db_session, [RELIANCE, DHFL, new], FakeTapetide({RELIANCE: reliance(), DHFL: dhfl(),
                                                        new: oldco}))
    d = dt.date(2019, 2, 1)
    archived = {d: {RELIANCE, old, "INE013A01015"}}  # old ISIN of OLDCO; RELCAPITAL
    (row,) = cross_check(db_session, archived)
    assert row.date == d
    assert row.missing == {"INE013A01015"}  # in the archived list, not in Tapetide's
    assert row.extra == {DHFL}  # Tapetide says member, the archived list does not
    assert (row.archived, row.tapetide) == (3, 3)


def test_history_members_are_every_isin_with_a_spell_or_bracket(db_session):
    from equitypulse.index_history import history_members

    fuzzy = payload("NEWCO", spell(state="uncertain"))
    run(db_session, [DHFL, RELIANCE, NEWCO], FakeTapetide({DHFL: dhfl(), RELIANCE: reliance(),
                                                          NEWCO: fuzzy}))
    assert history_members(db_session, "NIFTY500") == {DHFL, RELIANCE, NEWCO}


# ── Tapetide's own quota ──────────────────────────────────────────────────────


def _http_429() -> Exception:
    import httpx

    request = httpx.Request("POST", "https://mcp.example/mcp")
    return httpx.HTTPStatusError("429 Too Many Requests", request=request,
                                 response=httpx.Response(429, request=request))


@pytest.mark.parametrize("refusal", [
    "tool_error_quota", "tool_error_rate_limit", "http_429",
])
def test_tapetide_quota_stops_the_run_and_leaves_the_rest_for_the_next(db_session, refusal):
    from equitypulse.sources.tapetide import TapetideError

    error = {
        "tool_error_quota": TapetideError(
            "Tapetide tool 'get_stock_index_memberships' returned an error: Daily quota "
            "exceeded for your plan. Stock not found checks are not performed."),
        "tool_error_rate_limit": TapetideError("returned an error: Rate LIMIT reached"),
        "http_429": _http_429(),
    }[refusal]
    fake = FakeTapetide({DHFL: dhfl(), RELIANCE: error, NEWCO: payload("NEWCO")})
    said: list[str] = []
    result = run(db_session, [DHFL, RELIANCE, NEWCO], fake, progress=said.append)

    assert (result.fetched, result.remaining, result.quota_stopped) == (1, 2, True)
    assert (result.not_found, result.errors) == ([], {})  # never recorded as not found
    assert len(fake.calls) == 2  # no retry, and no call for the stock after it
    assert any("Tapetide quota reached" in m for m in said)
    stored = db_session.scalars(select(Snapshot.entity).where(Snapshot.source == "TAPETIDE"))
    assert list(stored) == [DHFL]
    audit = db_session.scalars(select(DataAudit).where(DataAudit.job == "index_history")
                               .order_by(DataAudit.id.desc())).first()
    assert audit.status == "DEGRADED" and "Tapetide quota reached" in (audit.error or "")

    fake.answers[RELIANCE] = reliance()
    nxt = load_index_history(db_session, [DHFL, RELIANCE, NEWCO], since=SINCE,
                             now=NOW + dt.timedelta(days=1), _mcp_caller=fake, _budget=400)
    assert (nxt.cached, nxt.fetched, nxt.remaining, nxt.quota_stopped) == (1, 2, 0, False)
