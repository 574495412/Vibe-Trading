"""Feature economics, cash clocks and predictive-label ownership contracts."""
import numpy as np
import pandas as pd
import pytest

from backtest.dividend_features import causal_cash_reinvestment_index, dividend_holding_labels, history_window_mask
from backtest.engines.global_equity import GlobalEquityEngine


SYMBOL = "0005.HK"


def bars():
    dates = pd.bdate_range("2025-01-03", "2025-01-20")
    frame = pd.DataFrame({"open": 92.0, "close": 92.0}, index=dates)
    frame.loc["2025-01-03", ["open", "close"]] = 100.0
    frame.loc["2025-01-13", ["open", "close"]] = [90.0, 95.0]
    return frame


def dividend(**updates):
    return {"symbol": SYMBOL, "kind": "dividend", "dividend_id": "div-1", "date": "2025-01-06",
            "announcement_date": "2025-01-02", "declared_currency": "USD", "declared_amount": 1.0,
            "withholding_rate": 0.0, "tax_source": "explicit gross fixture", "source": "fixture declaration",
            "pay_date": "2025-01-10", "pay_notice_date": "2025-01-02", "pay_source": "fixture issuer payment",
            "final_hkd_amount": 8.2, "conversion_date": "2025-01-08", "conversion_known_date": "2025-01-08",
            "conversion_source": "fixture final conversion", **updates}


def quotes():
    return [{"currency": "USD", "date": d, "known_date": d, "hkd_per_unit": v, "source": "fixture observed FX"}
            for d, v in [("2025-01-03", 7.8), ("2025-01-06", 8.0), ("2025-01-07", 7.9), ("2025-01-08", 9.9)]]


def hkd_dividend(**updates):
    e = dividend(**{"declared_currency": "HKD", "declared_amount": 10.0, **updates})
    for k in ["final_hkd_amount", "conversion_date", "conversion_known_date", "conversion_source"]:
        e.pop(k)
    return e


def index(frame=None, events=None, fx=None, **kwargs):
    return causal_cash_reinvestment_index(bars() if frame is None else frame, symbol=SYMBOL,
           events=[dividend()] if events is None else events, fx_observations=quotes() if fx is None else fx, **kwargs)


def test_no_dividend_index_equals_nominal_price_ratio():
    f = bars()
    result = index(f, events=[], fx=[])
    pd.testing.assert_series_equal(result.values, (100*f.close/f.close.iloc[0]).rename(SYMBOL))
    assert not result.censoring and result.segments.eq(0).all()


def test_receivable_revaluation_and_paid_cash_reinvestment_have_separate_clocks():
    result = index()
    assert result.values.loc["2025-01-06"] == pytest.approx(99.8)
    assert result.values.loc["2025-01-07"] == pytest.approx(100.0)
    assert result.values.loc["2025-01-08"] == pytest.approx(99.9)
    assert result.values.loc["2025-01-09"] == pytest.approx(100.2)
    assert result.journal.loc[:"2025-01-10", "cash_reinvested"].eq(0).all()
    paid = result.journal.loc["2025-01-13"]
    assert paid.cash_reinvested == pytest.approx(8.2)
    assert paid.shares_after_reinvestment == pytest.approx(1+8.2/90)
    assert paid.unpaid_claim_value == 0
    assert paid.feature_value == pytest.approx((1+8.2/90)*95)
    assert result.journal.loc["2025-01-14":,"cash_reinvested"].eq(0).all()


def test_same_day_release_does_not_increase_new_dividend_entitled_units():
    f = bars().assign(open=100.0, close=100.0)
    events = [hkd_dividend(), hkd_dividend(dividend_id="div-2", date="2025-01-13", declared_amount=5, pay_date="2025-01-17")]
    result = index(f, events=events, fx=[])
    row = result.journal.loc["2025-01-13"]
    assert row.new_claims == [{"dividend_id": "div-2", "quantity": 1.0}]
    assert row.shares_after_reinvestment == pytest.approx(1.1)
    assert row.unpaid_claim_value == 5.0
    assert row.feature_value == pytest.approx(115.0)


def test_initial_close_purchase_does_not_inherit_old_entitlements():
    result = index(bars().loc["2025-01-06":])
    assert result.journal.cash_reinvested.eq(0).all()
    assert all(not xs for xs in result.journal.new_claims)
    assert result.values.iloc[0] == 100


def test_non_session_contract_date_processed_at_next_observed_session():
    result = index(events=[hkd_dividend(date="2025-01-11", pay_date="2025-01-17")], fx=[])
    assert not result.journal.loc["2025-01-10", "new_claims"]
    assert result.journal.loc["2025-01-13", "new_claims"] == [{"dividend_id": "div-1", "quantity": 1.0}]


def test_future_final_conversion_cannot_change_feature_prefix():
    a = index()
    b = index(events=[dividend(final_hkd_amount=82.0)])
    pd.testing.assert_series_equal(a.values.loc[:"2025-01-08"], b.values.loc[:"2025-01-08"], check_exact=True)
    pd.testing.assert_frame_equal(a.journal.loc[:"2025-01-08"], b.journal.loc[:"2025-01-08"], check_exact=True)
    assert a.values.loc["2025-01-09"] != b.values.loc["2025-01-09"]


def test_future_observed_fx_cannot_change_feature_prefix():
    future = quotes()
    future[2]["hkd_per_unit"] = 79.0
    a, b = index(), index(fx=future)
    pd.testing.assert_series_equal(a.values.loc[:"2025-01-07"], b.values.loc[:"2025-01-07"], check_exact=True)
    assert a.values.loc["2025-01-08"] != b.values.loc["2025-01-08"]


@pytest.mark.parametrize("cut", ["2025-01-03", "2025-01-07", "2025-01-10", "2025-01-13"])
def test_historical_data_truncation_preserves_exact_prefix(cut):
    complete, prefix = index(), index(bars().loc[:cut])
    pd.testing.assert_series_equal(complete.values.loc[:cut], prefix.values, check_exact=True)
    pd.testing.assert_frame_equal(complete.journal.loc[:cut], prefix.journal, check_exact=True)


def test_future_dividend_addition_preserves_prior_features():
    extra = dividend(dividend_id="future-div", date="2025-01-21", announcement_date="2025-01-17", pay_date="2025-01-31")
    a, b = index(), index(events=[dividend(), extra])
    pd.testing.assert_series_equal(a.values, b.values, check_exact=True)
    pd.testing.assert_frame_equal(a.journal, b.journal, check_exact=True)


def test_unsupported_action_requires_explicit_feature_segmentation_and_history_mask():
    action = {"symbol": SYMBOL, "kind": "unsupported", "date": "2025-01-08", "source": "fixture unresolved distribution"}
    with pytest.raises(ValueError, match="UNSUPPORTED_DIVIDEND_FEATURE_ACTION"):
        index(non_dividend_events=[action])
    result = index(non_dividend_events=[action], unsupported_policy="segment")
    assert np.isnan(result.values.loc["2025-01-08"])
    assert result.values.loc["2025-01-09"] == 100
    mask = history_window_mask(result, 3)
    assert not mask.loc["2025-01-08":"2025-01-13"].any()
    assert mask.loc["2025-01-14"]
    assert len(result.censoring) == 1 and not result.censoring[0]["account_action_is_resolved"]
    assert result.journal.loc["2025-01-13", "cash_reinvested"] == 0  # old segment's entitlement cannot be resold as new history


def test_labels_include_only_dividends_earned_inside_the_holding_window():
    f = bars().assign(open=100.0, close=100.0)
    labels = dividend_holding_labels(f, symbol=SYMBOL, events=[hkd_dividend()], fx_observations=[], horizon=5)
    assert labels.values.loc["2025-01-03"] == pytest.approx(.1)
    assert labels.values.loc["2025-01-06"] == 0  # purchaser after ex never inherits the old claim
    assert labels.values.iloc[-5:].isna().all()


def test_forward_label_uses_only_information_at_its_end_not_later_final_fx():
    a = dividend_holding_labels(bars(), symbol=SYMBOL, events=[dividend()], fx_observations=quotes(), horizon=3)
    b = dividend_holding_labels(bars(), symbol=SYMBOL, events=[dividend(final_hkd_amount=82)], fx_observations=quotes(), horizon=3)
    assert a.values.iloc[0] == b.values.iloc[0] == pytest.approx(-.001)  # ending Jan8: 92+7.9, not future 8.2 or 82


def test_labels_censor_unknown_actions_instead_of_inventing_cash():
    action = {"symbol": SYMBOL, "kind": "distribution", "date": "2025-01-08", "source": "fixture unconfirmed child delivery"}
    labels = dividend_holding_labels(bars(), symbol=SYMBOL, events=[], fx_observations=[], horizon=3, non_dividend_events=[action])
    assert np.isnan(labels.values.loc["2025-01-03"])
    assert labels.censoring and labels.censoring[0]["reason"] == "unsupported corporate-action window"


def test_integer_compatible_index_reinvestment_agrees_with_native_cash_execution():
    f = bars().assign(open=100.0, high=100.0, low=100.0, close=100.0, volume=100000)
    event = hkd_dividend()
    features = index(f, events=[event], fx=[])
    config = {"initial_cash":1000,"hk_cash_account":True,"hk_require_explicit_lots":True,"hk_lot_sizes":{SYMBOL:1},
              "hk_all_in_fee_bps":0,"hk_minimum_fee":0,"slippage_hk":0,"interval":"1D","position_adjustment":"rebalance",
              "hk_dividend_contract":"timed_v1","hk_corporate_actions":[event],"hk_dividend_fx_observations":[],
              "hk_settlement_dates":[str(d.date()) for d in pd.bdate_range(f.index[0], "2025-01-23")],"rebalance_mask":["2025-01-03","2025-01-13"]}
    engine = GlobalEquityEngine(config,market="hk")
    engine._execute_bars(f.index,{SYMBOL:f},pd.DataFrame({SYMBOL:f.close}),pd.DataFrame({SYMBOL:1.0},index=f.index),[SYMBOL])
    reinvestment = [x for x in engine.fill_records if str(x.timestamp.date())=="2025-01-13" and x.signed_quantity>0]
    assert len(reinvestment)==1 and reinvestment[0].signed_quantity==1
    assert features.journal.loc["2025-01-13","shares_after_reinvestment"]*10 == pytest.approx(11)


@pytest.mark.parametrize("change", ["duplicate", "unordered", "timezone", "zero_open", "nan_close", "intraday"])
def test_invalid_price_contracts_fail_closed(change):
    f = bars()
    if change=="duplicate": f=pd.concat([f.iloc[:1],f])
    if change=="unordered": f=f.iloc[::-1]
    if change=="timezone": f.index=f.index.tz_localize("Asia/Hong_Kong")
    if change=="zero_open": f.iloc[1,f.columns.get_loc("open")]=0
    if change=="nan_close": f.iloc[1,f.columns.get_loc("close")]=np.nan
    if change=="intraday": f.index=f.index+pd.Timedelta(hours=1)
    with pytest.raises(ValueError): index(f)


def test_missing_fx_fails_without_silently_using_final_amount():
    with pytest.raises(ValueError,match="MISSING_OBSERVED_DIVIDEND_FX"):
        index(fx=[])


def test_feature_api_does_not_accept_other_assets_or_ambiguous_legacy_events():
    with pytest.raises(ValueError,match="this symbol"):
        index(events=[dividend(symbol="0700.HK")])
    with pytest.raises(ValueError,match="ambiguous legacy amount"):
        index(events=[dividend(amount=8.2)])
