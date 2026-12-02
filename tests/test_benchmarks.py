"""Benchmark total-return indices from niftyindices.com (Nifty 500 TRI, Nifty500 Value 50 TRI).

Fixtures are responses recorded on 2026-12-02 for 1-4 Jan 2019 (tests/fixtures/niftyindices)."""

import datetime as dt

import pytest
from sqlalchemy import func, select

from equitypulse.benchmarks import load_benchmarks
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
