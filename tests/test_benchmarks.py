"""Benchmark total-return indices from niftyindices.com (Nifty 500 TRI, Nifty500 Value 50 TRI).

Fixtures are responses recorded on 2026-12-02 for 1-4 Jan 2019 (tests/fixtures/niftyindices)."""

import datetime as dt

import pytest
from sqlalchemy import func, select

from equitypulse.benchmarks import (
    LAUNCH_DATES,
    back_calculated_note,
    benchmark_tri,
    load_benchmarks,
)
from equitypulse.db.models import DataAudit, IndexLevel, Snapshot
from equitypulse.sources.indices import (
    BENCHMARKS,
    PRICE_ENDPOINT,
    TRI_ENDPOINT,
    parse_niftyindices,
)
from equitypulse.sources.nse import NseFormatError
from tests.conftest import FIXTURES

NOW = dt.datetime(2026, 12, 2, 10, 0, tzinfo=dt.UTC)
START, END = dt.date(2019, 1, 1), dt.date(2019, 1, 4)
KEYS = {"NIFTY 500": "nifty500", "NIFTY500 Value 50": "nifty500value50"}


def recorded(endpoint: str, name: str) -> str:
    tag = "tri" if endpoint == TRI_ENDPOINT else "price"
    path = FIXTURES / "niftyindices" / f"{tag}_{KEYS[name]}_20190101_20190104.json"
    return path.read_text(encoding="utf-8")


def fake_fetch(endpoint: str, name: str, start: dt.date, end: dt.date) -> str:
    assert (start, end) == (START, END)
    return recorded(endpoint, name)


def test_parse_reads_tri_and_price_closes_by_date():
    tri = parse_niftyindices(recorded(TRI_ENDPOINT, "NIFTY 500"), TRI_ENDPOINT)
    assert tri[dt.date(2019, 1, 4)] == 13428.43 and len(tri) == 4
    price = parse_niftyindices(recorded(PRICE_ENDPOINT, "NIFTY500 Value 50"), PRICE_ENDPOINT)
    assert price[dt.date(2019, 1, 4)] == 4277.90


def test_parse_refuses_a_page_that_is_not_data():
    with pytest.raises(NseFormatError, match="not JSON"):
        parse_niftyindices("<!DOCTYPE html><html>", TRI_ENDPOINT)
    with pytest.raises(NseFormatError, match="TotalReturnsIndex"):
        parse_niftyindices('[{"Date": "04 Jan 2019", "TotalReturnsIndex": "-"}]', TRI_ENDPOINT)


def _seed_nse_closes(session):
    """The NSE daily file already gave Nifty 500 price closes (no TRI) for these days."""
    price = parse_niftyindices(recorded(PRICE_ENDPOINT, "NIFTY 500"), PRICE_ENDPOINT)
    for day, close in price.items():
        session.add(IndexLevel(index_name="NIFTY500", date=day, close=close, tri_close=None,
                               source="NSE_INDICES"))
    session.commit()


def test_load_fills_tri_on_nse_rows_and_adds_value_50_rows(db_session):
    _seed_nse_closes(db_session)
    result = load_benchmarks(db_session, START, END, fetch=fake_fetch, now=NOW)
    n500 = db_session.get(IndexLevel, ("NIFTY500", dt.date(2019, 1, 4)))
    assert (n500.close, n500.tri_close, n500.source) == (9054.90, 13428.43, "NSE_INDICES")
    v50 = db_session.get(IndexLevel, ("NIFTY500VALUE50", dt.date(2019, 1, 4)))
    assert (v50.close, v50.tri_close, v50.source) == (4277.90, 6233.40, "NIFTYINDICES")
    by = {r.index_name: r for r in result.indices}
    assert (by["NIFTY500"].tri_filled, by["NIFTY500"].added) == (4, 0)
    assert (by["NIFTY500VALUE50"].tri_filled, by["NIFTY500VALUE50"].added) == (0, 4)
    assert by["NIFTY500VALUE50"].first == dt.date(2019, 1, 1)
    assert by["NIFTY500"].close_mismatches == 0
    pages = db_session.scalar(select(func.count()).select_from(Snapshot).where(
        Snapshot.source == "NIFTYINDICES"))
    assert pages == 4  # TRI and price for each index, raw


def test_rerunning_changes_nothing(db_session):
    _seed_nse_closes(db_session)
    load_benchmarks(db_session, START, END, fetch=fake_fetch, now=NOW)
    again = load_benchmarks(db_session, START, END, fetch=fake_fetch, now=NOW)
    assert all(r.tri_filled == r.added == 0 for r in again.indices)
    assert db_session.scalar(select(func.count()).select_from(IndexLevel)) == 8


def test_a_different_tri_or_close_is_counted_and_the_stored_value_kept(db_session):
    _seed_nse_closes(db_session)
    load_benchmarks(db_session, START, END, fetch=fake_fetch, now=NOW)
    row = db_session.get(IndexLevel, ("NIFTY500", dt.date(2019, 1, 4)))
    row.close, row.tri_close = 9000.0, 13000.0
    db_session.commit()
    result = load_benchmarks(db_session, START, END, fetch=fake_fetch, now=NOW)
    n500 = next(r for r in result.indices if r.index_name == "NIFTY500")
    assert (n500.close_mismatches, n500.tri_conflicts) == (1, 1)
    assert db_session.get(IndexLevel, ("NIFTY500", dt.date(2019, 1, 4))).tri_close == 13000.0


def test_an_empty_or_failed_index_marks_the_run_degraded(db_session):
    def fetch(endpoint, name, start, end):
        return "[]" if name == "NIFTY500 Value 50" else recorded(endpoint, name)

    result = load_benchmarks(db_session, START, END, fetch=fetch, now=NOW)
    assert "NIFTY500VALUE50" in result.failed
    status = db_session.scalar(select(DataAudit.status).where(DataAudit.job == "benchmarks"))
    assert status == "DEGRADED"


def test_the_benchmarks_are_the_two_named_in_the_hypotheses():
    assert BENCHMARKS == {"NIFTY500": "NIFTY 500", "NIFTY500VALUE50": "NIFTY500 Value 50"}


# ── reading benchmarks for reports ────────────────────────────────────────────


def _levels(session, name, days, base):
    for i, day in enumerate(days):
        session.add(IndexLevel(index_name=name, date=day, close=base + i, tri_close=2 * base + i,
                               source="T"))
    session.commit()


AROUND_LAUNCH = [dt.date(2018, 10, 22), dt.date(2018, 10, 23), dt.date(2018, 10, 24),
                 dt.date(2018, 10, 25)]


def test_value_50_always_comes_with_nifty_500_tri_and_its_pre_launch_days_flagged(db_session):
    _levels(db_session, "NIFTY500", AROUND_LAUNCH, 9000.0)
    _levels(db_session, "NIFTY500VALUE50", AROUND_LAUNCH, 4000.0)
    frame = benchmark_tri(db_session, AROUND_LAUNCH[0], AROUND_LAUNCH[-1],
                          names=("NIFTY500VALUE50",))
    assert list(frame.columns) == ["NIFTY500", "NIFTY500VALUE50", "NIFTY500VALUE50_back_calculated"]
    assert frame["NIFTY500VALUE50_back_calculated"].tolist() == [True, True, False, False]
    assert frame.loc[dt.date(2018, 10, 24), "NIFTY500"] == 18002.0


def test_the_report_note_names_the_back_calculated_span_only_when_the_window_has_one():
    note = back_calculated_note("NIFTY500VALUE50", dt.date(2018, 1, 1), dt.date(2019, 12, 31))
    assert "back-calculated" in note and "2018-01-01" in note and "2018-10-23" in note
    assert "2018-10-24" in note
    assert back_calculated_note("NIFTY500VALUE50", dt.date(2019, 1, 1),
                                dt.date(2025, 11, 1)) is None
    assert back_calculated_note("NIFTY500", dt.date(2018, 1, 1), dt.date(2019, 1, 1)) is None


def test_a_benchmark_day_without_tri_fails_loudly(db_session):
    _levels(db_session, "NIFTY500", AROUND_LAUNCH[:2], 9000.0)
    db_session.add(IndexLevel(index_name="NIFTY500", date=AROUND_LAUNCH[2], close=9100.0,
                              tri_close=None, source="T"))
    db_session.commit()
    with pytest.raises(ValueError, match="no TRI"):
        benchmark_tri(db_session, AROUND_LAUNCH[0], AROUND_LAUNCH[2])


def test_launch_dates_are_nses():
    assert LAUNCH_DATES["NIFTY500VALUE50"] == dt.date(2018, 10, 24)


def test_an_extra_index_can_be_loaded_by_name(db_session):
    def fetch(endpoint, name, start, end):
        assert name == "NIFTY200 MOMENTUM 30"
        return recorded(endpoint, "NIFTY500 Value 50")  # any recorded page will do

    result = load_benchmarks(db_session, START, END, fetch=fetch, now=NOW,
                             indices={"NIFTY200MOMENTUM30": "NIFTY200 MOMENTUM 30"})
    assert [r.index_name for r in result.indices] == ["NIFTY200MOMENTUM30"]
    assert db_session.get(IndexLevel, ("NIFTY200MOMENTUM30", dt.date(2019, 1, 4))).tri_close


def test_momentum_30_before_its_launch_is_flagged_back_calculated():
    note = back_calculated_note("NIFTY200MOMENTUM30", dt.date(2019, 5, 31), dt.date(2025, 11, 28))
    assert note is not None and "2020-08-25" in note
