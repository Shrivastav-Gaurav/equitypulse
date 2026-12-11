"""Cash dividends from NSE corporate actions, and total-return forward returns (audit fix 1)."""

import datetime as dt

import pandas as pd
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from equitypulse.db.models import Dividend, Security
from equitypulse.dividends import (
    dividends_for,
    load_dividends,
    total_return_index,
    with_dividends,
)
from equitypulse.snapshots import store_snapshot
from equitypulse.sources.nse_actions import parse_dividend_amount, parse_dividends

D = dt.date(2026, 1, 1)


@pytest.mark.parametrize(("subject", "amount"), [
    ("Dividend - Rs 5 Per Share", 5.0),
    ("Interim Dividend - Re 0.50 Per Share", 0.5),
    ("Annual General Meeting/Dividend- Rs 7.75 Per Share", 7.75),
    ("Annual General Meeting/Dividend Rs 2/- Per Share", 2.0),
    ("Dividend - Rs 6 Per Sh", 6.0),
    ("Interim Dividend Rs - 3 Per Share", 3.0),
    ("Interim Dividend Rs - Rs 4 Per Share", 4.0),
    ("Interim Div - Rs 2 Per Share", 2.0),
    ("Interim Divdend - Rs 1.5 Per Share", 1.5),
    ("Interim Dividend - 8 Per Share", 8.0),
    ("Interim Dividend - Rs 10 Per Share (Purpose Revised)", 10.0),
    # several dividends in one record are summed
    ("Annual General Meeting/Dividend - Rs 8 Per Share/Special Dividend - Rs 3 Per Share", 11.0),
    ("Dividend - Rs 6.75 Per Share & Special Dividend Rs 2 Per Share", 8.75),
    ("Interim Dividend - Rs 5 Per Share Special Dividend - Rs 6 Per Share", 11.0),
    # spellings seen 2018-2025 without "per share"
    ("Annual General Meeting/Dividend Rs - 2.40/ Per Share", 2.4),
    ("Interim Dividend - Rs 4 Share", 4.0),
    ("Annual General Meeting/Dividend - Rs 1.30 Per", 1.3),
    ("Annual General Meeting/Dividend Rs 2.70/-", 2.7),
    ("Annual General Meeting/ Dividend - Re 1.15", 1.15),
    ("Dividend Rs 48 Per Eq Sh", 48.0),
    ("Interim Dividend - Re 1 Pr Sh", 1.0),
    ("Dividend - Rs 0 .70 Per Share", 0.7),
    ("Annual General Meeting/Dividend - R E 1 Per Share", 1.0),
    ("Annual General Meeting /Dividend - 1 Rs Per Share", 1.0),
    # no amount, or a percentage: never guessed
    ("Interim Dividend - Rs Per 0.50 Share", None),
    ("Dividend 50%", None),
    ("Interim Dividend", None),
    ("Annual General Meeting/Dividend - Rs Per Share", None),
    # not a dividend
    ("Face Value Split (Sub-Division) - From Rs 10/- Per Share To Rs 2/- Per Share", None),
    ("Annual General Meeting", None),
])
def test_parse_dividend_amount(subject: str, amount: float | None) -> None:
    got = parse_dividend_amount(subject)
    assert got == (pytest.approx(amount) if amount is not None else None)


def _row(symbol: str, isin: str, ex: str, subject: str, series: str = "EQ") -> dict:
    return {"symbol": symbol, "isin": isin, "series": series, "exDate": ex, "subject": subject}


ROWS = [
    _row("ITC", "INE154A01025", "28-May-2024",
         "Annual General Meeting/Dividend - Rs 7.50 Per Share"),
    _row("ITC", "INE154A01025", "08-Feb-2024", "Interim Dividend - Rs 6.25 Per Share"),
    _row("COALINDIA", "INE522F01014", "20-Feb-2024", "Interim Dividend - Rs 5.25 Per Share"),
    _row("INFY", "INE009A01021", "31-May-2024",
         "Dividend - Rs 20 Per Share/Special Dividend - Rs 8 Per Share"),
    _row("INFY", "INE009A01021", "25-Oct-2024", "Interim Dividend"),  # no amount
    _row("INDIGRID", "INE219X23014", "10-Feb-2024",
         "Distribution - Rs 3.55 Per Unit Consists Of Rs 1 Per Unit As Dividend", series="IV"),
    _row("ITC", "INE154A01025", "12-Mar-2024", "Face Value Split (Sub-Division) - From Rs 10/- "
         "Per Share To Rs 1/- Per Share"),
]


def test_parse_dividends_keeps_equity_series_and_counts_the_unparsed() -> None:
    got, unparsed = parse_dividends(ROWS)
    assert [(d.symbol, d.ex_date, d.amount) for d in got] == [
        ("ITC", dt.date(2024, 5, 28), 7.5), ("ITC", dt.date(2024, 2, 8), 6.25),
        ("COALINDIA", dt.date(2024, 2, 20), 5.25), ("INFY", dt.date(2024, 5, 31), 28.0)]
    assert unparsed == 1  # INFY's interim without an amount; InvIT units are not equity


def _seed(session: Session) -> None:
    for isin, symbol in [("INE154A01025", "ITC"), ("INE522F01014", "COALINDIA"),
                         ("INE009A01021", "INFY")]:
        session.add(Security(isin=isin, symbol=symbol, name=symbol, status="ACTIVE",
                             source="T", as_of=D))
    session.flush()
    for entity in ("2024-01-01..2024-12-31", "2024-01-01..2024-06-30"):  # overlapping fetches
        store_snapshot(session, source="NSE", endpoint="corporates-corporateActions",
                       entity=entity, as_of=D, payload=ROWS)


def test_load_reads_stored_snapshots_and_is_idempotent(db_session: Session) -> None:
    _seed(db_session)
    first = load_dividends(db_session)
    stored = {(d.isin, d.ex_date, d.amount) for d in db_session.scalars(select(Dividend))}
    assert stored == {("INE154A01025", dt.date(2024, 5, 28), 7.5),
                      ("INE154A01025", dt.date(2024, 2, 8), 6.25),
                      ("INE522F01014", dt.date(2024, 2, 20), 5.25),
                      ("INE009A01021", dt.date(2024, 5, 31), 28.0)}
    assert first.inserted == 4 and first.unparsed == 1
    again = load_dividends(db_session)
    assert again.inserted == 0 and again.already_present == 4
    assert db_session.scalar(select(Dividend).limit(1)).source == "NSE_CORP_ACTIONS"


def test_dividends_for_reads_nothing_after_the_end(db_session: Session) -> None:
    _seed(db_session)
    load_dividends(db_session)
    assert dividends_for(db_session, ["INE154A01025"], dt.date(2024, 3, 31)) == [
        (dt.date(2024, 2, 8), 6.25)]


def _prices(dates: list[str], close: list[float], factor: list[float]) -> pd.DataFrame:
    return pd.DataFrame({"date": [dt.date.fromisoformat(d) for d in dates],
                         "close": close, "factor": factor})


def test_dividend_lands_on_the_ex_date_on_the_adjusted_basis() -> None:
    # A 1:10 split after the dividend: earlier closes carry factor 0.1, so the Rs 6.25 paid on
    # the old basis is Rs 0.625 on today's.
    df = _prices(["2024-02-07", "2024-02-08", "2024-03-12"], [40.0, 39.5, 4.0],
                 [0.1, 0.1, 1.0])
    div = with_dividends(df, [(dt.date(2024, 2, 8), 6.25)])
    assert list(div) == pytest.approx([0.0, 0.625, 0.0])


def test_a_dividend_on_a_day_without_a_trade_moves_to_the_next_trade() -> None:
    df = _prices(["2024-02-16", "2024-02-21"], [400.0, 395.0], [1.0, 1.0])
    div = with_dividends(df, [(dt.date(2024, 2, 20), 5.25), (dt.date(2023, 1, 1), 9.0)])
    assert list(div) == pytest.approx([0.0, 5.25])  # one before the first bar is dropped


def test_total_return_reinvests_on_the_ex_date() -> None:
    close = pd.Series([100.0, 90.0, 99.0])
    div = pd.Series([0.0, 10.0, 0.0])
    tr = total_return_index(close, div)
    # day 1: (90 + 10) / 100 = 1.0; day 2: 99 / 90 = 1.1
    assert list(tr) == pytest.approx([1.0, 1.0, 1.1])
    assert tr.iloc[-1] / tr.iloc[0] - 1 == pytest.approx(0.10)
    assert close.iloc[-1] / close.iloc[0] - 1 == pytest.approx(-0.01)


def test_a_reload_corrects_an_amount_the_parser_now_reads_differently(db_session: Session) -> None:
    _seed(db_session)
    load_dividends(db_session)
    row = db_session.scalar(select(Dividend).where(Dividend.isin == "INE009A01021"))
    row.amount = 8.0  # as an earlier parser read only the special dividend
    db_session.flush()
    again = load_dividends(db_session)
    assert again.corrected == 1 and again.inserted == 0
    assert db_session.get(Dividend, row.id).amount == 28.0
