"""Nifty 500 and India VIX daily closes (the regime-gate inputs of T20) and the regime gate."""

import datetime as dt

import pytest
from sqlalchemy import func, select

from equitypulse.db.models import DataAudit, IndexLevel
from equitypulse.index_levels import load_index_levels
from equitypulse.regime import REGIME_RISK_OFF, regime_states
from equitypulse.sources.indices import INDEX_CLOSE_NAMES, parse_index_close
from equitypulse.sources.nse import NseFileMissing, NseFormatError
from tests.conftest import FIXTURES

NOW = dt.datetime(2026, 11, 25, 6, 0, tzinfo=dt.UTC)
D = dt.date(2019, 1, 2)
CSV = (FIXTURES / "nse" / "ind_close_all_02012019.csv").read_text(encoding="utf-8")


def test_parse_takes_the_closing_value_of_the_named_indices():
    assert parse_index_close(CSV, D) == {"NIFTY500": 9103.4, "INDIAVIX": 16.39}
    assert set(INDEX_CLOSE_NAMES.values()) == {"NIFTY500", "INDIAVIX"}


def test_parse_refuses_a_file_for_another_date():
    with pytest.raises(NseFormatError, match="date"):
        parse_index_close(CSV, dt.date(2019, 1, 3))


def test_parse_refuses_a_file_missing_an_index():
    without_vix = "\n".join(ln for ln in CSV.splitlines() if not ln.startswith("India VIX"))
    with pytest.raises(NseFormatError, match="INDIAVIX"):
        parse_index_close(without_vix, D)


def test_load_upserts_each_date_and_is_idempotent(db_session):
    fetch = lambda d: CSV.replace("02-01-2019", d.strftime("%d-%m-%Y"))  # noqa: E731
    days = [D, dt.date(2019, 1, 3)]
    first = load_index_levels(db_session, days, fetch=fetch, now=NOW)
    again = load_index_levels(db_session, days, fetch=fetch, now=NOW)
    assert (first.loaded, again.loaded, again.already_loaded) == (2, 0, 2)
    assert db_session.scalar(select(func.count()).select_from(IndexLevel)) == 4
    vix = db_session.get(IndexLevel, ("INDIAVIX", D))
    assert (vix.close, vix.tri_close, vix.source) == (16.39, None, "NSE_INDICES")


def test_a_missing_file_on_a_trading_day_is_reported_and_degrades_the_run(db_session):
    def fetch(d):
        if d == D:
            raise NseFileMissing("404")
        return CSV.replace("02-01-2019", d.strftime("%d-%m-%Y"))

    result = load_index_levels(db_session, [D, dt.date(2019, 1, 3)], fetch=fetch, now=NOW)
    assert result.failed == [D]
    assert result.loaded == 1
    status = db_session.scalar(select(DataAudit.status).where(DataAudit.job == "index_levels")
                               .order_by(DataAudit.id.desc()))
    assert status == "DEGRADED"


# ── regime gate ───────────────────────────────────────────────────────────────


def _levels(closes, vix):
    days = [dt.date(2020, 1, 1) + dt.timedelta(days=i) for i in range(len(closes))]
    n500 = dict(zip(days, closes, strict=True))
    return days, n500, dict(zip(days, vix, strict=True))


def test_risk_off_needs_the_index_below_its_200_day_average_and_vix_above_20():
    closes = [100.0] * 200 + [90.0, 90.0, 110.0]
    vix = [15.0] * 200 + [25.0, 18.0, 25.0]
    days, n500, v = _levels(closes, vix)
    states = regime_states(days, n500, v)
    assert states[days[200]] == REGIME_RISK_OFF  # below average, VIX 25
    assert states[days[201]] == "normal"  # below average, VIX 18
    assert states[days[202]] == "normal"  # above average, VIX 25


def test_no_state_before_200_closes_or_without_a_vix_print():
    closes = [100.0] * 201
    vix = [25.0] * 200 + [None]
    days, n500, v = _levels(closes, vix)
    states = regime_states(days, n500, {d: x for d, x in v.items() if x is not None})
    assert days[198] not in states  # only 199 closes so far
    assert days[199] in states
    assert days[200] not in states  # no VIX that day: unknown, not normal


def test_the_average_uses_closes_up_to_and_including_the_day_only():
    closes = [100.0] * 199 + [50.0] + [1000.0]  # a later spike must not lift the average
    vix = [30.0] * 201
    days, n500, v = _levels(closes, vix)
    assert regime_states(days, n500, v)[days[199]] == REGIME_RISK_OFF
