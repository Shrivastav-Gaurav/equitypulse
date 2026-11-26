"""Point-in-time membership rule: archived lists primary, Tapetide spells between them."""

import datetime as dt
import json

import pytest
from sqlalchemy import func, select

from equitypulse.db.models import (
    DataAudit,
    IndexCoverage,
    IndexMembership,
    MembershipBracket,
    Security,
    Snapshot,
)
from equitypulse.index_history import OutOfCoverageError, members_on
from equitypulse.membership_merge import (
    MERGED,
    TapetideStatus,
    agreement,
    build_merged,
    merge,
    reconstitution_dates,
)

D = dt.date
L1, L2 = D(2019, 2, 1), D(2020, 7, 25)  # L2 is a Saturday
RECON = [D(2019, 3, 29), D(2019, 9, 30), D(2020, 3, 31), D(2020, 9, 30)]
A, B, C, E, F, G = (f"INE00{c}A01011" for c in "ABCEFG")
DD = "INE00DA01011"


def weekdays(start: dt.date, end: dt.date) -> list[dt.date]:
    return [start + dt.timedelta(n) for n in range((end - start).days + 1)
            if (start + dt.timedelta(n)).weekday() < 5]


DAYS = weekdays(L1, D(2020, 7, 31))
LISTS = {L1: frozenset({A, B, C, F}), L2: frozenset({A, B, DD, F})}


def tap(spells=None, brackets=None, known=()) -> TapetideStatus:
    spells = spells or {}
    brackets = brackets or {}
    return TapetideStatus(spells=spells, brackets=brackets,
                          known=set(known) | set(spells) | set(brackets),
                          covers=(D(2010, 1, 1), D(2026, 11, 25)))


def status_on(outcome, isin: str, day: dt.date) -> str:
    for run in outcome.runs.get(isin, []):
        if run.date_from <= day <= run.date_to:
            return run.status
    return "non"


def test_reconstitutions_are_the_last_trading_day_of_march_and_september():
    days = [d for d in weekdays(D(2024, 3, 1), D(2024, 10, 31)) if d != D(2024, 3, 29)]
    assert reconstitution_dates(days) == [D(2024, 3, 28), D(2024, 9, 30)]


def test_a_listed_stock_tapetide_does_not_know_is_a_member_to_the_next_reconstitution():
    """RELCAPITAL: on the Feb 2019 list, unknown to Tapetide."""
    out = merge(LISTS, tap(), DAYS, RECON)
    assert status_on(out, C, L1) == "member"
    assert status_on(out, C, D(2019, 3, 28)) == "member"
    assert status_on(out, C, D(2019, 3, 29)) == "non"
    assert any(x.isin == C and x.date == L1 and x.kind == "listed_not_tapetide"
               and x.tapetide == "unknown" for x in out.disagreements)


def test_on_both_lists_and_unknown_to_tapetide_is_a_member_throughout():
    out = merge(LISTS, tap(), DAYS, RECON)
    assert {status_on(out, B, d) for d in DAYS if d <= L2} == {"member"}


def test_when_tapetide_agrees_at_both_ends_its_exact_exit_and_rejoin_are_used():
    spells = {A: [(D(2015, 1, 1), D(2019, 6, 3)), (D(2019, 12, 2), None)]}
    out = merge(LISTS, tap(spells), DAYS, RECON)
    assert status_on(out, A, D(2019, 6, 3)) == "member"
    assert status_on(out, A, D(2019, 6, 4)) == "non"
    assert status_on(out, A, D(2019, 12, 2)) == "member"


def test_a_proven_exit_needs_tapetide_to_match_one_list_date():
    # F: on both lists; Tapetide has it to 2019-05-31 then nothing (so it disagrees on L2).
    spells = {F: [(D(2015, 1, 1), D(2019, 5, 31))]}
    out = merge(LISTS, tap(spells), DAYS, RECON)
    assert status_on(out, F, D(2019, 5, 31)) == "member"
    assert status_on(out, F, D(2019, 6, 3)) == "non"
    assert status_on(out, F, L2) == "member"  # the list wins on its own date


def test_a_joiner_unknown_to_tapetide_is_a_member_from_the_last_reconstitution():
    out = merge(LISTS, tap(), DAYS, RECON)
    assert status_on(out, DD, D(2020, 3, 30)) == "non"
    assert status_on(out, DD, D(2020, 3, 31)) == "member"


def test_a_joiner_tapetide_agrees_on_gets_its_exact_join_date():
    out = merge(LISTS, tap({DD: [(D(2020, 1, 15), None)]}), DAYS, RECON)
    assert status_on(out, DD, D(2020, 1, 14)) == "non"
    assert status_on(out, DD, D(2020, 1, 15)) == "member"


def test_a_spell_wholly_between_two_lists_comes_from_tapetide():
    out = merge(LISTS, tap({E: [(D(2019, 5, 1), D(2019, 8, 30))]}), DAYS, RECON)
    assert status_on(out, E, D(2019, 4, 30)) == "non"
    assert status_on(out, E, D(2019, 5, 1)) == "member"
    assert status_on(out, E, D(2019, 9, 2)) == "non"
    assert not [x for x in out.disagreements if x.isin == E]


def test_tapetide_uncertain_dates_stay_uncertain_where_tapetide_agrees():
    spells = {A: [(D(2019, 7, 1), None)]}
    brackets = {A: [(D(2019, 1, 1), D(2019, 6, 30))]}  # join bracket covers L1
    out = merge(LISTS, tap(spells, brackets), DAYS, RECON)
    assert status_on(out, A, L1) == "member"  # list date: the list wins
    assert status_on(out, A, D(2019, 6, 3)) == "uncertain"
    assert status_on(out, A, D(2019, 7, 1)) == "member"
    assert not [x for x in out.disagreements if x.isin == A]


def test_a_tapetide_member_missing_from_a_list_is_not_a_member_that_day_and_is_logged():
    out = merge(LISTS, tap({G: [(D(2018, 1, 1), None)]}), DAYS, RECON)
    assert status_on(out, G, L1) == "non"
    assert status_on(out, G, D(2019, 5, 1)) == "non"  # disagrees at both ends: not trusted
    kinds = {(x.date, x.kind) for x in out.disagreements if x.isin == G}
    assert kinds == {(L1, "tapetide_not_listed"), (L2, "tapetide_not_listed")}


def test_agreement_reports_members_per_source_overlap_and_the_missing():
    t = tap({A: [(D(2015, 1, 1), None)], B: [(D(2015, 1, 1), None)],
             G: [(D(2015, 1, 1), None)]}, known={C})
    rows = {r.date: r for r in agreement(LISTS, t)}
    r = rows[L1]
    assert (r.listed, r.tapetide, r.both) == (4, 3, 2)
    assert r.overlap == pytest.approx(0.5)
    assert dict(r.missing) == {C: "non", F: "unknown"}
    assert r.extra == [G]


# ── stored ────────────────────────────────────────────────────────────────────


NOW = dt.datetime(2026, 11, 28, 6, 0, tzinfo=dt.UTC)


def seed_tapetide(session) -> None:
    for isin in (A, B):
        session.add(Security(isin=isin, symbol=isin[3:6], name=isin, source="T",
                             as_of=D(2026, 1, 1)))
    session.flush()
    session.add(IndexMembership(index_name="NIFTY500", isin=A, date_from=D(2015, 1, 1),
                                date_to=D(2019, 6, 3), source="TAPETIDE"))
    session.add(IndexMembership(index_name="NIFTY500", isin=A, date_from=D(2019, 12, 2),
                                date_to=None, source="TAPETIDE"))
    session.add(MembershipBracket(index_name="NIFTY500", isin=B, date_from=D(2019, 1, 1),
                                  date_to=D(2019, 4, 30), reason="join", source="TAPETIDE"))
    session.add(IndexCoverage(index_name="NIFTY500", source="TAPETIDE",
                              coverage_from=D(2010, 1, 2), answerable_through=D(2026, 11, 25)))
    for isin, payload in ((A, {"data": []}), (B, {"data": []}), (C, {"not_found": "x"})):
        session.add(Snapshot(source="TAPETIDE", endpoint="get_stock_index_memberships",
                             entity=isin, as_of=D(2026, 11, 25), fetched_at=NOW,
                             payload_json=json.dumps(payload), payload_hash=isin))
    session.flush()


def test_tapetide_status_reads_spells_brackets_and_what_was_fetched(db_session):
    seed_tapetide(db_session)
    t = TapetideStatus.from_session(db_session, "NIFTY500")
    assert t(A, D(2019, 6, 3)) == "member" and t(A, D(2019, 6, 4)) == "non"
    assert t(B, D(2019, 2, 1)) == "uncertain" and t(B, D(2019, 5, 1)) == "non"
    assert t(C, D(2019, 2, 1)) == "unknown"  # Tapetide does not know it
    assert t(DD, D(2019, 2, 1)) == "unknown"  # never asked
    assert t(A, D(2009, 1, 1)) == "unknown"  # before Tapetide's coverage


def test_a_fetched_response_with_spells_not_yet_stored_is_unknown_not_non_member(db_session):
    """DHFL: fetched by the probe, not yet processed by the run, so no rows are stored."""
    seed_tapetide(db_session)
    spell = {"index_slug": "nifty-500", "member_since": "2011-10-10",
             "member_through": "2020-06-25", "current": False}
    db_session.add(Snapshot(source="TAPETIDE", endpoint="get_stock_index_memberships",
                            entity=DD, as_of=D(2026, 11, 25), fetched_at=NOW,
                            payload_json=json.dumps({"data": [spell]}), payload_hash="dd"))
    db_session.flush()
    t = TapetideStatus.from_session(db_session, "NIFTY500")
    assert t(DD, D(2019, 2, 1)) == "unknown"


def test_build_merged_stores_rows_coverage_and_one_audit_row_per_disagreement(db_session):
    seed_tapetide(db_session)
    symbols = {L1: {A: "AAA", B: "BBB", C: "RELCAPITAL", F: "FFF"},
               L2: {A: "AAA", B: "BBB", DD: "DDD", F: "FFF"}}
    result = build_merged(db_session, symbols, DAYS, RECON, now=NOW)
    db_session.commit()

    got = members_on(db_session, "NIFTY500", D(2019, 3, 1), source=MERGED)
    assert C in got.members and A in got.members
    assert A not in members_on(db_session, "NIFTY500", D(2019, 7, 1), source=MERGED).members
    with pytest.raises(OutOfCoverageError):
        members_on(db_session, "NIFTY500", D(2018, 12, 31), source=MERGED)
    assert db_session.get(Security, C) is not None  # listed ISINs get a minimal security

    rows = db_session.scalars(select(DataAudit).where(
        DataAudit.job == "membership_disagreement")).all()
    assert len(rows) == len(result.disagreements) > 0
    assert {r.as_of for r in rows} <= {L1, L2}
    assert any("RELCAPITAL" in (r.error or "") for r in rows)

    before = db_session.scalar(select(func.count()).select_from(IndexMembership).where(
        IndexMembership.source == MERGED))
    build_merged(db_session, symbols, DAYS, RECON, now=NOW)
    db_session.commit()
    assert db_session.scalar(select(func.count()).select_from(IndexMembership).where(
        IndexMembership.source == MERGED)) == before
    assert db_session.scalar(select(func.count()).select_from(IndexMembership).where(
        IndexMembership.source == "TAPETIDE")) == 2  # Tapetide's own rows untouched
