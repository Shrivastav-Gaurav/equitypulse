"""T22: Tapetide fundamentals, pledge, shareholding and lender metrics, filing-date lagged.

Responses are built from the tool schemas (tests/fixtures/tapetide/t22/README.md)."""

import copy
import datetime as dt
from typing import Any

import pytest
from sqlalchemy import func, select

from equitypulse.db.models import ApiUsage, DataAudit, Fundamental, Security, Snapshot
from equitypulse.fundamentals import (
    CORE_KINDS,
    RESTATEMENT_CAVEAT,
    core_universe,
    days_needed,
    estimated_filing_date,
    filing_deadline,
    fundamental_on,
    load_cash_flow_rule,
    load_deadline_extensions,
    load_fundamentals,
    parse_financials,
    plan_calls,
    plan_tasks,
    recompute_filing_dates,
)
from equitypulse.sources.tapetide import TapetideError
from tests.conftest import load_json_fixture

NOW = dt.datetime(2026, 12, 2, 6, 0, tzinfo=dt.UTC)
SINCE = dt.date(2026, 12, 2)
TCS = "INE467B01029"
PLEDGED = "INE000P01011"
LENDER = "INE000L01011"


def fx(name: str) -> dict[str, Any]:
    return load_json_fixture(f"tapetide/t22/{name}.json")


def empty(symbol: str) -> dict[str, Any]:
    return {"data": {"symbol": symbol, "periods": [], "available_from": [], "metrics": {}},
            "meta": {"count": 0, "next_to": None}}


class FakeTapetide:
    """Answers by (tool, identifier, page key); unknown keys answer with an empty statement."""

    def __init__(self, answers: dict[tuple[str, str, str], Any] | None = None) -> None:
        self.answers = answers or {}
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def __call__(self, tool: str, args: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((tool, args))
        page = args.get("section") or ""
        page += f"|to={args['to']}" if "to" in args else ""
        page += f"|cursor={args['cursor']}" if "cursor" in args else ""
        answer = self.answers.get((tool, args["symbol"], page))
        if answer is None:
            if tool == "get_financials":
                return empty(args["symbol"])
            return {"symbol": args["symbol"], "data": [], "quarters": [],
                    "meta": {"has_more": False}}
        if isinstance(answer, Exception):
            raise answer
        return copy.deepcopy(answer)


def tcs_answers() -> dict[tuple[str, str, str], Any]:
    return {
        ("get_financials", TCS, "quarterly"): fx("financials_quarterly_p1"),
        ("get_financials", TCS, "quarterly|to=2024-03-31"): fx("financials_quarterly_p2"),
        ("get_financials", TCS, "balance_sheet"): fx("financials_balance_sheet"),
    }


@pytest.fixture
def seeded(db_session):
    for isin, sym, sector in ((TCS, "TCS", "Information Technology"),
                              (PLEDGED, "PLEDGECO", "Capital Goods"),
                              (LENDER, "LENDCO", "Financial Services")):
        db_session.add(Security(isin=isin, symbol=sym, name=sym, sector=sector, source="NSE",
                                as_of=dt.date(2026, 12, 1)))
    db_session.commit()
    return db_session


def run(session, isins, fake, *, budget=400, now=NOW, lenders=frozenset(), **kw):
    return load_fundamentals(session, isins, since=SINCE, now=now, lenders=lenders,
                             _mcp_caller=fake, _budget=budget, **kw)


# ── the filing-date rule ──────────────────────────────────────────────────────


def test_without_a_filing_date_a_quarter_waits_45_days_and_q4_or_a_year_60():
    assert estimated_filing_date(dt.date(2024, 6, 30), "quarterly") == dt.date(2024, 8, 14)
    assert estimated_filing_date(dt.date(2024, 12, 31), "quarterly") == dt.date(2025, 2, 14)
    assert estimated_filing_date(dt.date(2024, 3, 31), "quarterly") == dt.date(2024, 5, 30)
    assert estimated_filing_date(dt.date(2024, 3, 31), "balance_sheet") == dt.date(2024, 5, 30)


def test_a_reported_date_is_used_and_a_tapetide_estimate_counts_as_no_date():
    rows = parse_financials(fx("financials_quarterly_p2"), "quarterly")
    by = {(r.period_end, r.field): r for r in rows}
    dec = by[(dt.date(2023, 12, 31), "revenue")]
    assert (dec.filing_date, dec.filing_rule, dec.filing_date_estimated, dec.value) == (
        dt.date(2024, 1, 11), "reported", False, 60583.0)
    # March carries Tapetide's own estimate (Apr 20): that is no filing date, so Q4 + 60
    mar = by[(dt.date(2024, 3, 31), "net_profit")]
    assert (mar.filing_date, mar.filing_rule, mar.filing_date_estimated) == (
        dt.date(2024, 5, 30), "deadline", True)


def test_a_late_tapetide_estimate_is_ignored_too():
    late = fx("financials_balance_sheet")
    late["data"]["available_from"][0] = "2023-07-15"  # still flagged estimated
    rows = parse_financials(late, "balance_sheet")
    fy23 = [r for r in rows if r.period_end == dt.date(2023, 3, 31)]
    assert {(r.filing_date, r.filing_rule) for r in fy23} == {(dt.date(2023, 5, 30), "deadline")}


def test_sebis_covid_extensions_set_the_deadline_for_march_and_june_2020():
    q, bs = "quarterly", "balance_sheet"
    assert filing_deadline(dt.date(2020, 3, 31), q) == (dt.date(2020, 7, 31), "covid_deadline")
    assert filing_deadline(dt.date(2020, 3, 31), bs) == (dt.date(2020, 7, 31), "covid_deadline")
    assert filing_deadline(dt.date(2020, 6, 30), q) == (dt.date(2020, 9, 15), "covid_deadline")
    assert filing_deadline(dt.date(2020, 9, 30), q) == (dt.date(2020, 11, 14), "deadline")
    assert filing_deadline(dt.date(2019, 12, 31), q) == (dt.date(2020, 2, 14), "deadline")


def test_the_extensions_come_from_config_with_their_circulars():
    ext = load_deadline_extensions()
    assert {e.period_end: e.deadline for e in ext} == {
        dt.date(2020, 3, 31): dt.date(2020, 7, 31), dt.date(2020, 6, 30): dt.date(2020, 9, 15)}
    assert {e.circular.split()[0] for e in ext} == {
        "SEBI/HO/CFD/CMD1/CIR/P/2020/106", "SEBI/HO/CFD/CMD1/CIR/P/2020/140"}


def test_a_reported_date_wins_over_the_covid_deadline():
    page = fx("financials_balance_sheet")
    page["data"]["periods"] = ["2020-03-31", "2021-03-31"]
    page["data"]["available_from"] = ["2020-06-20", "2021-05-30"]
    page["data"]["available_from_estimated"] = [False, True]
    rows = {(r.period_end, r.filing_date, r.filing_rule)
            for r in parse_financials(page, "balance_sheet") if r.field == "borrowings"}
    assert rows == {(dt.date(2020, 3, 31), dt.date(2020, 6, 20), "reported"),
                    (dt.date(2021, 3, 31), dt.date(2021, 5, 30), "deadline")}


def test_without_a_date_march_2020_waits_for_the_extended_deadline():
    page = fx("financials_quarterly_p2")
    page["data"]["periods"] = ["2020-03-31", "2020-06-30"]
    page["data"]["available_from"] = [None, None]
    rows = {(r.period_end, r.filing_date, r.filing_rule)
            for r in parse_financials(page, "quarterly") if r.field == "revenue"}
    assert rows == {(dt.date(2020, 3, 31), dt.date(2020, 7, 31), "covid_deadline"),
                    (dt.date(2020, 6, 30), dt.date(2020, 9, 15), "covid_deadline")}


def test_nulls_are_skipped_percent_becomes_a_fraction_and_the_basis_is_kept():
    rows = parse_financials(fx("financials_quarterly_p1"), "quarterly")
    by = {(r.field, r.period_end): r.value for r in rows}
    assert ("eps", dt.date(2024, 9, 30)) not in by and by[("eps", dt.date(2024, 6, 30))] == 33.28
    assert by[("operating_margin", dt.date(2024, 6, 30))] == pytest.approx(0.265)
    assert not any(f.endswith("_pct") for f, _ in by)
    assert by[("basis_consolidated", dt.date(2024, 6, 30))] == 1.0
    assert by[("basis_consolidated", dt.date(2024, 9, 30))] == 0.0
    annual = parse_financials(fx("financials_balance_sheet"), "balance_sheet")
    assert {r.period_end for r in annual} == {dt.date(2023, 3, 31), dt.date(2024, 3, 31)}


def test_a_filing_date_before_the_period_end_is_refused_not_used():
    bad = fx("financials_quarterly_p2")
    bad["data"]["available_from"][0] = "2023-12-01"
    bad["data"]["available_from_estimated"][0] = False
    rows = parse_financials(bad, "quarterly")
    dec = [r for r in rows if r.period_end == dt.date(2023, 12, 31)]
    assert dec and all(r.filing_date_estimated for r in dec)  # lagged by the rule instead


def test_an_unreadable_period_or_a_ragged_table_fails_loudly():
    bad = fx("financials_quarterly_p2")
    bad["data"]["periods"][0] = "sometime"
    with pytest.raises(TapetideError, match="period"):
        parse_financials(bad, "quarterly")
    ragged = fx("financials_quarterly_p2")
    ragged["data"]["metrics"]["revenue"]["values"].append(1.0)
    with pytest.raises(TapetideError, match="revenue"):
        parse_financials(ragged, "quarterly")


def test_an_empty_statement_parses_to_nothing():
    assert parse_financials(empty(TCS), "cash_flow") == []


# ── loading ───────────────────────────────────────────────────────────────────


def test_load_follows_next_to_stores_every_page_and_writes_filing_dated_rows(seeded):
    fake = FakeTapetide(tcs_answers())
    result = run(seeded, [TCS], fake)
    fin = [a for t, a in fake.calls if t == "get_financials"]
    assert [a["section"] for a in fin] == [
        "quarterly", "quarterly", "profit_loss", "balance_sheet", "cash_flow", "ratios"]
    assert fin[1]["to"] == "2024-03-31" and fin[0]["from"] == "2015-01-01"
    assert all(a["symbol"] == TCS for a in fin)
    assert "detail" not in fin[0] and fin[3]["detail"] is True
    assert result.calls == len(fake.calls) == 8  # 6 financials + pledge + shareholding
    pages = seeded.scalar(select(func.count()).select_from(Snapshot).where(
        Snapshot.source == "TAPETIDE", Snapshot.endpoint == "get_financials"))
    assert pages == 6
    assert seeded.scalar(select(func.count()).select_from(Fundamental)) == result.rows_written
    rules = dict(seeded.execute(select(Fundamental.filing_rule, func.count()).group_by(
        Fundamental.filing_rule)).all())
    assert set(rules) == {"reported", "deadline"}
    assert result.rows_written == 9 + 6 + 6  # two quarterly pages (one null) + balance sheet


def test_paging_follows_next_to_alone_as_recorded_responses_have_no_has_more():
    assert "has_more" not in fx("financials_quarterly_p1")["meta"]


def test_a_number_is_invisible_before_its_filing_date(seeded):
    run(seeded, [TCS], FakeTapetide(tcs_answers()))
    assert fundamental_on(seeded, TCS, "quarterly", "revenue", dt.date(2024, 1, 10)) is None
    assert fundamental_on(seeded, TCS, "quarterly", "revenue", dt.date(2024, 1, 11)) == (
        dt.date(2023, 12, 31), 60583.0)
    # March 2024 has no filing date: it appears only on quarter end + 60
    assert fundamental_on(seeded, TCS, "quarterly", "revenue", dt.date(2024, 5, 29)) == (
        dt.date(2023, 12, 31), 60583.0)
    assert fundamental_on(seeded, TCS, "quarterly", "revenue", dt.date(2024, 5, 30)) == (
        dt.date(2024, 3, 31), 61237.0)


def test_rerunning_writes_nothing_and_calls_nothing(seeded):
    fake = FakeTapetide(tcs_answers())
    run(seeded, [TCS], fake)
    calls = len(fake.calls)
    later = run(seeded, [TCS], fake, now=NOW + dt.timedelta(days=1))
    assert (later.rows_written, later.calls, len(fake.calls)) == (0, 0, calls)
    assert later.reused == 7


def test_a_restatement_is_a_new_row_and_the_original_stays(seeded):
    run(seeded, [TCS], FakeTapetide(tcs_answers()))
    restated = tcs_answers()
    p2 = restated[("get_financials", TCS, "quarterly|to=2024-03-31")]
    p2["data"]["metrics"]["revenue"]["values"][0] = 60000.0
    p2["data"]["available_from"][0] = "2024-07-11"
    load_fundamentals(seeded, [TCS], since=SINCE + dt.timedelta(days=1),
                      now=NOW + dt.timedelta(days=1), _mcp_caller=FakeTapetide(restated),
                      _budget=400)
    rows = seeded.scalars(select(Fundamental.value).where(
        Fundamental.isin == TCS, Fundamental.field == "revenue",
        Fundamental.period_end == dt.date(2023, 12, 31)).order_by(Fundamental.filing_date))
    assert list(rows) == [60583.0, 60000.0]
    dec = dt.date(2023, 12, 31)
    assert fundamental_on(seeded, TCS, "quarterly", "revenue", dt.date(2024, 7, 10),
                          period_end=dec)[1] == 60583.0
    assert fundamental_on(seeded, TCS, "quarterly", "revenue", dt.date(2024, 7, 11),
                          period_end=dec)[1] == 60000.0


def test_a_changed_value_under_the_same_filing_date_keeps_the_original_and_is_counted(seeded):
    run(seeded, [TCS], FakeTapetide(tcs_answers()))
    changed = tcs_answers()
    changed[("get_financials", TCS, "quarterly|to=2024-03-31")]["data"]["metrics"][
        "revenue"]["values"][0] = 1.0
    result = load_fundamentals(seeded, [TCS], since=SINCE + dt.timedelta(days=1),
                               now=NOW + dt.timedelta(days=1),
                               _mcp_caller=FakeTapetide(changed), _budget=400)
    assert result.conflicts == 1
    assert fundamental_on(seeded, TCS, "quarterly", "revenue", dt.date(2024, 2, 1))[1] == 60583.0


def test_the_run_stops_at_the_budget_and_resumes_without_paying_twice(seeded):
    fake = FakeTapetide(tcs_answers())
    first = run(seeded, [TCS, PLEDGED], fake, budget=5)
    assert (first.budget_stopped, first.calls) == (True, 5)
    used = seeded.scalar(select(ApiUsage.calls).where(ApiUsage.source == "TAPETIDE"))
    assert used == 5
    second = run(seeded, [TCS, PLEDGED], fake, budget=400, now=NOW + dt.timedelta(days=1))
    assert (second.budget_stopped, second.remaining) == (False, 0)
    assert first.calls + second.calls == len(fake.calls) == 15  # 7 + 8 (2 TCS q pages)
    status = seeded.scalars(select(DataAudit.status).where(DataAudit.job == "fundamentals")
                            .order_by(DataAudit.id)).all()
    assert [s for s in status if s != "STARTED"] == ["DEGRADED", "OK"]


def test_tapetides_quota_stops_the_run_like_the_budget(seeded):
    import httpx

    request = httpx.Request("POST", "https://mcp.example/mcp")
    answers = tcs_answers()
    answers[("get_financials", TCS, "profit_loss")] = httpx.HTTPStatusError(
        "429", request=request, response=httpx.Response(429, request=request))
    result = run(seeded, [TCS], FakeTapetide(answers))
    assert (result.quota_stopped, result.errors) == (True, {})
    assert result.remaining == 6  # profit_loss, 3 more annual sections, pledge, holding


def test_every_run_records_the_restatement_caveat_in_data_audit(seeded):
    run(seeded, [TCS], FakeTapetide(tcs_answers()))
    note = seeded.scalar(select(DataAudit.error).where(
        DataAudit.job == "fundamentals", DataAudit.status == "OK"))
    assert note and RESTATEMENT_CAVEAT in note


def test_a_stock_tapetide_does_not_know_is_stored_once_and_not_retried(seeded):
    answers = {("get_financials", TCS, "quarterly"):
               TapetideError("returned an error: Error: Stock not found: INE467B01029.")}
    fake = FakeTapetide(answers)
    first = run(seeded, [TCS], fake, kinds=("quarterly",))
    again = run(seeded, [TCS], fake, kinds=("quarterly",), now=NOW + dt.timedelta(days=1))
    assert (first.not_found, again.not_found, len(fake.calls)) == ([TCS], [TCS], 1)


# ── pledge, shareholding, lender metrics ──────────────────────────────────────


def test_pledge_and_shareholding_quarters_land_with_their_filing_dates(seeded):
    fake = FakeTapetide({
        ("get_promoter_pledge", PLEDGED, ""): fx("promoter_pledge"),
        ("get_shareholding", PLEDGED, ""): fx("shareholding"),
    })
    run(seeded, [PLEDGED], fake, kinds=("pledge", "shareholding"))
    assert fundamental_on(seeded, PLEDGED, "pledge", "promoter_pct_pledged",
                          dt.date(2024, 4, 19)) == (dt.date(2024, 3, 31), 12.5)
    # June 2024 pledge has no filing date: quarter end + 45
    assert fundamental_on(seeded, PLEDGED, "pledge", "promoter_pct_pledged",
                          dt.date(2024, 8, 13))[1] == 12.5
    assert fundamental_on(seeded, PLEDGED, "pledge", "promoter_pct_pledged",
                          dt.date(2024, 8, 14))[1] == 18.0
    assert fundamental_on(seeded, PLEDGED, "shareholding", "fii",
                          dt.date(2024, 7, 15)) == (dt.date(2024, 6, 30), 12.1)
    pledge_args = [a for t, a in fake.calls if t == "get_promoter_pledge"]
    assert pledge_args == [{"symbol": PLEDGED, "quarters": 60}]  # events are not paged


def test_lender_metrics_page_by_cursor_keep_the_basis_and_skip_doubtful_values(seeded):
    fake = FakeTapetide({
        ("get_lender_metrics", LENDER, ""): fx("lender_p1"),
        ("get_lender_metrics", LENDER, "|cursor=c2"): fx("lender_p2"),
    })
    result = run(seeded, [LENDER], fake, kinds=("lender",), lenders=frozenset({LENDER}))
    args = [a for t, a in fake.calls if t == "get_lender_metrics"]
    assert args[1] == args[0] | {"cursor": "c2"}  # every other argument unchanged
    assert result.doubtful == 1
    assert fundamental_on(seeded, LENDER, "lender", "standalone:gross_npa_pct",
                          dt.date(2024, 1, 20)) == (dt.date(2023, 12, 31), 1.26)
    assert fundamental_on(seeded, LENDER, "lender", "standalone:cet1_pct",
                          dt.date(2025, 1, 1)) is None
    assert fundamental_on(seeded, LENDER, "lender", "consolidated:nim_pct",
                          dt.date(2024, 4, 20))[1] == 3.4


def test_lender_metrics_are_fetched_only_for_lenders(seeded):
    fake = FakeTapetide()
    run(seeded, [TCS, LENDER], fake, kinds=("lender",), lenders=frozenset({LENDER}))
    assert [a["symbol"] for t, a in fake.calls] == [LENDER]


# ── the call plan ─────────────────────────────────────────────────────────────


def test_tasks_go_endpoint_by_endpoint_so_every_stock_gets_quarterly_first():
    tasks = plan_tasks([PLEDGED, TCS, LENDER], lenders=frozenset({LENDER}))
    assert [t.kind for t in tasks[:3]] == ["quarterly"] * 3
    assert [t.isin for t in tasks[:3]] == sorted([PLEDGED, TCS, LENDER])
    kinds = [t.kind for t in tasks]
    assert kinds.count("lender") == 1 and len(tasks) == 3 * 7 + 1


def test_the_plan_counts_calls_per_endpoint_and_days_on_each_plan():
    isins = [f"INE{n:06d}01010" for n in range(1000)]
    lenders = frozenset(isins[:100])
    plan = plan_calls(isins, lenders=lenders, start=dt.date(2026, 12, 3))
    assert plan.calls["quarterly"] == 1000 and plan.calls["lender"] == 200  # 2 pages assumed
    assert plan.total == 1000 * 7 + 200
    starter, pro = plan.days["Starter"], plan.days["Pro"]
    # Starter: 400/day but 5,000 per rolling 30 days, so 7,200 calls take 30 days + 6 more
    assert starter == days_needed(7200, daily=400, monthly=5000, start=dt.date(2026, 12, 3))
    assert starter == 36 and pro == 6
    # Pro: 1,200/day under 20,000 per 30 days; 30,000 calls need the window to roll
    big = plan_calls([f"INE{n:06d}01010" for n in range(4286)], lenders=frozenset(),
                     start=dt.date(2026, 12, 3))
    assert big.total == 30002 and big.days["Pro"] == days_needed(
        30002, daily=1200, monthly=20000, start=dt.date(2026, 12, 3)) > 30002 // 1200


def test_the_plan_counts_only_what_is_not_stored_yet(seeded):
    run(seeded, [TCS], FakeTapetide(tcs_answers()))
    plan = plan_calls([TCS, PLEDGED], lenders=frozenset(), start=dt.date(2026, 12, 3),
                      session=seeded, since=SINCE)
    assert plan.calls["quarterly"] == 1 and plan.total == 7


def test_the_core_scope_plans_only_the_four_statements():
    plan = plan_calls([TCS, PLEDGED], lenders=frozenset(), start=dt.date(2026, 12, 3),
                      kinds=CORE_KINDS)
    assert plan.order == ["quarterly", "profit_loss", "balance_sheet", "cash_flow"]
    assert set(plan.calls) == set(CORE_KINDS) and plan.total == 2 * 4


def test_the_core_universe_leaves_out_financials_but_keeps_stocks_without_a_sector():
    sectors = {TCS: "Information Technology", LENDER: "Financial Services", PLEDGED: None,
               "INE000U01011": "UNKNOWN"}
    assert core_universe(sectors) == {TCS, PLEDGED, "INE000U01011"}


def test_days_needed_respects_calls_already_used_in_the_window():
    used = {dt.date(2026, 11, 25): 400, dt.date(2026, 11, 26): 400, dt.date(2026, 12, 1): 400}
    assert days_needed(400, daily=400, monthly=5000, start=dt.date(2026, 12, 2), used=used) == 1
    assert days_needed(4000, daily=400, monthly=1200, start=dt.date(2026, 12, 2),
                       used=used) > 10


# ── cash flow: with the results only since LODR 33(3)(g) ──────────────────────


def test_cash_flow_before_lodr_33_3_g_waits_for_the_annual_report():
    for end in (dt.date(2015, 3, 31), dt.date(2018, 12, 31), dt.date(2019, 3, 31),
                dt.date(2019, 6, 30)):
        assert filing_deadline(end, "cash_flow") == (
            end + dt.timedelta(days=180), "annual_report_deadline")


def test_cash_flow_filed_with_the_results_keeps_the_results_deadline():
    assert filing_deadline(dt.date(2019, 9, 30), "cash_flow") == (
        dt.date(2019, 11, 29), "deadline")
    assert filing_deadline(dt.date(2020, 3, 31), "cash_flow") == (
        dt.date(2020, 7, 31), "covid_deadline")
    assert filing_deadline(dt.date(2021, 3, 31), "cash_flow") == (
        dt.date(2021, 5, 30), "deadline")


def test_the_annual_report_rule_touches_no_other_statement():
    for statement in ("quarterly", "profit_loss", "balance_sheet"):
        assert filing_deadline(dt.date(2019, 3, 31), statement) == (
            dt.date(2019, 5, 30), "deadline")


def test_the_cash_flow_cut_off_comes_from_config_with_its_citation():
    rule = load_cash_flow_rule()
    assert (rule.first_period_end, rule.annual_report_days) == (dt.date(2019, 9, 30), 180)
    assert "SEBI/LAD-NRO/GN/2018/10" in rule.circular


def test_a_reported_cash_flow_date_wins_and_an_estimated_one_does_not():
    page = fx("financials_balance_sheet")
    page["data"]["periods"] = ["2018-03-31", "2019-03-31"]
    page["data"]["available_from"] = ["2018-08-01", "2019-05-20"]
    page["data"]["available_from_estimated"] = [False, True]
    rows = {(r.period_end, r.filing_date, r.filing_rule)
            for r in parse_financials(page, "cash_flow") if r.field == "borrowings"}
    assert rows == {(dt.date(2018, 3, 31), dt.date(2018, 8, 1), "reported"),
                    (dt.date(2019, 3, 31), dt.date(2019, 9, 27), "annual_report_deadline")}


# ── recompute of stored dates after a rule change ─────────────────────────────

FY19, FY20 = dt.date(2019, 3, 31), dt.date(2020, 3, 31)


def stored(session, end, statement, filing, rule, value=1.0, field="x"):
    session.add(Fundamental(isin=TCS, period_end=end, statement=statement, field=field,
                            filing_date=filing, filing_date_estimated=rule != "reported",
                            filing_rule=rule, value=value, source="TAPETIDE"))
    session.flush()


def dates(session):
    session.expire_all()
    return sorted(tuple(r) for r in session.execute(select(
        Fundamental.period_end, Fundamental.statement, Fundamental.filing_date,
        Fundamental.filing_rule, Fundamental.value)))


def test_recompute_moves_a_stale_estimate_in_place_and_is_idempotent(seeded):
    stored(seeded, FY19, "cash_flow", dt.date(2019, 5, 30), "deadline", 7.0)
    stored(seeded, FY20, "balance_sheet", dt.date(2020, 5, 30), "deadline", 8.0)
    result = recompute_filing_dates(seeded)
    assert (result.moved, result.dropped) == (2, 0)
    expected = [(FY19, "cash_flow", dt.date(2019, 9, 27), "annual_report_deadline", 7.0),
                (FY20, "balance_sheet", dt.date(2020, 7, 31), "covid_deadline", 8.0)]
    assert dates(seeded) == expected
    again = recompute_filing_dates(seeded)
    assert (again.moved, again.dropped) == (0, 0) and dates(seeded) == expected


def test_recompute_leaves_reported_and_current_rows_alone(seeded):
    stored(seeded, FY19, "cash_flow", dt.date(2019, 5, 10), "reported")
    stored(seeded, FY19, "balance_sheet", dt.date(2019, 5, 30), "deadline")
    before = dates(seeded)
    result = recompute_filing_dates(seeded)
    assert (result.checked, result.moved, result.dropped) == (1, 0, 0)
    assert dates(seeded) == before


def test_recompute_drops_a_stale_row_whose_new_key_is_already_stored(seeded):
    stored(seeded, FY19, "cash_flow", dt.date(2019, 5, 30), "deadline")
    stored(seeded, FY19, "cash_flow", dt.date(2019, 9, 27), "annual_report_deadline")
    result = recompute_filing_dates(seeded)
    assert (result.moved, result.dropped) == (0, 1)
    assert dates(seeded) == [
        (FY19, "cash_flow", dt.date(2019, 9, 27), "annual_report_deadline", 1.0)]


def test_a_load_recomputes_first_so_a_rule_change_never_leaves_two_rows(seeded):
    run(seeded, [TCS], FakeTapetide(tcs_answers()))
    row = seeded.scalars(select(Fundamental).where(
        Fundamental.filing_rule == "deadline")).first()
    assert row is not None
    count = seeded.scalar(select(func.count()).select_from(Fundamental))
    row.filing_date -= dt.timedelta(days=5)  # as an older rule would have stored it
    seeded.commit()
    result = run(seeded, [TCS], FakeTapetide(tcs_answers()))
    assert (result.calls, result.rows_written) == (0, 0)
    assert seeded.scalar(select(func.count()).select_from(Fundamental)) == count
