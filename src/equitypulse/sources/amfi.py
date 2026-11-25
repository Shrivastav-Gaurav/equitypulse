"""AMFI's half-yearly lists of listed companies ranked by six-month average market cap.

SEBI's 2017 scheme categorisation makes AMFI publish them each January and July. T19 uses them
only to choose which stocks to ask Tapetide about: every stock ever ranked high enough is a
candidate for having been in the Nifty 500. Using later lists to choose candidates adds no
look-ahead, because membership itself comes from Tapetide's spells, never from these ranks.

The file names have no single pattern; the URLs below were found on AMFI's site (and in the
Internet Archive's index of it) on 2026-11-25. Jan-Jun 2024 is published only as a PDF.
"""

import datetime as dt
import io
import re
from collections.abc import Callable, Iterable

import httpx
import openpyxl
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from equitypulse.db.models import Snapshot
from equitypulse.snapshots import store_snapshot
from equitypulse.sources.nse import BROWSER_HEADERS

SOURCE = "AMFI"
ENDPOINT = "avg-market-cap"
_D = "https://www.amfiindia.com/Themes/Theme1/downloads/"
_LONG = _D + "AverageMarketCapitalizationoflistedcompaniesduringthesixmonthsended"
LISTS: dict[dt.date, str] = {
    dt.date(2018, 12, 31): _D + "Avg.%20Market%20Capitalization%20of%20listed%20companies"
    "%20during%20Jul-Dec%202018.xlsx",
    dt.date(2019, 6, 30): _D + "Avg.%20Market%20Capitalization%20of%20listed%20companies"
    "%20during%20-Jan-June%202019.xlsx",
    dt.date(2019, 12, 31): _D + "Avg.%20Market%20Capitalization%20of%20listed%20companies"
    "%20during%20Jul-Dec%202019.xlsx",
    dt.date(2020, 6, 30): _D + "Average%20Market%20Capitalization%20of%20Listed%20Companies"
    "%20during%20Jan%20-%20Jun%202020_Final.xlsx",
    dt.date(2020, 12, 31): _D + "Average%20Market%20Capitalization%20of%20Listed%20Companies"
    "%20during%20Jul%20-%20Dec%202020_Final.xlsx",
    dt.date(2021, 6, 30): _D + "Average%20Market%20Capitalization%20of%20List%20Companies"
    "%20during%20Jan-June%202021.xlsx",
    dt.date(2021, 12, 31): _D + "Average%20Market%20Capitalisation%20of%20Listed%20Companies"
    "%20during%20Jul%20-%20Dec%202021.xlsx",
    dt.date(2022, 6, 30): _LONG + "30June2022.xlsx",
    dt.date(2022, 12, 31): _LONG + "31Dec2022.xlsx",
    dt.date(2023, 6, 30): _LONG + "30Jun2023.xlsx",
    dt.date(2023, 12, 31): _LONG + "31Dec2023.xlsx",
    dt.date(2024, 6, 30): _D + "AverageMarketCapitalization30Jun2024.pdf",
    dt.date(2024, 12, 31): _LONG + "31Dec2024.xlsx",
    dt.date(2025, 6, 30): _D + "AverageMarketCapitalization30Jun2025.xlsx",
    dt.date(2025, 12, 31): _D + "AverageMarketCapitalization31Dec2025.xlsx",
    dt.date(2026, 6, 30): "https://portal.amfiindia.com/spages/AverageMarketCapitalization30Jun2026.xlsx",
}
_ISIN = re.compile(r"\b(IN[A-Z0-9]{10})\b")
_SERIAL = re.compile(r"\s*(\d+)\s")
_VALID_ISIN = re.compile(r"^IN[A-Z0-9]{10}$")
_NA = re.compile(r"\bNA\b")
MIN_ROWS = 1000  # every real list has ~5,000 companies; fewer means a broken file


class AmfiParseError(RuntimeError):
    """An AMFI file is not the ranked list it should be."""


def fetch_list(url: str) -> bytes:
    with httpx.Client(headers=BROWSER_HEADERS, timeout=120, follow_redirects=True) as client:
        r = client.get(url)
        r.raise_for_status()
        if "html" in (r.headers.get("content-type") or ""):
            raise AmfiParseError(f"{url} returned a web page, not a file")
        return r.content


class AmfiList(BaseModel):
    """One parsed list. `serials` holds every row's serial number, including rows without an
    ISIN (unlisted or untradeable companies, e.g. "NA"), so completeness is checked on the
    file as published, not on the rows kept."""

    ranks: dict[str, int]
    serials: list[int]
    no_isin: int = 0


def _add(out: AmfiList, serial: int, isin: str) -> None:
    out.serials.append(serial)
    if _VALID_ISIN.match(isin):
        out.ranks.setdefault(isin, serial)  # a repeated ISIN keeps its best rank
    else:
        out.no_isin += 1


def parse_xlsx(content: bytes) -> AmfiList:
    """Rank is the list's serial number (the lists are sorted by average market cap)."""
    wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    rows = list(wb[wb.sheetnames[0]].iter_rows(values_only=True))
    header_at = next((i for i, r in enumerate(rows)
                      if r and any(str(x).strip().lower() == "isin" for x in r if x)), None)
    if header_at is None:
        raise AmfiParseError("no ISIN column")
    header = [str(x).strip().lower() if x else "" for x in rows[header_at]]
    isin_col = header.index("isin")
    rank_col = next((i for i, x in enumerate(header) if x.startswith("sr")), None)
    if rank_col is None:
        raise AmfiParseError("no serial-number column")
    out = AmfiList(ranks={}, serials=[])
    for r in rows[header_at + 1:]:
        if len(r) > max(isin_col, rank_col) and isinstance(r[rank_col], int | float):
            _add(out, int(r[rank_col]), str(r[isin_col] or "").strip())
    return out


def parse_pdf_lines(lines: Iterable[str]) -> AmfiList:
    """A PDF list's text lines: a row starts with its serial number and contains the ISIN,
    or "NA" where the company has none."""
    out = AmfiList(ranks={}, serials=[])
    for line in lines:
        serial = _SERIAL.match(line)
        if serial is None:
            continue
        if isin := _ISIN.search(line):
            _add(out, int(serial.group(1)), isin.group(1))
        elif _NA.search(line):
            _add(out, int(serial.group(1)), "NA")
    return out


def parse_pdf(content: bytes) -> AmfiList:
    from pypdf import PdfReader

    pages = PdfReader(io.BytesIO(content)).pages
    return parse_pdf_lines(line for p in pages for line in (p.extract_text() or "").splitlines())


def _check(parsed: AmfiList, period_end: dt.date, min_rows: int) -> None:
    """Fail loudly on a truncated or misread file: the top of the list must be complete."""
    if len(parsed.serials) < min_rows:
        raise AmfiParseError(f"AMFI list {period_end}: only {len(parsed.serials)} rows")
    top = sorted(set(parsed.serials))[:min_rows]
    if top != list(range(1, min_rows + 1)):
        raise AmfiParseError(f"AMFI list {period_end}: serials 1..{min_rows} are not contiguous")


def _stored(session: Session, period_end: dt.date) -> dict[str, int] | None:
    import json

    row = session.scalar(select(Snapshot).where(
        Snapshot.source == SOURCE, Snapshot.endpoint == ENDPOINT,
        Snapshot.entity == period_end.isoformat(), Snapshot.as_of == period_end,
    ).order_by(Snapshot.id.desc()).limit(1))
    return None if row is None else {k: int(v) for k, v in json.loads(row.payload_json).items()}


def load_ranks(
    session: Session,
    *,
    lists: dict[dt.date, str] = LISTS,
    fetch: Callable[[str], bytes] = fetch_list,
    min_rows: int = MIN_ROWS,
    now: dt.datetime | None = None,
) -> dict[dt.date, dict[str, int]]:
    """Every list's ranks, from its stored snapshot or else downloaded, checked and stored
    (flushed, not committed)."""
    out: dict[dt.date, dict[str, int]] = {}
    for period_end, url in sorted(lists.items()):
        ranks = _stored(session, period_end)
        if ranks is None:
            content = fetch(url)
            parsed = parse_pdf(content) if url.lower().endswith(".pdf") else parse_xlsx(content)
            _check(parsed, period_end, min_rows)
            ranks = parsed.ranks
            store_snapshot(session, source=SOURCE, endpoint=ENDPOINT,
                           entity=period_end.isoformat(), as_of=period_end, payload=ranks,
                           fetched_at=now)
            session.flush()
        out[period_end] = ranks
    return out
