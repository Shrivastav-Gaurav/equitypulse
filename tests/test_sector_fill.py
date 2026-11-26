"""Sectors for former members, from the archived lists' Industry column."""

import datetime as dt
import json

from sqlalchemy import select

from equitypulse.db.models import DataAudit, Security, Snapshot
from equitypulse.sector_fill import fill_sectors
from equitypulse.sources.indices import IndexConstituent, load_archived_constituents

D = dt.date
OLD, NEW = D(2019, 2, 1), D(2026, 10, 9)


def c(isin: str, industry: str, symbol: str = "") -> IndexConstituent:
    return IndexConstituent(isin=isin, symbol=symbol or isin[3:7], name=isin, industry=industry)


def isin(n: int) -> str:
    return f"INE{n:04d}A0101"


def sec(session, i: str, sector: str | None = None) -> None:
    session.add(Security(isin=i, symbol=i[3:7], name=i, sector=sector, industry=sector,
                         source="T", as_of=D(2026, 1, 1)))


def lists() -> dict[dt.date, list[IndexConstituent]]:
    # Six stocks seen under both taxonomies: "PHARMA" -> Healthcare (6/6),
    # "CONSUMER GOODS" splits (3 FMCG, 3 Consumer Durables): ambiguous.
    old = [c(isin(n), "PHARMA") for n in range(1, 7)]
    old += [c(isin(n), "CONSUMER GOODS") for n in range(7, 13)]
    new = [c(isin(n), "Healthcare") for n in range(1, 7)]
    new += [c(isin(n), "Fast Moving Consumer Goods") for n in range(7, 10)]
    new += [c(isin(n), "Consumer Durables") for n in range(10, 13)]
    # Former members, only on the old list.
    old += [c(isin(20), "PHARMA"), c(isin(21), "CONSUMER GOODS"),
            c(isin(22), "IT")]
    # On the old list under a label that is also a new-taxonomy label (case differs).
    old += [c(isin(23), "CAPITAL GOODS")]
    new += [c(isin(30), "Capital Goods"), c(isin(31), "Information Technology")]
    return {OLD: old, NEW: new}


def test_former_members_get_the_new_taxonomy_label_where_the_mapping_is_unambiguous(db_session):
    for i in (20, 21, 22, 23):
        sec(db_session, isin(i))
    sec(db_session, isin(30), "Capital Goods")
    db_session.flush()

    result = fill_sectors(db_session, lists(), [isin(i) for i in (20, 21, 22, 23, 30)])

    assert db_session.get(Security, isin(20)).sector == "Healthcare"
    assert db_session.get(Security, isin(23)).sector == "Capital Goods"  # same label, new case
    assert db_session.get(Security, isin(21)).sector is None  # CONSUMER GOODS is ambiguous
    assert db_session.get(Security, isin(22)).sector is None  # IT: never seen in both
    assert result.filled == 2 and sorted(result.unknown) == [isin(21), isin(22)]
    assert result.mapping["PHARMA"] == "Healthcare"
    assert "CONSUMER GOODS" not in result.mapping
    assert db_session.get(Security, isin(30)).sector == "Capital Goods"  # untouched
    assert result.already == 1
    audit = db_session.scalars(select(DataAudit).where(DataAudit.job == "sector_fill")).all()
    assert audit[-1].rows_written == 2 and audit[-1].anomaly_count == 2


def test_the_latest_list_containing_the_stock_decides(db_session):
    sec(db_session, isin(40))
    db_session.flush()
    later = {D(2018, 10, 4): [c(isin(40), "Capital Goods")],
             D(2022, 5, 4): [c(isin(40), "Construction")], NEW: [c(isin(41), "Construction"),
                                                                 c(isin(42), "Capital Goods")]}
    fill_sectors(db_session, later, [isin(40)])
    assert db_session.get(Security, isin(40)).sector == "Construction"


CSV = ("Company Name,Industry,Symbol,Series,ISIN Code\n"
       "Reliance Capital Ltd.,FINANCIAL SERVICES,RELCAPITAL,EQ,INE013A01015\n")


def test_archived_constituents_keep_the_raw_csv_and_the_industry(db_session):
    calls: list[str] = []

    def fetch(url: str) -> str:
        calls.append(url)
        return CSV

    captures = [("20190201175107", "http://niftyindices.com/IndexConstituent/x.csv")]
    first = load_archived_constituents(db_session, captures=captures, fetch=fetch)
    again = load_archived_constituents(db_session, captures=captures, fetch=fetch)
    assert first == again and len(calls) == 1
    (row,) = first[D(2019, 2, 1)]
    assert (row.symbol, row.industry) == ("RELCAPITAL", "FINANCIAL SERVICES")
    snap = db_session.scalar(select(Snapshot).where(Snapshot.endpoint == "ind_nifty500list_csv"))
    assert json.loads(snap.payload_json)["csv"] == CSV


def test_every_capture_is_fetched_before_anything_is_written(db_session):
    """A write transaction held open across slow fetches locks out other jobs' writers."""
    from sqlalchemy import func

    seen: list[int] = []

    def fetch(url: str) -> str:
        seen.append(db_session.scalar(select(func.count()).select_from(Snapshot)))
        return CSV

    load_archived_constituents(db_session, fetch=fetch, captures=[
        ("20190201175107", "http://x/a.csv"), ("20200725142023", "http://x/b.csv")])
    assert seen == [0, 0]
    assert db_session.scalar(select(func.count()).select_from(Snapshot)) == 2


def test_an_earlier_symbol_only_snapshot_is_not_mistaken_for_the_full_capture(db_session):
    from equitypulse.snapshots import store_snapshot

    store_snapshot(db_session, source="WAYBACK", endpoint="ind_nifty500list",
                   entity="20190201175107", as_of=D(2019, 2, 1),
                   payload={"INE013A01015": "RELCAPITAL"})
    calls: list[str] = []
    load_archived_constituents(
        db_session, captures=[("20190201175107", "http://x/y.csv")],
        fetch=lambda url: calls.append(url) or CSV)
    assert len(calls) == 1
