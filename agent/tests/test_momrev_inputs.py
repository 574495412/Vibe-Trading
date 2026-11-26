import numpy as np
import pandas as pd
import pytest
import exchange_calendars as xcals

from backtest.loaders.momrev_inputs import momrev_monthly_inputs
from src.quantlib.momentum_reversal import source_momrev
from src.factors.registry import Registry, RegistryError


def data():
    index = xcals.get_calendar("XNYS").sessions_in_range("2020-01-02", "2024-12-31")
    close = pd.DataFrame({"S.US": 100 * np.exp(np.arange(len(index)) * .001)}, index=index)
    blocked = pd.DataFrame(False, index=index, columns=close.columns)
    decisions = pd.DatetimeIndex(["2023-03-31", "2023-04-28", "2023-05-31"])
    eligible = pd.DataFrame(True, index=decisions, columns=close.columns)
    return close, blocked, decisions, eligible


def test_exact_source_monthly_lags_and_endpoint_oracles():
    close, blocked, dates, eligible = data()
    result = momrev_monthly_inputs(close, blocked, dates, eligible)
    monthly = result["monthly_close"]; panel = result["panel"]
    for day in dates:
        month = day.to_period("M")
        assert panel["momrev_short_momentum"].at[day, "S.US"] == pytest.approx(monthly.at[month-1, "S.US"] / monthly.at[month-6, "S.US"] - 1)
        assert panel["momrev_old_momentum"].at[day, "S.US"] == pytest.approx(monthly.at[month-13, "S.US"] / monthly.at[month-37, "S.US"] - 1)


def test_missing_active_return_not_zero_filled_but_unused_gap_price_irrelevant():
    close, blocked, dates, eligible = data()
    baseline = momrev_monthly_inputs(close, blocked, dates[:1], eligible.iloc[:1])["panel"]
    close.loc["2022-07-05"] = np.nan  # t-8, in neither source window
    unchanged = momrev_monthly_inputs(close, blocked, dates[:1], eligible.iloc[:1])["panel"]
    for key in baseline: pd.testing.assert_frame_equal(baseline[key], unchanged[key])
    close.loc["2022-12-05"] = np.nan
    invalid = momrev_monthly_inputs(close, blocked, dates[:1], eligible.iloc[:1])["panel"]
    assert np.isnan(invalid["momrev_short_momentum"].iloc[0, 0])


def test_nonordinary_identity_guard_in_skipped_year_and_future_prefix_invariance():
    close, blocked, dates, eligible = data()
    baseline = momrev_monthly_inputs(close, blocked, dates, eligible)["panel"]
    changed = close.copy(); changed.loc[changed.index > dates[0]] *= 9
    later = momrev_monthly_inputs(changed, blocked, dates, eligible)["panel"]
    truncated = momrev_monthly_inputs(close.loc[:dates[0]], blocked.loc[:dates[0]], dates[:1], eligible.iloc[:1])["panel"]
    for key in baseline:
        pd.testing.assert_frame_equal(baseline[key].iloc[:1], later[key].iloc[:1], check_exact=True)
        pd.testing.assert_frame_equal(baseline[key].iloc[:1], truncated[key], check_exact=True)
    blocked.loc["2022-07-05"] = True
    actual = momrev_monthly_inputs(close, blocked, dates[:1], eligible.iloc[:1])["panel"]
    assert not actual["selection_eligible"].iloc[0, 0]


def cross_section():
    columns = [f"S{i:02}" for i in range(25)]
    index = pd.DatetimeIndex(["2023-03-31"])
    frame = lambda x: pd.DataFrame([x], index=index, columns=columns)
    return dict(close=frame(np.full(25, 100.)), momrev_short_momentum=frame(np.repeat(np.arange(5.), 5)),
                momrev_old_momentum=frame(np.tile(np.arange(5.), 5)), selection_eligible=frame(np.ones(25, dtype=bool)))


def test_source_opposite_quintiles_binary_only_and_registry_contract():
    panel = cross_section(); result = Registry().compute("core_source_momrev_monthly", panel)
    assert result.iloc[0, 20] == 1. and result.iloc[0, 4] == 0.
    assert result.notna().to_numpy().sum() == 2
    changed = {k: v.iloc[:, ::-1] for k, v in panel.items()}
    pd.testing.assert_frame_equal(result, source_momrev(changed).reindex(columns=result.columns))


def test_separate_source_component_bins_do_not_use_joint_missingness_population():
    panel = cross_section()
    panel["momrev_old_momentum"].iloc[0, :4] = np.nan
    actual = source_momrev(panel)
    a = pd.qcut(panel["momrev_short_momentum"].iloc[0], 5, labels=False, duplicates="drop") + 1
    b = pd.qcut(panel["momrev_old_momentum"].iloc[0], 5, labels=False, duplicates="drop") + 1
    expected = panel["close"] * np.nan
    expected.loc[expected.index[0], a.eq(5) & b.eq(1)] = 1.
    expected.loc[expected.index[0], a.eq(1) & b.eq(5)] = 0.
    pd.testing.assert_frame_equal(actual, expected)


def test_degenerate_source_bins_and_registry_sparse_gate_are_not_rescued():
    panel = cross_section(); panel["momrev_short_momentum"][:] = 1.
    assert source_momrev(panel).isna().all().all()
    with pytest.raises(RegistryError, match=">95% NaN"): Registry().compute("core_source_momrev_monthly", panel)


def test_unknown_eligibility_calendar_and_month_end_rejected():
    close, blocked, dates, eligible = data()
    bad = eligible.astype(object); bad.iloc[0, 0] = None
    with pytest.raises(ValueError): momrev_monthly_inputs(close, blocked, dates, bad)
    with pytest.raises(ValueError): momrev_monthly_inputs(close.iloc[1:], blocked, dates, eligible)
    with pytest.raises(ValueError): momrev_monthly_inputs(close, blocked, dates-pd.Timedelta(days=1), eligible.set_axis(dates-pd.Timedelta(days=1)))
