"""Synthetic arithmetic checks; these are not evidence of profitability."""

import numpy as np
import pandas as pd
import pytest

from research.high_quality_factors.evaluation import evaluate_oos


def _fixture():
    xc = pytest.importorskip("exchange_calendars", reason="pinned optional XNYS dependency unavailable")
    schedule = xc.get_calendar("XNYS", start="2021-12-31", end="2025-12-31").schedule
    dates = pd.DatetimeIndex(schedule["close"])
    session_opens = pd.Series(pd.DatetimeIndex(schedule["open"]), index=dates)
    nav = pd.Series(np.nan, index=dates)
    for day, value in [
        ("2021-12-31", 100), ("2022-01-03", 110), ("2022-12-30", 121),
        ("2023-01-03", 108), ("2023-12-29", 133.1), ("2024-01-02", 140),
        ("2024-12-31", 146.41), ("2025-01-02", 145), ("2025-12-31", 161.051),
    ]:
        nav.loc[_at(dates, day)] = value
    nav = nav.ffill()
    candidate = pd.DataFrame({"nav": nav, "fees": 0.0, "traded_notional": 0.0}, index=dates)
    baseline = pd.DataFrame({"nav": 100.0, "fees": 0.0, "traded_notional": 0.0}, index=dates)
    orders = pd.DataFrame([
        {"date": dates[1], "filled_shares": 10.0, "price": 5.0, "fee": 0.05},
        {"date": _at(dates, "2023-01-03"), "filled_shares": -2.0, "price": 10.0, "fee": 0.02},
        {"date": _at(dates, "2023-12-29"), "filled_shares": 0.0, "price": None, "fee": 0.0},
    ])
    candidate.loc[dates[1], ["fees", "traded_notional"]] = [0.05, 50]
    candidate.loc[_at(dates, "2023-01-03"), ["fees", "traded_notional"]] = [0.02, 20]
    benchmark_orders = pd.DataFrame(columns=orders.columns)
    evidence = dict(pit=True, calendar=True, ledger=True, independent_audit=True)
    return dates, candidate, orders, baseline, benchmark_orders, evidence, session_opens


def _at(dates, day):
    matches = dates[dates.tz_convert("America/New_York").strftime("%Y-%m-%d") == day]
    assert len(matches) == 1
    return matches[0]


def _eval(inputs, *, evidence=None, verified_failures=None):
    dates, candidate, orders, benchmark, bench_orders, assertions, session_opens = inputs
    return evaluate_oos(candidate, orders, benchmark, bench_orders,
                        expected_calendar=dates, evidence=assertions if evidence is None else evidence,
                        session_opens=session_opens,
                        verified_failures=verified_failures)


def test_continuous_account_years_drawdown_and_costs():
    result = _eval(_fixture())
    assert result.status == "UNKNOWN"  # caller assertions cannot establish the evidence gate
    assert result.numeric_status == "PASS"
    assert "not independent verification" in " ".join(result.reasons)
    assert result.candidate.total_return == pytest.approx(0.61051)
    assert result.total_excess == pytest.approx(0.61051)
    assert result.candidate.annual_returns == pytest.approx({2022: .21, 2023: .10, 2024: .10, 2025: .10})
    assert result.annual_excess == pytest.approx(result.candidate.annual_returns)
    assert result.candidate.max_drawdown == pytest.approx((121 - 108) / 121)
    assert result.candidate.fees == pytest.approx(.07)
    assert result.candidate.traded_notional == pytest.approx(70)
    assert result.candidate.executed_orders == 2
    assert result.passing_years == 4
    assert result.calendar_receipt["sessions"] == 1004
    assert result.calendar_receipt["start"] == "2021-12-31"
    assert result.calendar_receipt["end"] == "2025-12-31"


def test_oos_drawdown_anchors_on_pre_oos_nav():
    fixture = _fixture()
    fixture[1].loc[fixture[0][1], "nav"] = 60
    result = _eval(fixture)
    assert result.candidate.max_drawdown == pytest.approx(.40)
    assert result.status == "UNKNOWN" and result.numeric_status == "FAIL"
    assert "drawdown" in " ".join(result.numeric_reasons)


def test_annual_returns_use_preceding_close_not_first_session():
    fixture = _fixture()
    # Intraday/year-open losses are visible because 2023 starts against 121.
    fixture[1].loc[_at(fixture[0], "2023-12-29"), "nav"] = 120
    result = _eval(fixture)
    assert result.candidate.annual_returns[2023] == pytest.approx(120 / 121 - 1)
    assert result.passing_years == 3


def test_unverified_evidence_cannot_pass_or_fail_economics():
    fixture = _fixture()
    fixture[1].loc[fixture[0][-1], "nav"] = 20
    result = _eval(fixture, evidence={"pit": None, "ledger": True})
    assert result.status == "UNKNOWN"
    assert "pit" in result.reasons[0]
    assert "calendar" in result.reasons[0]
    assert result.candidate.total_return < 0
    assert result.numeric_status == "FAIL"


def test_economic_failures_are_rejected_when_evidence_is_asserted():
    fixture = _fixture()
    fixture[1].loc[fixture[0][-1], "nav"] = 95
    result = _eval(fixture)
    assert result.status == "UNKNOWN" and result.numeric_status == "FAIL"
    assert result.total_excess < 0
    assert "not positive" in " ".join(result.numeric_reasons)


def test_two_negative_years_fail_frozen_yearly_gate():
    fixture = _fixture()
    fixture[1].loc[_at(fixture[0], "2023-12-29"), "nav"] = 120
    fixture[1].loc[_at(fixture[0], "2024-12-31"), "nav"] = 119
    result = _eval(fixture)
    assert result.status == "UNKNOWN" and result.numeric_status == "FAIL"
    assert result.passing_years == 2


def test_missing_ledger_day_or_year_never_passes():
    dates, candidate, orders, benchmark, bench_orders, evidence, session_opens = _fixture()
    result = evaluate_oos(candidate.iloc[:-1], orders, benchmark, bench_orders,
                          expected_calendar=dates, evidence=evidence, session_opens=session_opens)
    assert result.status == "UNKNOWN" and "exactly match" in result.reasons[0]
    shortened = dates[dates.year != 2024]
    # Remove orders in the removed session so the year-boundary check is reached.
    shortened_orders = orders[orders.date.isin(shortened)]
    result = evaluate_oos(candidate.loc[shortened], shortened_orders, benchmark.loc[shortened], bench_orders,
                          expected_calendar=shortened, evidence=evidence, session_opens=session_opens.loc[shortened])
    assert result.status == "UNKNOWN" and "2024" in result.reasons[0]


def test_calendar_needs_pre_oos_anchor():
    dates, candidate, orders, benchmark, bench_orders, evidence, session_opens = _fixture()
    dates = dates[1:]
    result = evaluate_oos(candidate.loc[dates], orders, benchmark.loc[dates], bench_orders,
                          expected_calendar=dates, evidence=evidence, session_opens=session_opens.loc[dates])
    assert result.status == "UNKNOWN" and "preceding NAV" in result.reasons[0]


@pytest.mark.parametrize("column,value", [("nav", np.nan), ("nav", -1), ("fees", -1), ("traded_notional", np.inf)])
def test_invalid_ledger_values_rejected(column, value):
    fixture = _fixture()
    fixture[1].loc[fixture[0][3], column] = value
    result = _eval(fixture)
    assert result.status == "UNKNOWN" and result.candidate is None


@pytest.mark.parametrize("column", ["nav", "fees", "traded_notional"])
@pytest.mark.parametrize("value", [True, np.bool_(False), 1 + 2j])
def test_boolean_and_complex_ledger_observations_are_not_numeric(column, value):
    fixture = _fixture()
    fixture[1][column] = fixture[1][column].astype(object)
    fixture[1].iloc[0, fixture[1].columns.get_loc(column)] = value
    result = _eval(fixture)
    assert result.status == "UNKNOWN" and result.numeric_status == "UNKNOWN"
    assert result.candidate is None and "boolean or complex" in result.reasons[0]


@pytest.mark.parametrize("column", ["filled_shares", "fee"])
@pytest.mark.parametrize("value", [True, 1 + 0j])
def test_boolean_and_complex_order_values_are_not_numeric(column, value):
    fixture = _fixture()
    fixture[2][column] = fixture[2][column].astype(object)
    fixture[2].loc[0, column] = value
    result = _eval(fixture)
    assert result.status == "UNKNOWN" and result.numeric_status == "UNKNOWN"
    assert result.candidate is None and "boolean or complex" in result.reasons[0]


@pytest.mark.parametrize("which", [1, 3])
def test_finite_nav_observations_with_overflowing_return_are_unknown(which):
    fixture = _fixture()
    # All input values remain positive and finite, but the end/anchor ratio
    # cannot be represented as a finite float. It must not be a numeric pass.
    fixture[which].iloc[0, fixture[which].columns.get_loc("nav")] = 1e-310
    result = _eval(fixture)
    assert result.status == "UNKNOWN" and result.numeric_status == "UNKNOWN"
    assert result.candidate is None and "non-finite derived" in result.reasons[0]


def test_nonfinite_total_notional_is_unknown_even_with_finite_daily_inputs():
    fixture = _fixture()
    dates, candidate, _, _, _, _, _ = fixture
    shares, price = 1e155, 1e153
    amount, fee = shares * price, shares * price * .001
    orders = pd.DataFrame([{"date": date, "filled_shares": shares, "price": price, "fee": fee}
                           for date in dates[1:3]])
    candidate.loc[:, ["fees", "traded_notional"]] = 0.
    candidate.loc[dates[1:3], "fees"] = fee
    candidate.loc[dates[1:3], "traded_notional"] = amount
    mutable = list(fixture)
    mutable[2] = orders
    result = _eval(mutable)
    assert result.status == "UNKNOWN" and result.numeric_status == "UNKNOWN"
    assert result.candidate is None and "non-finite derived" in result.reasons[0]


def test_fee_and_notional_must_reconcile_with_orders():
    fixture = _fixture()
    fixture[1].loc[fixture[0][1], "fees"] = .2
    assert "fees do not reconcile" in _eval(fixture).reasons[0]
    fixture = _fixture()
    fixture[1].loc[fixture[0][1], "traded_notional"] = 100
    assert "traded notional" in _eval(fixture).reasons[0]


def test_unfilled_order_cannot_have_a_fee():
    fixture = _fixture()
    fixture[2].loc[2, "fee"] = .1
    assert "unfilled order" in _eval(fixture).reasons[0]


def test_any_nonzero_zero_fee_fill_is_not_a_frozen_10bp_account():
    fixture = _fixture()
    date = fixture[0][1]
    fixture[2].loc[0, ["filled_shares", "price", "fee"]] = [1e-12, 1., 0.]
    fixture[1].loc[date, ["fees", "traded_notional"]] = [0., 1e-12]
    result = _eval(fixture)
    assert result.status == result.numeric_status == "UNKNOWN"
    assert "positive frozen 10bp fee" in result.reasons[0]


def test_nonzero_fill_with_underflowed_notional_or_fee_is_unknown():
    fixture = _fixture()
    date = fixture[0][1]
    fixture[2].loc[0, ["filled_shares", "price", "fee"]] = [1e-320, 1e-10, 1e-320]
    fixture[1].loc[date, ["fees", "traded_notional"]] = [1e-320, 0.]
    result = _eval(fixture)
    assert result.status == result.numeric_status == "UNKNOWN"
    assert "unrepresentable notional or 10bp fee" in result.reasons[0]


def test_tiny_positive_fee_must_still_match_frozen_10bp():
    fixture = _fixture()
    date = fixture[0][1]
    fixture[2].loc[0, ["filled_shares", "price", "fee"]] = [1e-12, 100., 1e-50]
    fixture[1].loc[date, ["fees", "traded_notional"]] = [1e-50, 1e-10]
    result = _eval(fixture)
    assert result.status == result.numeric_status == "UNKNOWN"
    assert "frozen 10bp fee" in result.reasons[0]


def test_one_ulp_fee_rounding_is_allowed():
    fixture = _fixture()
    rounded_fee = np.nextafter(fixture[2].loc[0, "fee"], np.inf)
    fixture[2].loc[0, "fee"] = rounded_fee
    fixture[1].loc[fixture[0][1], "fees"] = rounded_fee
    result = _eval(fixture)
    assert result.status == "UNKNOWN" and result.numeric_status == "PASS"


def test_evidence_labels_and_values_are_strict():
    with pytest.raises(ValueError, match="unrecognized"):
        _eval(_fixture(), evidence={"pit": True, "extra": True})
    with pytest.raises(ValueError, match="bool"):
        _eval(_fixture(), evidence={"pit": 1})


def test_zero_nav_is_a_recorded_total_loss_not_an_invalid_ledger():
    fixture = _fixture()
    fixture[1].loc[_at(fixture[0], "2023-12-29"):, "nav"] = 0
    result = _eval(fixture)
    assert result.status == "UNKNOWN" and result.numeric_status == "FAIL"
    assert result.candidate.total_return == pytest.approx(-1)
    assert result.candidate.max_drawdown == pytest.approx(1)
    assert result.candidate.annual_returns[2024] is None


def test_zero_oos_anchor_cannot_define_return():
    fixture = _fixture()
    fixture[1].iloc[0, fixture[1].columns.get_loc("nav")] = 0
    result = _eval(fixture)
    assert result.status == "UNKNOWN" and "anchor NAV" in result.reasons[0]


@pytest.mark.parametrize("fee", [0.0, 0.1])
def test_each_fill_must_use_exact_frozen_fee_even_when_daily_totals_reconcile(fee):
    fixture = _fixture()
    fixture[2].loc[0, "fee"] = fee
    fixture[1].loc[fixture[0][1], "fees"] = fee
    result = _eval(fixture)
    assert result.status == "UNKNOWN"
    assert "10bp" in result.reasons[0]


def test_caller_reported_failure_is_retained_without_rejecting_candidate():
    result = _eval(_fixture(), evidence={"pit": None},
                   verified_failures={"lookahead": "label used a future input"})
    assert result.status == "UNKNOWN"
    assert result.numeric_status == "PASS"
    assert "lookahead" in result.reasons[0]
    assert "caller-reported failure (unverified)" in result.reasons[0]
    assert "unverified evidence" in result.reasons[1]


def test_caller_reported_failure_stays_unknown_when_ledger_unusable():
    fixture = _fixture()
    fixture[1].iloc[-1, fixture[1].columns.get_loc("nav")] = np.nan
    result = _eval(fixture, evidence={}, verified_failures={"audit": "positions were fabricated"})
    assert result.status == "UNKNOWN" and result.candidate is None
    assert result.numeric_status == "UNKNOWN"
    assert "audit" in result.reasons[0] and "unusable inputs" in result.reasons[1]


def test_missing_calendar_boundaries_are_unknown_even_if_evidence_asserted():
    dates = pd.to_datetime(["2020-01-01", "2022-01-03", "2023-01-03", "2024-01-02", "2025-01-02"])
    candidate = pd.DataFrame({"nav": [100, 110, 121, 133.1, 146.41], "fees": 0., "traded_notional": 0.}, index=dates)
    benchmark = candidate.assign(nav=100.)
    orders = pd.DataFrame(columns=["date", "filled_shares", "price", "fee"])
    result = evaluate_oos(candidate, orders, benchmark, orders, expected_calendar=dates,
                          evidence=dict(pit=True, calendar=True, ledger=True, independent_audit=True))
    assert result.status == "UNKNOWN" and "2021" in result.reasons[0]
    dates = pd.to_datetime(["2021-12-31", "2022-01-03", "2022-12-30", "2023-01-03", "2023-12-29", "2024-01-02", "2024-12-31", "2025-01-02"])
    candidate = pd.DataFrame({"nav": 100., "fees": 0., "traded_notional": 0.}, index=dates)
    result = evaluate_oos(candidate, orders, candidate, orders, expected_calendar=dates,
                          evidence=dict(pit=True, calendar=True, ledger=True, independent_audit=True))
    assert result.status == "UNKNOWN" and "2025" in result.reasons[0]


def test_omitting_middle_session_cannot_become_economic_pass_or_fail():
    dates, candidate, orders, benchmark, bench_orders, evidence, opens = _fixture()
    missing_day = _at(dates, "2023-07-12")
    truncated = dates.drop(missing_day)
    result = evaluate_oos(candidate.loc[truncated], orders, benchmark.loc[truncated], bench_orders,
                          expected_calendar=truncated, evidence=evidence, session_opens=opens.loc[truncated])
    assert result.status == "UNKNOWN" and result.candidate is None
    assert "session dates or close instants" in result.reasons[0]
    # A caller assertion is retained but cannot itself verify a failure.
    failure = evaluate_oos(candidate.loc[truncated], orders, benchmark.loc[truncated], bench_orders,
                           expected_calendar=truncated, evidence=evidence, session_opens=opens.loc[truncated],
                           verified_failures={"audit": "confirmed fabricated position"})
    assert failure.status == "UNKNOWN" and failure.candidate is None
    assert "caller-reported failure (unverified) audit: confirmed fabricated position" in failure.reasons


def test_inserting_a_known_exchange_closure_cannot_pass():
    dates, candidate, orders, benchmark, bench_orders, evidence, opens = _fixture()
    closure = pd.Timestamp("2025-01-09 21:00", tz="UTC")
    forged_dates = dates.union(pd.DatetimeIndex([closure])).sort_values()
    forged_candidate = candidate.reindex(forged_dates).ffill()
    forged_benchmark = benchmark.reindex(forged_dates).ffill()
    forged_opens = opens.reindex(forged_dates)
    forged_opens.loc[closure] = pd.Timestamp("2025-01-09 14:30", tz="UTC")
    result = evaluate_oos(forged_candidate, orders, forged_benchmark, bench_orders,
                          expected_calendar=forged_dates, evidence=evidence, session_opens=forged_opens)
    assert result.status == "UNKNOWN" and "session dates" in result.reasons[0]


def test_wrong_open_and_absent_opens_are_unknown():
    fixture = _fixture()
    fixture[-1].loc[_at(fixture[0], "2024-11-29")] += pd.Timedelta(minutes=1)
    result = _eval(fixture)
    assert result.status == "UNKNOWN" and "opening instants" in result.reasons[0]
    dates, candidate, orders, benchmark, bench_orders, evidence, _ = _fixture()
    result = evaluate_oos(candidate, orders, benchmark, bench_orders,
                          expected_calendar=dates, evidence=evidence)
    assert result.status == "UNKNOWN" and "session opens" in result.reasons[0]


def test_metrics_use_new_york_session_dates_even_in_far_east_timezone():
    dates, candidate, orders, benchmark, bench_orders, evidence, opens = _fixture()
    other_tz = dates.tz_convert("Pacific/Kiritimati")
    candidate = candidate.set_axis(other_tz)
    benchmark = benchmark.set_axis(other_tz)
    opens = opens.set_axis(other_tz)
    result = evaluate_oos(candidate, orders, benchmark, bench_orders,
                          expected_calendar=other_tz, evidence=evidence, session_opens=opens)
    assert result.status == "UNKNOWN" and result.numeric_status == "PASS"
    assert result.candidate.annual_returns[2022] == pytest.approx(.21)
    assert result.candidate.annual_returns[2025] == pytest.approx(.10)


def test_missing_calendar_package_is_unknown_even_with_all_evidence_asserted(monkeypatch):
    from research.high_quality_factors import calendar_check

    dates = pd.DatetimeIndex([
        "2021-12-31 21:00", "2022-01-03 21:00", "2022-12-30 21:00",
        "2023-01-03 21:00", "2023-12-29 21:00", "2024-01-02 21:00",
        "2024-12-31 21:00", "2025-01-02 21:00", "2025-12-31 21:00",
    ], tz="UTC")
    daily = pd.DataFrame({"nav": 100., "fees": 0., "traded_notional": 0.}, index=dates)
    orders = pd.DataFrame(columns=["date", "filled_shares", "price", "fee"])
    opens = pd.Series(dates - pd.Timedelta(hours=6, minutes=30), index=dates)

    def unavailable():
        raise RuntimeError("pinned exchange_calendars is unavailable")

    monkeypatch.setattr(calendar_check, "_dependency", unavailable)
    result = evaluate_oos(daily, orders, daily, orders, expected_calendar=dates, session_opens=opens,
                          evidence=dict(pit=True, calendar=True, ledger=True, independent_audit=True))
    assert result.status == "UNKNOWN" and result.candidate is None
    assert "unavailable" in result.reasons[0]


def test_forged_rising_nav_with_no_orders_cannot_produce_overall_pass():
    dates, candidate, _, benchmark, _, assertions, session_opens = _fixture()
    # There is no position, cash or event evidence for this fabricated NAV.
    candidate = candidate.assign(nav=100 * np.exp(np.arange(len(dates)) * 0.001),
                                 fees=0., traded_notional=0.)
    orders = pd.DataFrame(columns=["date", "filled_shares", "price", "fee"])
    result = evaluate_oos(candidate, orders, benchmark, orders, expected_calendar=dates,
                          evidence=assertions, session_opens=session_opens)
    assert result.numeric_status == "PASS"
    assert result.status == "UNKNOWN"
    assert "caller evidence assertions are not independent verification" in result.reasons


def test_numeric_unknown_when_annual_excess_returns_cannot_be_defined():
    fixture = _fixture()
    # Benchmark is worth zero after 2022 begins: later year anchors are zero.
    fixture[3].loc[fixture[0][1]:, "nav"] = 0.
    result = _eval(fixture)
    assert result.status == "UNKNOWN"
    assert result.numeric_status == "UNKNOWN"
    assert "undefined" in " ".join(result.numeric_reasons)


def test_caller_failure_is_labelled_unverified_even_if_inputs_are_missing():
    fixture = _fixture()
    fixture[1].iloc[-1, fixture[1].columns.get_loc("nav")] = np.nan
    result = _eval(fixture, verified_failures={"audit": "asserted discrepancy"})
    assert result.status == "UNKNOWN"
    assert result.numeric_status == "UNKNOWN"
    assert "caller-reported failure (unverified)" in result.reasons[0]
    assert "unusable inputs" in result.numeric_reasons[0]


def test_caller_reported_failures_do_not_override_numeric_failure_or_pass():
    fixture = _fixture()
    claims = {"audit": "unverified allegation", "lookahead": "retain this finding"}
    passing = _eval(fixture, verified_failures=claims)
    assert passing.status == "UNKNOWN" and passing.numeric_status == "PASS"
    assert "caller-reported failure (unverified) audit: unverified allegation" in passing.reasons
    assert "caller-reported failure (unverified) lookahead: retain this finding" in passing.reasons
    fixture[1].loc[fixture[0][-1], "nav"] = 20
    failing = _eval(fixture, verified_failures=claims)
    assert failing.status == "UNKNOWN" and failing.numeric_status == "FAIL"
    assert "caller-reported failure (unverified) audit: unverified allegation" in failing.reasons
    assert any(reason.startswith("numeric only:") for reason in failing.reasons)
