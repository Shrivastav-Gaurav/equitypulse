"""AMFI half-yearly average market-cap lists: the T19 candidate source."""

import datetime as dt
import io

import openpyxl
import pytest
from sqlalchemy import func, select

from equitypulse.db.models import IndexMembership, IsinLink, Security, Snapshot
from equitypulse.index_history import history_candidates
from equitypulse.sources.amfi import (
    LISTS,
    AmfiParseError,
    load_ranks,
    parse_pdf_lines,
    parse_xlsx,
)

NOW = dt.datetime(2026, 11, 25, 6, 0, tzinfo=dt.UTC)


def workbook(*rows, title=True) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    if title:
        ws.append(["Average Market Capitalization of listed companies during the six months"])
    ws.append(["Sr. No.", "Company name", "ISIN", "BSE Symbol", "BSE 6 month Avg Total Market Cap"])
    for r in rows:
        ws.append(list(r))
    ws.append(["Note: market cap in Rs. crore"])
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def test_xlsx_rank_is_the_serial_number_and_title_and_notes_are_skipped():
    content = workbook((1, "Reliance", "INE002A01018", "RELIANCE", 1.9e6),
                       (2, "HDFC Bank", "INE040A01034", "HDFCBANK", 1.4e6))
    assert parse_xlsx(content).ranks == {"INE002A01018": 1, "INE040A01034": 2}


def test_xlsx_without_a_title_row_parses_too():
    assert parse_xlsx(workbook((1, "R", "INE002A01018", "R", 1.0), title=False)).ranks == {
        "INE002A01018": 1
    }


def test_rows_without_an_isin_are_skipped_but_keep_their_serial():
    parsed = parse_xlsx(workbook((1, "R", "INE002A01018", "R", 1.0),
                                 (2, "Unlisted Co", "NA          ", "", 1.0),
                                 (3, "Other Unlisted", "NA", "", 1.0),
                                 (4, "H", "INE040A01034", "H", 1.0)))
    assert parsed.ranks == {"INE002A01018": 1, "INE040A01034": 4}
    assert parsed.serials == [1, 2, 3, 4]
    assert parsed.no_isin == 2


def test_a_list_with_skipped_no_isin_rows_passes_the_completeness_check(db_session):
    lists = {dt.date(2019, 12, 31): "https://example.invalid/a.xlsx"}
    content = workbook((1, "R", "INE002A01018", "R", 1.0), (2, "U", "NA", "", 1.0),
                       (3, "H", "INE040A01034", "H", 1.0))
    ranks = load_ranks(db_session, lists=lists, fetch=lambda _u: content, min_rows=3, now=NOW)
    assert ranks[dt.date(2019, 12, 31)] == {"INE002A01018": 1, "INE040A01034": 3}


def test_xlsx_without_an_isin_column_fails_loudly():
    wb = openpyxl.Workbook()
    wb.active.append(["Sr. No.", "Company name"])
    out = io.BytesIO()
    wb.save(out)
    with pytest.raises(AmfiParseError):
        parse_xlsx(out.getvalue())


def test_pdf_lines_take_the_leading_serial_and_the_isin():
    lines = [
        "Sr. No. Company name ISIN BSE Symbol",
        "1 Reliance Industries Ltd INE002A01018 RELIANCE 1,912,345.12",
        "778 Gensol Engineering Limited INE06H201014 GENSOL 3,309.23",
        "Page 3 of 90",
    ]
    assert parse_pdf_lines(lines).ranks == {"INE002A01018": 1, "INE06H201014": 778}


def test_the_list_set_spans_dec_2018_to_jun_2026_every_half_year():
    ends = sorted(LISTS)
    assert ends[0] == dt.date(2018, 12, 31) and ends[-1] == dt.date(2026, 6, 30)
    assert len(ends) == 16


def test_load_ranks_snapshots_each_list_and_reuses_it(db_session):
    calls: list[str] = []

    def fetch(url: str) -> bytes:
        calls.append(url)
        return workbook((1, "R", "INE002A01018", "R", 1.0))

    lists = {dt.date(2025, 6, 30): "https://example.invalid/a.xlsx"}
    first = load_ranks(db_session, lists=lists, fetch=fetch, min_rows=1, now=NOW)
    again = load_ranks(db_session, lists=lists, fetch=fetch, min_rows=1, now=NOW)
    assert first == again == {dt.date(2025, 6, 30): {"INE002A01018": 1}}
    assert len(calls) == 1
    n = db_session.scalar(
        select(func.count()).select_from(Snapshot).where(Snapshot.source == "AMFI")
    )
    assert n == 1


def test_a_truncated_list_fails_loudly(db_session):
    lists = {dt.date(2025, 6, 30): "https://example.invalid/a.xlsx"}
    content = workbook((1, "R", "INE002A01018", "R", 1.0), (3, "H", "INE040A01034", "H", 1.0))
    with pytest.raises(AmfiParseError):
        load_ranks(db_session, lists=lists, fetch=lambda _u: content, min_rows=2, now=NOW)


def _security(session, isin, symbol):
    session.add(Security(isin=isin, symbol=symbol, name=symbol, series="EQ", status="ACTIVE",
                         source="T", as_of=dt.date(2026, 11, 1)))


def test_candidates_are_current_members_plus_ranked_names_one_isin_per_chain(db_session):
    _security(db_session, "INE002A01018", "RELIANCE")
    _security(db_session, "INE111A01011", "OLDCO")
    _security(db_session, "INE111A01029", "OLDCO")
    db_session.flush()
    db_session.add(IndexMembership(index_name="NIFTY500", isin="INE002A01018",
                                   date_from=dt.date(2026, 11, 1), date_to=None,
                                   source="NIFTYINDICES"))
    db_session.add(IsinLink(old_isin="INE111A01011", new_isin="INE111A01029",
                            effective_date=dt.date(2022, 1, 3), reason="T", source="T"))
    db_session.flush()
    ranks = {
        dt.date(2019, 6, 30): {"INE111A01011": 640, "INE999Z01011": 901},
        dt.date(2023, 6, 30): {"INE111A01029": 700, "INE222B01012": 899},
    }
    assert history_candidates(db_session, ranks, max_rank=900) == [
        "INE002A01018", "INE111A01029", "INE222B01012",
    ]


def test_pdf_lines_count_na_rows_as_serials_only():
    lines = ["1 Reliance INE002A01018 RELIANCE 1.0", "2 Unlisted Co NA 5.0",
             "3 NATIONAL ALUMINIUM INE139A01034 NATIONALUM 4.0"]
    parsed = parse_pdf_lines(lines)
    assert parsed.ranks == {"INE002A01018": 1, "INE139A01034": 3}
    assert (parsed.serials, parsed.no_isin) == ([1, 2, 3], 1)
