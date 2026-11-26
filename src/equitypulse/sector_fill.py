"""Sectors for former Nifty 500 members, from the archived lists' Industry column.

A delisted stock never appears in today's constituent CSV, so `index_load` cannot give it a
sector, and a within-sector IC would put it in UNKNOWN. The archived lists carry the sector it
had when it was a member. NSE changed its taxonomy around 2021 ("CONSUMER GOODS", "IT" ->
"Fast Moving Consumer Goods", "Information Technology", ...): an old label is translated only
where the stocks seen under both taxonomies say so unambiguously; otherwise the stock stays
UNKNOWN and is counted, never guessed.
"""

import datetime as dt
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from equitypulse.audit import AuditContext
from equitypulse.calendar import today_ist
from equitypulse.db.models import Security
from equitypulse.sources.indices import WAYBACK_SOURCE, IndexConstituent

JOB = "sector_fill"
MIN_PAIRS = 5  # stocks seen under both labels before an old label is translated
MIN_SHARE = 0.9  # share of them that must land on the same new label


class SectorFillResult(BaseModel):
    filled: int = 0
    already: int = 0
    unknown: list[str] = Field(default_factory=list)  # left without a sector
    mapping: dict[str, str] = Field(default_factory=dict)  # old label -> new-taxonomy label
    ambiguous: dict[str, dict[str, int]] = Field(default_factory=dict)


def _taxonomy(lists: Mapping[dt.date, list[IndexConstituent]]) -> dict[str, str]:
    """The newest list's labels, keyed case-insensitively."""
    newest = lists[max(lists)]
    return {c.industry.strip().lower(): c.industry.strip() for c in newest if c.industry}


def _mapping(lists: Mapping[dt.date, list[IndexConstituent]], taxonomy: dict[str, str]
             ) -> tuple[dict[str, str], dict[str, dict[str, int]]]:
    old: dict[str, set[str]] = defaultdict(set)
    new: dict[str, str] = {}
    for day in sorted(lists):
        for c in lists[day]:
            if not c.industry:
                continue
            label = c.industry.strip()
            if label.lower() in taxonomy:
                new[c.isin] = taxonomy[label.lower()]
            else:
                old[c.isin].add(label)
    pairs: dict[str, Counter[str]] = defaultdict(Counter)
    for isin, labels in old.items():
        if isin in new:
            for label in labels:
                pairs[label][new[isin]] += 1
    mapping, ambiguous = {}, {}
    for label, counts in pairs.items():
        target, n = counts.most_common(1)[0]
        if counts.total() >= MIN_PAIRS and n / counts.total() >= MIN_SHARE:
            mapping[label] = target
        else:
            ambiguous[label] = dict(counts)
    return mapping, ambiguous


def fill_sectors(
    session: Session,
    lists: Mapping[dt.date, list[IndexConstituent]],
    isins: Iterable[str],
    *,
    latest: Callable[[str], str] = lambda isin: isin,
    now: dt.datetime | None = None,
) -> SectorFillResult:
    """Give each ISIN without a sector the label from the latest list containing it (in the
    newest list's taxonomy). `latest` maps a listed ISIN to the latest of its chain (the key
    `isins` use). Never overwrites a sector. Does not commit."""
    lists = {d: [c.model_copy(update={"isin": latest(c.isin)}) for c in cs]
             for d, cs in lists.items()}
    taxonomy = _taxonomy(lists)
    mapping, ambiguous = _mapping(lists, taxonomy)
    result = SectorFillResult(mapping=mapping, ambiguous=ambiguous)
    latest_label: dict[str, str] = {}
    for day in sorted(lists):
        for c in lists[day]:
            if c.industry:
                latest_label[c.isin] = c.industry.strip()
    with AuditContext(session, job=JOB, source=WAYBACK_SOURCE, as_of=today_ist(now),
                      now=now) as ctx:
        for isin in sorted(set(isins)):
            sec = session.get(Security, isin)
            if sec is None:
                continue
            if sec.sector:
                result.already += 1
                continue
            label = latest_label.get(isin)
            target = None if label is None else (
                taxonomy.get(label.lower()) or mapping.get(label))
            if target is None:
                result.unknown.append(isin)
                continue
            sec.sector = sec.industry = target
            result.filled += 1
        ctx.rows_written = result.filled
        ctx.anomaly_count = len(result.unknown)
    session.flush()
    return result
