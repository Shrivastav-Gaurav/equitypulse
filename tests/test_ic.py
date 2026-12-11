"""T27: the IC study — holdout guard, no look-ahead, a factor that should predict, labels."""

import datetime as dt
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import insert
from sqlalchemy.orm import Session

from equitypulse.db.models import Dividend, PriceDaily, Security, TradingCalendar
from equitypulse.research.ic import (
    HoldoutError,
    Universe,
    guard_window,
    holdout_start,
    run_ic_study,
    summarise,
)
from equitypulse.research.report import write_report

N_STOCKS = 40
FIRST, LAST_DATA = dt.date(2019, 1, 1), dt.date(2021, 6, 30)
WINDOW_END = dt.date(2021, 3, 31)


def _days(a: dt.date, b: dt.date) -> list[dt.date]:
    return [a + dt.timedelta(days=i) for i in range((b - a).days + 1)
            if (a + dt.timedelta(days=i)).weekday() < 5]


def _seed(session: Session, *, reverse_after: dt.date | None = None) -> frozenset[str]:
    """Stock i drifts at a rate that grows with i and persists, so past winners keep winning."""
    days = _days(FIRST, LAST_DATA)
    session.execute(insert(TradingCalendar), [
        {"date": d, "is_trading_day": True, "note": None, "source": "T"} for d in days
    ])
    rng = np.random.default_rng(1)
    isins, rows = [], []
    for i in range(N_STOCKS):
        isin = f"INE{i:03d}A01011"
        isins.append(isin)
        session.add(Security(isin=isin, symbol=f"S{i}", name=f"S{i}", status="ACTIVE",
                             source="T", as_of=FIRST, sector="ALL",
                             listing_date=dt.date(2010, 1, 1)))
        drift = (i - N_STOCKS / 2) * 0.00015
        price = 200.0
        for d in days:
            step = -drift if reverse_after and d > reverse_after else drift
            price *= 1 + step + rng.normal(0, 0.004)
            rows.append({"isin": isin, "date": d, "open": price, "high": price * 1.002,
                         "low": price * 0.998, "close": price, "prev_close": None,
                         "volume": 1_000_000, "traded_value": 2e8, "delivery_qty": None,
                         "delivery_pct": 0.4, "series": "EQ", "source": "T"})
    session.flush()
    session.execute(insert(PriceDaily), rows)
    session.flush()
    return frozenset(isins)


def _universe(members: frozenset[str], biased: bool = True) -> Universe:
    return Universe(name="TEST", members=lambda _d: members, survivorship_biased=biased)


def test_holdout_starts_on_the_first_of_the_month_twelve_months_back() -> None:
    assert holdout_start(dt.date(2026, 11, 24)) == dt.date(2025, 11, 1)
    assert holdout_start(dt.date(2026, 1, 15)) == dt.date(2025, 1, 1)


def test_a_window_past_the_holdout_is_refused_before_any_data_is_read(db_session: Session) -> None:
    with pytest.raises(HoldoutError, match="locked holdout"):
        run_ic_study(db_session, _universe(frozenset()), dt.date(2019, 1, 1),
                     dt.date(2025, 11, 2), holdout=dt.date(2025, 11, 1))
    guard_window(dt.date(2025, 11, 1), dt.date(2025, 11, 1))  # the boundary itself is allowed


def test_persistent_trends_give_momentum_a_strong_positive_ic(db_session: Session) -> None:
    members = _seed(db_session)
    study = run_ic_study(db_session, _universe(members), dt.date(2019, 1, 1), WINDOW_END,
                         holdout=WINDOW_END)
    mom = {s.horizon: s for s in summarise(study) if s.factor == "pct_momentum"}
    assert mom["1m"].mean_ic > 0.3 and mom["1m"].pct_positive > 0.9 and mom["1m"].passes
    assert mom["3m"].evaluation.startswith("non-overlapping")
    assert mom["1m"].mean_spread > 0
    assert study.records["date"].min() > dt.date(2019, 9, 1)  # needs 200 bars of history


def test_prices_after_the_window_end_change_nothing(db_session: Session, tmp_path: Path) -> None:
    members = _seed(db_session, reverse_after=WINDOW_END)  # trends flip after the window
    flipped = run_ic_study(db_session, _universe(members), dt.date(2019, 1, 1), WINDOW_END,
                           holdout=WINDOW_END)
    assert flipped.records["date"].max() <= WINDOW_END
    mom = {s.horizon: s for s in summarise(flipped) if s.factor == "pct_momentum"}
    assert mom["1m"].mean_ic > 0.3  # the reversal after the end is invisible


def test_every_section_of_a_biased_report_carries_the_label(
    db_session: Session, tmp_path: Path
) -> None:
    members = _seed(db_session)
    study = run_ic_study(db_session, _universe(members), dt.date(2019, 1, 1), WINDOW_END,
                         holdout=WINDOW_END)
    path = tmp_path / "report.md"
    write_report(study, path, generated=dt.date(2026, 11, 24))
    text = path.read_text(encoding="utf-8")
    headings = [ln for ln in text.splitlines() if ln.startswith("#")]
    assert headings and all("SURVIVORSHIP-BIASED" in h for h in headings)
    assert "Verdict" in text and "TEST [SURVIVORSHIP-BIASED]" in text


def test_a_point_in_time_report_has_every_section_and_the_gate_check_4_verdict(
    db_session: Session, tmp_path: Path
) -> None:
    from equitypulse.membership_merge import ListAgreement
    from equitypulse.research.report import MembershipNote

    members = _seed(db_session)
    regimes = {d: ("risk_off" if d.month in (3, 4) else "normal")
               for d in _days(FIRST, LAST_DATA)}
    study = run_ic_study(db_session, _universe(members, biased=False), dt.date(2019, 1, 1),
                         WINDOW_END, holdout=WINDOW_END, regimes=regimes)
    note = MembershipNote(
        agreement=[ListAgreement(date=dt.date(2019, 2, 1), listed=501, tapetide=480,
                                 uncertain=3, both=478, overlap=478 / 501,
                                 missing=[("INE013A01015", "unknown")], extra=["X"])],
        names={"INE013A01015": "RELCAPITAL"}, disagreements=24,
        uncertain_excluded={dt.date(2020, 1, 31): 2}, not_found=["INE013A01015"],
        sector_unknown=7, members_total=900)
    path = tmp_path / "pit.md"
    write_report(study, path, generated=dt.date(2026, 11, 28), membership=note)
    text = path.read_text(encoding="utf-8")
    headings = [ln for ln in text.splitlines() if ln.startswith("#")]
    assert headings and all("point-in-time" in h for h in headings)
    assert "SURVIVORSHIP-BIASED" not in text
    assert "Gate check 4" in text and "Momentum: PASS" in text
    assert "Newey-West" in text and "risk_off" in text
    assert "report-only" in text and "Volatility-scaled momentum" in text
    assert "| 2019-02-01 | 501 | 480 | 478 | 95.4% |" in text and "RELCAPITAL" in text
    assert "7 of 900" in text  # sector UNKNOWN count


# ── Newey-West, overlapping windows, point-in-time universe, regimes, variant ─


def test_newey_west_t_matches_a_hand_computation() -> None:
    from equitypulse.research.ic import newey_west_t

    x = [1.0, 2.0, 3.0, 4.0]
    # mean 2.5; gamma0 = 1.25; gamma1 = 0.3125; weight 1/2 -> var(mean) = 1.5625 / 4
    assert newey_west_t(x, lags=1) == pytest.approx(2.5 / 0.625)
    assert newey_west_t(x, lags=0) == pytest.approx(2.5 / (1.25 / 4) ** 0.5)


def test_newey_west_shrinks_t_when_ics_are_autocorrelated() -> None:
    from equitypulse.research.ic import newey_west_t

    smooth = [0.05 + 0.04 * np.sin(i / 3) for i in range(60)]  # neighbours alike
    assert newey_west_t(smooth, lags=5) < newey_west_t(smooth, lags=0)


def test_overlapping_summaries_use_every_month_with_horizon_lags(db_session: Session) -> None:
    from equitypulse.research.ic import summarise_overlapping

    members = _seed(db_session)
    study = run_ic_study(db_session, _universe(members), dt.date(2019, 1, 1), WINDOW_END,
                         holdout=WINDOW_END)
    plain = {s.horizon: s for s in summarise(study) if s.factor == "pct_momentum"}
    over = {s.horizon: s for s in summarise_overlapping(study) if s.factor == "pct_momentum"}
    assert set(over) == {"3m", "6m"}
    assert over["3m"].evaluation == "monthly, overlapping (Newey-West, 2 lags)"
    assert over["6m"].evaluation == "monthly, overlapping (Newey-West, 5 lags)"
    assert over["3m"].periods > plain["3m"].periods
    assert over["3m"].mean_ic > 0.3


def test_a_point_in_time_universe_scores_only_members_of_each_date(db_session: Session) -> None:
    members = sorted(_seed(db_session))
    cut = dt.date(2020, 6, 30)

    def on(d: dt.date) -> frozenset[str]:
        return frozenset(members if d >= cut else members[:30])

    study = run_ic_study(db_session, Universe(name="PIT", members=on, survivorship_biased=False),
                         dt.date(2019, 1, 1), WINDOW_END, holdout=WINDOW_END)
    full = run_ic_study(db_session, _universe(frozenset(members)), dt.date(2019, 1, 1),
                        WINDOW_END, holdout=WINDOW_END)

    def counts(st):
        r = st.records
        return r[(r["factor"] == "pct_momentum") & (r["horizon"] == "1m")].set_index("date")["n"]

    pit, everyone = counts(study), counts(full)
    assert set(pit[pit.index < cut]) == {30}
    assert pit[pit.index >= cut].equals(everyone[everyone.index >= cut])
    assert study.member_counts[max(study.member_counts.index)] == 40


def test_records_carry_the_regime_state_and_split_by_it(db_session: Session) -> None:
    from equitypulse.research.ic import by_regime

    members = _seed(db_session)
    regimes = {d: ("risk_off" if d.month in (3, 4) else "normal")
               for d in _days(FIRST, WINDOW_END)}
    study = run_ic_study(db_session, _universe(members), dt.date(2019, 1, 1), WINDOW_END,
                         holdout=WINDOW_END, regimes=regimes)
    assert set(study.records["regime"]) == {"risk_off", "normal"}
    split = by_regime(study, "pct_momentum", "1m")
    assert set(split.index) == {"risk_off", "normal"}
    assert split["periods"].sum() == len(study.records[
        (study.records["factor"] == "pct_momentum") & (study.records["horizon"] == "1m")
        & study.records["ic"].notna()])


def test_a_date_with_no_regime_state_is_labelled_unknown(db_session: Session) -> None:
    members = _seed(db_session)
    study = run_ic_study(db_session, _universe(members), dt.date(2019, 1, 1), WINDOW_END,
                         holdout=WINDOW_END, regimes={})
    assert set(study.records["regime"]) == {"unknown"}


def test_the_vol_scaled_momentum_variant_is_scored_but_research_only(db_session: Session) -> None:
    from equitypulse.research.ic import FACTORS, VARIANTS

    members = _seed(db_session)
    study = run_ic_study(db_session, _universe(members), dt.date(2019, 1, 1), WINDOW_END,
                         holdout=WINDOW_END)
    assert VARIANTS == ("pct_momentum_volscaled",) and VARIANTS[0] not in FACTORS
    variant = {s.horizon: s for s in summarise(study, factors=VARIANTS)}
    assert variant["1m"].mean_ic > 0.3
    assert all(s.factor in FACTORS for s in summarise(study))  # the gate never sees it


def test_unknown_sector_stocks_are_kept_on_the_fallback_and_can_be_left_out(
    db_session: Session,
) -> None:
    from equitypulse.db.models import Security as Sec

    members = sorted(_seed(db_session))
    for isin in members[:10]:
        db_session.get(Sec, isin).sector = None
    db_session.flush()
    everyone = run_ic_study(db_session, _universe(frozenset(members)), dt.date(2019, 1, 1),
                            WINDOW_END, holdout=WINDOW_END)
    known = run_ic_study(db_session, _universe(frozenset(members)), dt.date(2019, 1, 1),
                         WINDOW_END, holdout=WINDOW_END, known_sectors_only=True)

    def rows(st):
        r = st.records
        return r[(r["factor"] == "pct_momentum") & (r["horizon"] == "1m")]

    full, only = rows(everyone).set_index("date"), rows(known).set_index("date")
    assert full["n_fallback"].max() == 10 and full["n"].max() == 40  # kept, on the fallback
    assert (full["n"] - full["n_fallback"]).equals(only["n"])  # (b) = (a) minus the unknowns
    assert set(only["n_fallback"]) == {0}
    assert known.known_sectors_only and not everyone.known_sectors_only


def test_extra_factors_are_scored_from_each_dates_eligible_stocks(db_session: Session) -> None:
    members = _seed(db_session)
    seen: dict[dt.date, int] = {}

    def extra(d, inputs, sectors, price_factors):
        seen[d] = len(inputs)
        assert "pct_momentum" in price_factors and sectors.index.equals(inputs.index)
        return pd.DataFrame({"twin": price_factors["pct_momentum"]})

    study = run_ic_study(db_session, _universe(members), dt.date(2019, 1, 1), WINDOW_END,
                         holdout=WINDOW_END, horizons={"1m": 21}, extra=extra,
                         factors=("pct_momentum", "twin"))
    assert set(study.records["factor"]) == {"pct_momentum", "twin"}
    ic = study.records.pivot_table(index="date", columns="factor", values="ic")
    assert ic["twin"].tolist() == pytest.approx(ic["pct_momentum"].tolist())
    assert seen and all(30 <= n <= N_STOCKS for n in seen.values())


def test_total_return_forward_returns_include_dividends_by_ex_date(db_session: Session) -> None:
    members = _seed(db_session)
    ex = dt.date(2020, 6, 15)
    for isin in members:
        db_session.add(Dividend(isin=isin, ex_date=ex, amount=20.0, subject="Dividend - Rs 20",
                                source="T"))
    db_session.flush()
    kw = {"holdout": WINDOW_END, "horizons": {"1m": 21}, "factors": ("pct_momentum",)}
    price = run_ic_study(db_session, _universe(members), dt.date(2019, 1, 1), WINDOW_END, **kw)
    total = run_ic_study(db_session, _universe(members), dt.date(2019, 1, 1), WINDOW_END,
                         total_return=True, **kw)
    p = price.records.set_index("date")["ew_ret"]
    t = total.records.set_index("date")["ew_ret"]
    hit = dt.date(2020, 5, 29)  # its 21-day window holds the ex-date
    assert t[hit] - p[hit] == pytest.approx(0.1, abs=0.04)  # ~Rs 20 on a ~Rs 200 price
    others = [d for d in p.index if d != hit]
    assert t[others].tolist() == pytest.approx(p[others].tolist())
