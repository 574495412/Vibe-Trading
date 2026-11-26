"""Causal native dividend entitlement, FX, payment and buying-power contracts."""
import pandas as pd
import pytest

from backtest.engines.global_equity import GlobalEquityEngine
from backtest.engines.timed_dividends import TimedDividends
from backtest.models import Position


def event(**updates):
    return {"symbol": "0005.HK", "date": "2025-01-06", "kind": "dividend",
            "dividend_id": "fixture-1", "announcement_date": "2025-01-02",
            "declared_currency": "USD", "declared_amount": 1.0,
            "withholding_rate": .1, "tax_source": "explicit fixture scenario",
            "pay_date": "2025-01-10", "pay_notice_date": "2025-01-02", "pay_source": "fixture pay notice",
            "final_hkd_amount": 8.2, "conversion_date": "2025-01-08",
            "conversion_known_date": "2025-01-08", "conversion_source": "fixture conversion notice",
            "source": "fixture dividend declaration", **updates}


def fx():
    return [{"currency": "USD", "date": date, "known_date": date,
             "hkd_per_unit": rate, "source": "fixture closing FX"}
            for date, rate in [("2025-01-03", 7.8), ("2025-01-06", 8.0),
                               ("2025-01-07", 7.9), ("2025-01-08", 9.9)]]


def engine(events=None, **updates):
    config = {"initial_cash": 1000, "hk_cash_account": True, "hk_require_explicit_lots": True,
              "hk_lot_sizes": {"0005.HK": 1, "0001.HK": 1}, "hk_all_in_fee_bps": 0,
              "hk_minimum_fee": 0, "slippage_hk": 0, "interval": "1D",
              "position_adjustment": "rebalance", "hk_dividend_contract": "timed_v1",
              "hk_corporate_actions": [event()] if events is None else events,
              "hk_dividend_fx_observations": fx(),
              "hk_settlement_dates": [str(d.date()) for d in pd.bdate_range("2025-01-01", "2025-02-28")],
              **updates}
    return GlobalEquityEngine(config, market="hk")


def seed(e, quantity=10):
    e.capital = 0
    e.positions["0005.HK"] = Position("0005.HK", 1, 100, pd.Timestamp("2025-01-03"), quantity)


def step(e, day):
    ts = pd.Timestamp(day)
    data = {"0005.HK": pd.DataFrame({"open": 92, "close": 92}, index=[ts])}
    e.before_rebalance_bar(ts, data, list(data))
    e.after_rebalance_bar(ts, data, list(data))
    return e.capital, e.available_cash(ts)


def test_fx_final_conversion_and_payment_have_distinct_clocks():
    e = engine()
    seed(e)
    expected = [("2025-01-06", 70.2, 0), ("2025-01-07", 72, 0), ("2025-01-08", 71.1, 0),
                ("2025-01-09", 73.8, 0), ("2025-01-10", 73.8, 0), ("2025-01-13", 73.8, 73.8)]
    for day, capital, available in expected:
        assert step(e, day) == pytest.approx((capital, available))
    assert e._timed_dividend_claims[0]["settled"]
    count = len(e._timed_dividend_journal)
    assert step(e, "2025-02-10") == pytest.approx((73.8, 73.8))
    assert len(e._timed_dividend_journal) == count  # settled HKD cannot float with later FX


def test_future_final_amount_and_fx_do_not_change_earlier_marks():
    a, b = TimedDividends([event()], fx()), TimedDividends([event(final_hkd_amount=80)],
                fx() + [{"currency": "USD", "date": "2025-01-09", "known_date": "2025-01-09",
                         "hkd_per_unit": 99, "source": "future quote"}])
    for day in ["2025-01-06", "2025-01-07", "2025-01-08"]:
        assert a.mark("fixture-1", day) == b.mark("fixture-1", day)
    assert a.mark("fixture-1", "2025-01-09")["net_hkd_per_share"] != b.mark("fixture-1", "2025-01-09")["net_hkd_per_share"]


def test_sold_parent_does_not_remove_unpaid_entitlement():
    e = engine()
    seed(e)
    step(e, "2025-01-06")
    e._close_position("0005.HK", 92, pd.Timestamp("2025-01-07"), "fixture actual native sale")
    assert "0005.HK" not in e.positions
    step(e, "2025-01-09")
    assert e._cash_receivables[0]["amount"] == pytest.approx(73.8)
    assert e._timed_dividend_claims[0]["quantity"] == 10
    step(e, "2025-01-13")
    assert e._timed_dividend_claims[0]["settled"]


def test_unknown_payment_zero_observes_later_notice_before_recognition():
    e = engine([event(pay_notice_date="2025-01-09")], hk_unknown_cash_claim_value="zero")
    seed(e)
    for day in ["2025-01-06", "2025-01-08", "2025-01-09"]:
        assert step(e, day) == (0, 0)
    assert step(e, "2025-01-10") == pytest.approx((73.8, 0))
    assert step(e, "2025-01-13") == pytest.approx((73.8, 73.8))


@pytest.mark.parametrize("mode,marked", [("gross", 70.2), ("zero", 0)])
def test_unknown_payment_is_never_spendable(mode, marked):
    e = engine([event(pay_date=None, pay_notice_date=None)], hk_unknown_cash_claim_value=mode)
    seed(e)
    assert step(e, "2025-01-06") == pytest.approx((marked, 0))
    step(e, "2025-02-10")
    assert e.available_cash(pd.Timestamp("2025-02-10")) == 0


def test_payment_on_weekend_and_late_conversion_notice_do_not_release_early():
    e = engine([event(pay_date="2025-01-11", conversion_known_date="2025-01-13")])
    seed(e)
    step(e, "2025-01-06")
    assert step(e, "2025-01-13") == pytest.approx((89.1, 0))
    assert step(e, "2025-01-14") == pytest.approx((73.8, 73.8))


def test_hkd_fixed_dividend_requires_no_fx_but_still_waits_for_payment():
    ev = event(declared_currency="HKD", declared_amount=2)
    for field in ["final_hkd_amount", "conversion_date", "conversion_known_date", "conversion_source"]:
        ev.pop(field)
    e = engine([ev], hk_dividend_fx_observations=[])
    seed(e)
    assert step(e, "2025-01-06") == pytest.approx((18, 0))
    assert step(e, "2025-01-13") == pytest.approx((18, 18))


def test_cny_rates_are_hkd_per_unit_and_final_conversion_is_not_spot():
    e = event(declared_currency="CNY", declared_amount=2)
    quotes = [{"currency": "CNY", "date": "2025-01-03", "known_date": "2025-01-03",
               "hkd_per_unit": 1.08, "source": "fixture CNY/HKD"}]
    book = TimedDividends([e], quotes)
    assert book.mark("fixture-1", "2025-01-06")["net_hkd_per_share"] == pytest.approx(1.944)
    assert book.mark("fixture-1", "2025-01-09")["net_hkd_per_share"] == pytest.approx(7.38)


def native_case(final=8.2, **event_overrides):
    dates = pd.bdate_range("2025-01-02", "2025-01-20")
    e = engine([event(final_hkd_amount=final, **event_overrides)], cash_rebalance_retry_sessions=5,
               rebalance_mask=["2025-01-02", "2025-01-10"])
    frames = {s: pd.DataFrame({"open": price, "high": price, "low": price, "close": price,
                              "volume": 100000}, index=dates) for s, price in [("0005.HK", 100.), ("0001.HK", 10.)]}
    frames["0005.HK"].loc["2025-01-06":, ["open", "high", "low", "close"]] = 92.
    targets = pd.DataFrame({"0005.HK": 1., "0001.HK": 0.}, index=dates)
    targets.loc["2025-01-10":] = [.8, .2]
    e._execute_bars(dates, frames, pd.DataFrame({s: f.close for s, f in frames.items()}), targets, list(frames))
    return e


def test_native_fill_waits_for_paid_dividend_before_sale_cash_matures():
    e = native_case()
    buys = [f for f in e.fill_records if f.symbol == "0001.HK" and f.signed_quantity > 0]
    assert buys and buys[0].timestamp == pd.Timestamp("2025-01-13")
    assert buys[0].signed_quantity == 7
    assert all(j["available_cash"] >= -1e-8 for j in e._cash_journal)
    assert e._timed_dividend_claims[0]["quantity"] == 10
    sales = [r for r in e._cash_receivables if r["kind"] == "sale" and r["date"] == "2025-01-14"]
    assert sales and sales[0]["amount"] > 0  # Jan13 buy cannot use this locked sale


def test_future_conversion_perturbation_preserves_actual_native_account_prefix():
    a, b = native_case(), native_case(final=80)
    cutoff = pd.Timestamp("2025-01-08")
    assert [r for r in a.equity_snapshots if r.timestamp <= cutoff] == [r for r in b.equity_snapshots if r.timestamp <= cutoff]
    assert [f for f in a.fill_records if f.timestamp <= cutoff] == [f for f in b.fill_records if f.timestamp <= cutoff]
    assert [j for j in a._timed_dividend_journal if j["date"] <= str(cutoff.date())] == [j for j in b._timed_dividend_journal if j["date"] <= str(cutoff.date())]
    assert a.equity_snapshots[-1].equity != b.equity_snapshots[-1].equity


@pytest.mark.parametrize("updates", [
    {"declared_currency": "EUR"}, {"declared_amount": True}, {"declared_amount": float("nan")},
    {"withholding_rate": -.1}, {"withholding_rate": 1.1}, {"tax_source": ""},
    {"announcement_date": "2025-01-06"}, {"amount": 8.2}, {"pay_date": "2025-01-05"},
    {"pay_notice_date": "2025-01-13"}, {"conversion_date": "2025-01-14"},
    {"conversion_known_date": "2025-01-07"}, {"conversion_source": ""},
    {"dividend_id": ""}, {"date": "20250106"},
])
def test_ambiguous_or_unevidenced_event_contracts_fail(updates):
    with pytest.raises(ValueError):
        TimedDividends([event(**updates)], fx())


def test_missing_stale_and_duplicate_fx_are_rejected():
    with pytest.raises(ValueError, match="MISSING_OBSERVED_DIVIDEND_FX"):
        TimedDividends([event()], []).mark("fixture-1", "2025-01-06")
    with pytest.raises(ValueError, match="STALE_OBSERVED_DIVIDEND_FX"):
        TimedDividends([event()], fx()[:1], max_age_days=1).mark("fixture-1", "2025-01-06")
    with pytest.raises(ValueError, match="duplicate"):
        TimedDividends([event()], fx() + fx()[:1])
    with pytest.raises(ValueError, match="duplicate timed dividend"):
        TimedDividends([event(), event(dividend_id="same entitlement other id")], fx())


def test_unknown_final_conversion_cannot_become_spendable_estimated_hkd():
    ev = event()
    for field in ["final_hkd_amount", "conversion_date", "conversion_known_date", "conversion_source"]:
        ev.pop(field)
    e = engine([ev])
    seed(e)
    step(e, "2025-01-06")
    with pytest.raises(ValueError, match="MISSING_DIVIDEND_FINAL_CONVERSION"):
        step(e, "2025-01-13")


def test_aggregate_overflow_cannot_mutate_native_cash_to_infinity():
    e = engine([event(final_hkd_amount=1e308, conversion_date="2025-01-03", conversion_known_date="2025-01-03")])
    seed(e)
    with pytest.raises(ValueError, match="NONFINITE_NATIVE_DIVIDEND_CLAIM"):
        step(e, "2025-01-06")
    assert e.capital == 0 and e._cash_receivables[0]["amount"] == 0


def test_undisclosed_fixing_day_preserves_native_money_and_known_date_gate():
    a, b = native_case(), native_case(conversion_date=None)
    assert a.equity_snapshots == b.equity_snapshots and a.fill_records == b.fill_records
    marks = {m["date"]: m for m in b._timed_dividend_journal}
    assert marks["2025-01-08"]["phase"] == "observed_fx_estimate"
    assert marks["2025-01-09"]["phase"] == "final_conversion"
    assert marks["2025-01-09"]["conversion_date"] is None
    assert marks["2025-01-09"]["conversion_date_status"] == "not_disclosed"
    assert not marks["2025-01-10"]["released"] and marks["2025-01-13"]["released"]


def test_fixing_can_precede_a_conservative_declaration_evidence_day():
    e = engine([event(conversion_date="2025-01-01", conversion_known_date="2025-01-03")], hk_dividend_fx_observations=[])
    seed(e)
    assert step(e, "2025-01-06") == pytest.approx((73.8, 0))
    assert step(e, "2025-01-13") == pytest.approx((73.8, 73.8))


def test_final_publication_can_precede_a_later_reaffirming_declaration():
    book = TimedDividends([event(announcement_date="2025-01-03", conversion_date="2025-01-01", conversion_known_date="2025-01-02")], [])
    assert book.mark("fixture-1", "2025-01-06")["net_hkd_per_share"] == pytest.approx(7.38)
    with pytest.raises(ValueError, match="unearned"):
        book.mark("fixture-1", "2025-01-03")


@pytest.mark.parametrize("missing", ["conversion_date", "conversion_known_date", "conversion_source"])
def test_explicit_unknown_fixing_does_not_permit_an_incomplete_known_amount_bundle(missing):
    ev = event(conversion_date=None)
    del ev[missing]
    with pytest.raises(ValueError, match="complete conversion bundle"):
        TimedDividends([ev], fx())


def test_timed_mode_is_explicit_and_cannot_accept_old_dividend_catalog():
    with pytest.raises(ValueError, match="dividend_id"):
        engine([{"symbol": "0005.HK", "date": "2025-01-06", "kind": "dividend", "amount": 2, "source": "old fixture"}])
    with pytest.raises(ValueError, match="explicit timed_v1"):
        engine(hk_dividend_contract="legacy")
    with pytest.raises(ValueError, match="HK cash"):
        engine(hk_cash_account=False)


@pytest.mark.parametrize("rights_from,expected", [("2025-01-09", 11), ("2025-01-10", 10)])
def test_only_evidenced_eligible_bonus_units_receive_timed_dividend(rights_from, expected):
    bonus = {"symbol": "0005.HK", "date": "2025-01-06", "kind": "bonus",
             "hk_bonus_entitlement_contract": True, "bonus_numerator": 1, "bonus_denominator": 10,
             "custody_status": "unconfirmed", "notice_date": "2025-01-02", "record_date": "2025-01-07",
             "fractional_policy": "reject_nonintegral", "dividends_from": rights_from,
             "rights_notice_date": "2025-01-07", "rights_source": "fixture later rights", "source": "fixture bonus"}
    e = engine([bonus, event(date="2025-01-09")], hk_bonus_claim_value="zero")
    seed(e)
    step(e, "2025-01-06")
    step(e, "2025-01-09")
    assert e._timed_dividend_claims[0]["quantity"] == expected
    assert e._cash_receivables[-1]["amount"] == pytest.approx(expected * 7.38)
