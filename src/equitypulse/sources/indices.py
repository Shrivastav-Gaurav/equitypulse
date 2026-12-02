"""Nifty index constituent CSV downloads from niftyindices.com.

The URL pattern (verified 2026-11-11):
  https://niftyindices.com/IndexConstituent/ind_nifty500list.csv
  https://niftyindices.com/IndexConstituent/ind_nifty50list.csv
  ...etc.

Each CSV has columns: Company Name, Industry, Symbol, Series, ISIN Code
"""

import csv
import datetime as dt
import io
import re
import time
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

import httpx
from pydantic import BaseModel, ConfigDict

from equitypulse.sources.nse import BROWSER_HEADERS, RETRYABLE_STATUS, NseFetchError, NseFormatError

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

_BASE_URL = "https://niftyindices.com/IndexConstituent"

# Map index name to file name on niftyindices.com.
INDEX_FILES = {
    "NIFTY500": "ind_nifty500list.csv",
    "NIFTY50": "ind_nifty50list.csv",
    "NIFTY100": "ind_nifty100list.csv",
    "NIFTY200": "ind_nifty200list.csv",
    "NIFTYMIDCAP150": "ind_niftymidcap150list.csv",
    "NIFTYSMALLCAP250": "ind_niftysmallcap250list.csv",
}

SOURCE = "NIFTYINDICES"
_ISIN_RE = re.compile(r"^IN[A-Z0-9]{10}$")


class IndexConstituent(BaseModel):
    model_config = ConfigDict(frozen=True)

    isin: str
    symbol: str
    name: str
    industry: str | None


def fetch_index_csv(
    index_name: str,
    *,
    attempts: int = 3,
    backoff_seconds: float = 2.0,
    sleep: Callable[[float], None] = time.sleep,
) -> str:
    """Return raw CSV text for the given index."""
    filename = INDEX_FILES.get(index_name)
    if filename is None:
        raise ValueError(f"Unknown index: {index_name!r}")
    url = f"{_BASE_URL}/{filename}"
    own_client = True
    http = httpx.Client(headers=BROWSER_HEADERS, timeout=30.0)
    try:
        last_problem = ""
        for attempt in range(1, attempts + 1):
            try:
                response = http.get(url, headers=BROWSER_HEADERS)
            except httpx.TransportError as exc:
                last_problem = f"network error: {exc.__class__.__name__}"
            else:
                if response.status_code == 200:
                    return response.text
                if response.status_code not in RETRYABLE_STATUS:
                    raise NseFetchError(
                        f"niftyindices.com {index_name} returned HTTP {response.status_code}"
                    )
                last_problem = f"HTTP {response.status_code}"
            if attempt < attempts:
                sleep(backoff_seconds * 2 ** (attempt - 1))
        raise NseFetchError(
            f"niftyindices.com {index_name} failed after {attempts} attempts ({last_problem})"
        )
    finally:
        if own_client:
            http.close()


def parse_index_csv(text: str, index_name: str) -> list[IndexConstituent]:
    """Parse a niftyindices.com constituent CSV. Raises NseFormatError on bad data."""
    text = text.strip()
    if not text:
        raise NseFormatError(f"{index_name} constituent CSV is empty")
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        raise NseFormatError(f"{index_name} constituent CSV has no headers")
    fields = {f.strip() for f in reader.fieldnames}
    if "ISIN Code" not in fields:
        raise NseFormatError(f"{index_name} constituent CSV missing 'ISIN Code' column")
    rows: list[IndexConstituent] = []
    seen: set[str] = set()
    for raw in reader:
        row = {k.strip(): (v.strip() if v else "") for k, v in raw.items()}
        isin = row.get("ISIN Code", "")
        if not _ISIN_RE.match(isin):
            continue  # blank, malformed, or an NSE placeholder such as DUM545A01024 (DUMMYHEG)
        if isin in seen:
            raise NseFormatError(f"{index_name} constituent CSV duplicate ISIN: {isin}")
        seen.add(isin)
        rows.append(
            IndexConstituent(
                isin=isin,
                symbol=row.get("Symbol", ""),
                name=row.get("Company Name", ""),
                industry=row.get("Industry") or None,
            )
        )
    if not rows:
        raise NseFormatError(f"{index_name} constituent CSV is empty")
    return rows


# ── daily index closes ────────────────────────────────────────────────────────
# NSE's end-of-day file of every index, one per trading day, verified 2026-11-25 from
# 2018-04-02 to 2026-11-20:
#   https://nsearchives.nseindia.com/content/indices/ind_close_all_DDMMYYYY.csv
# Columns: Index Name, Index Date (DD-MM-YYYY), Open/High/Low/Closing Index Value, ...

INDEX_CLOSE_SOURCE = "NSE_INDICES"
INDEX_CLOSE_NAMES = {"nifty 500": "NIFTY500", "india vix": "INDIAVIX"}  # file name -> ours


def INDEX_CLOSE_URL(date: dt.date) -> str:  # noqa: N802
    return f"https://nsearchives.nseindia.com/content/indices/ind_close_all_{date:%d%m%Y}.csv"


def fetch_index_close(date: dt.date, **kw: Any) -> str:
    from equitypulse.sources.nse import _fetch_with_retry

    return _fetch_with_retry(INDEX_CLOSE_URL(date), label=f"index closes {date}", **kw).text


def parse_index_close(text: str, date: dt.date) -> dict[str, float]:
    """Closing values of the indices in INDEX_CLOSE_NAMES. Raises NseFormatError if the file
    is for another date or lacks one of them: a partial day is never stored."""
    out: dict[str, float] = {}
    for row in csv.DictReader(io.StringIO(text)):
        name = INDEX_CLOSE_NAMES.get((row.get("Index Name") or "").strip().lower())
        if name is None:
            continue
        try:
            raw_date = row["Index Date"].strip()
            row_date = dt.datetime.strptime(raw_date, "%d-%m-%Y").date()
            close = float(row["Closing Index Value"])
        except (KeyError, ValueError) as exc:
            raise NseFormatError(f"index closes {date}: bad row for {name}: {exc}") from exc
        if row_date != date and raw_date == f"{date:%m-%d-%Y}":
            # NSE wrote some files month-first (2023-04-06, -10, -11). The file is fetched by
            # its date, so a swapped date that is exactly that day is the same day, not another.
            row_date = date
        if row_date != date:
            raise NseFormatError(f"index closes {date}: {name} row is dated {row_date}")
        if close <= 0:
            raise NseFormatError(f"index closes {date}: {name} close {close}")
        out[name] = close
    missing = sorted(set(INDEX_CLOSE_NAMES.values()) - set(out))
    if missing:
        raise NseFormatError(f"index closes {date}: no row for {', '.join(missing)}")
    return out


# ── archived constituent lists ────────────────────────────────────────────────
# Independent point-in-time Nifty 500 lists: the Internet Archive's captures of the
# constituent CSV (found with its CDX index on 2026-11-25). The primary point-in-time source
# on their dates (membership_merge.py); Tapetide's spells fill the dates between them.

WAYBACK_SOURCE = "WAYBACK"
ARCHIVED_NIFTY500: list[tuple[str, str]] = [
    ("20181004105632", "http://www.niftyindices.com:80/IndexConstituent/ind_nifty500list.csv"),
    ("20190201175107", "http://niftyindices.com/IndexConstituent/ind_nifty500list.csv"),
    ("20200725142023", "https://www1.nseindia.com/content/indices/ind_nifty500list.csv"),
    ("20220504103923", "https://archives.nseindia.com/content/indices/ind_nifty500list.csv"),
    ("20221009160959", "https://archives.nseindia.com/content/indices/ind_nifty500list.csv"),
    ("20230404164710", "https://archives.nseindia.com/content/indices/ind_nifty500list.csv"),
    ("20240207233933", "https://www.niftyindices.com/IndexConstituent/ind_nifty500list.csv"),
    ("20240226224931", "https://archives.nseindia.com/content/indices/ind_nifty500list.csv"),
    ("20250616113621", "https://www.niftyindices.com/IndexConstituent/ind_nifty500list.csv"),
    ("20250815235304", "https://www.niftyindices.com/IndexConstituent/ind_nifty500list.csv"),
    ("20260107050129", "https://niftyindices.com/IndexConstituent/ind_nifty500list.csv"),
    ("20260502114023", "https://www.niftyindices.com/IndexConstituent/ind_nifty500list.csv"),
    ("20260827161651", "https://www.niftyindices.com/IndexConstituent/ind_nifty500list.csv"),
    ("20261009150703", "https://www.niftyindices.com/IndexConstituent/ind_nifty500list.csv"),
]
_IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


def _fetch_archived(url: str) -> str:
    with httpx.Client(headers=BROWSER_HEADERS, timeout=120, follow_redirects=True) as http:
        r = http.get(url)
        r.raise_for_status()
        return r.text


ARCHIVED_ENDPOINT = "ind_nifty500list_csv"  # raw CSV; an earlier ISIN->symbol form is ignored


def load_archived_constituents(
    session: "Session",
    *,
    captures: list[tuple[str, str]] = ARCHIVED_NIFTY500,
    fetch: Callable[[str], str] = _fetch_archived,
) -> dict[dt.date, list[IndexConstituent]]:
    """{IST capture date: constituents with their Industry}. Each capture's raw CSV is
    snapshotted once and parsed from the snapshot thereafter. Every missing capture is fetched
    before anything is written, so no write lock is held across network calls."""
    import json

    from sqlalchemy import select

    from equitypulse.db.models import Snapshot
    from equitypulse.snapshots import store_snapshot

    texts: dict[str, str] = {}
    for ts, _original in captures:
        row = session.scalar(select(Snapshot).where(
            Snapshot.source == WAYBACK_SOURCE, Snapshot.endpoint == ARCHIVED_ENDPOINT,
            Snapshot.entity == ts).limit(1))
        if row is not None:
            texts[ts] = json.loads(row.payload_json)["csv"]
    fetched: dict[str, str] = {}
    for ts, original in captures:
        if ts not in texts:
            text = fetch(f"https://web.archive.org/web/{ts}id_/{original}")
            parse_index_csv(text, "NIFTY500")  # refuse a bad capture before storing any
            fetched[ts] = text
    out: dict[dt.date, list[IndexConstituent]] = {}
    for ts, original in captures:
        captured = dt.datetime.strptime(ts, "%Y%m%d%H%M%S").replace(tzinfo=dt.UTC)
        day = captured.astimezone(_IST).date()
        if ts in fetched:
            store_snapshot(session, source=WAYBACK_SOURCE, endpoint=ARCHIVED_ENDPOINT,
                           entity=ts, as_of=day,
                           payload={"url": f"https://web.archive.org/web/{ts}id_/{original}",
                                    "csv": fetched[ts]},
                           fetched_at=captured)
        out[day] = parse_index_csv(texts.get(ts) or fetched[ts], "NIFTY500")
    session.flush()
    return out


# ── benchmark history from niftyindices.com ──────────────────────────────────
# The Historical Data page's own JSON endpoints (verified 2026-12-02; free, no login):
#   POST https://www.niftyindices.com/Backpage/getTotalReturnIndexString  (TRI, gross)
#   POST https://www.niftyindices.com/Backpage/getHistoricaldatatabletoString  (price OHLC)
# body {"cinfo": "{'name':..,'startDate':'DD-Mon-YYYY','endDate':..,'indexName':..}"}. One
# request returns the whole range (Nifty 500 TRI from 1995: 7,909 rows). An unknown name or a
# range before the index's base date answers []. NSE's daily all-indices file has no TRI.

NIFTYINDICES_SOURCE = "NIFTYINDICES"
TRI_ENDPOINT = "getTotalReturnIndexString"
PRICE_ENDPOINT = "getHistoricaldatatabletoString"
BENCHMARKS = {"NIFTY500": "NIFTY 500", "NIFTY500VALUE50": "NIFTY500 Value 50"}  # ours: theirs
_NIFTYINDICES_FIELDS = {TRI_ENDPOINT: ("Date", "TotalReturnsIndex"),
                        PRICE_ENDPOINT: ("HistoricalDate", "CLOSE")}


def fetch_niftyindices(endpoint: str, name: str, start: dt.date, end: dt.date) -> str:
    """Raw response text of one Historical Data request."""
    cinfo = (f"{{'name':'{name}','startDate':'{start:%d-%b-%Y}','endDate':'{end:%d-%b-%Y}',"
             f"'indexName':'{name}'}}")
    headers = {**BROWSER_HEADERS, "Content-Type": "application/json; charset=UTF-8",
               "Origin": "https://www.niftyindices.com", "X-Requested-With": "XMLHttpRequest",
               "Referer": "https://www.niftyindices.com/reports/historical-data"}
    with httpx.Client(timeout=120) as http:
        try:
            r = http.post(f"https://www.niftyindices.com/Backpage/{endpoint}", headers=headers,
                          json={"cinfo": cinfo})
        except httpx.TransportError as exc:
            raise NseFetchError(f"niftyindices {endpoint} {name}: "
                                f"{exc.__class__.__name__}") from exc
    if r.status_code != 200:
        raise NseFetchError(f"niftyindices {endpoint} {name} returned HTTP {r.status_code}")
    return r.text


def parse_niftyindices(text: str, endpoint: str) -> dict[dt.date, float]:
    """{date: close}. A page that is not the JSON list, or a row without a positive value,
    raises NseFormatError: a partial series is never stored."""
    import json

    date_key, value_key = _NIFTYINDICES_FIELDS[endpoint]
    try:
        rows = json.loads(text)
    except ValueError as exc:
        raise NseFormatError(f"niftyindices {endpoint}: response is not JSON") from exc
    if not isinstance(rows, list):
        raise NseFormatError(f"niftyindices {endpoint}: response is not a list")
    out: dict[dt.date, float] = {}
    for row in rows:
        try:
            day = dt.datetime.strptime(str(row[date_key]).strip(), "%d %b %Y").date()
            value = float(str(row[value_key]).replace(",", ""))
        except (KeyError, TypeError, ValueError) as exc:
            raise NseFormatError(f"niftyindices {endpoint}: bad {value_key} row {row}") from exc
        if value <= 0:
            raise NseFormatError(f"niftyindices {endpoint}: {value_key} {value} on {day}")
        out[day] = value
    return out


def load_archived_lists(
    session: "Session",
    *,
    captures: list[tuple[str, str]] = ARCHIVED_NIFTY500,
    fetch: Callable[[str], str] = _fetch_archived,
) -> dict[dt.date, dict[str, str]]:
    """{IST capture date: {ISIN: symbol}}."""
    return {d: {c.isin: c.symbol for c in cs} for d, cs in
            load_archived_constituents(session, captures=captures, fetch=fetch).items()}
