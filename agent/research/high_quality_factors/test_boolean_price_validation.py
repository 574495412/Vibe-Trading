"""A boolean must never become a $1 price through float conversion."""

import numpy as np
import pandas as pd
import pytest

from research.high_quality_factors.cash_replay import replay_cash_account
from research.high_quality_factors.evaluation import _ledger as validate_evaluation_ledger
from research.high_quality_factors.ledger_audit import audit_ledger
from research.high_quality_factors.momentum import momentum_252_21
from research.high_quality_factors.rank_diagnostic import monthly_rank_ic
from research.high_quality_factors.strategy_audit import audit_strategy
from research.high_quality_factors.test_cash_replay import fixture as cash_fixture
from research.high_quality_factors.test_ledger_audit import _ledger
from research.high_quality_factors.test_strategy_audit import sample


def _with_bool(frame, form):
    bad = frame.copy()
    name = bad.columns[0]
    if form == "native":
        bad[name] = True
    elif form == "nullable":
        bad[name] = pd.Series(True, index=bad.index, dtype="boolean")
    elif form == "category":
        bad[name] = pd.Categorical([True] + [1.5] * (len(bad) - 1))
    else:
        bad[name] = bad[name].astype(object)
        bad.at[bad.index[0], name] = True if form == "python" else np.bool_(True)
    return bad


def _with_complex(frame, form):
    bad = frame.copy()
    name = bad.columns[0]
    if form == "native":
        bad[name] = bad[name].astype(complex) + 3j
    elif form == "category":
        bad[name] = pd.Categorical([1 + 3j] + [1.5] * (len(bad) - 1))
    else:
        bad[name] = bad[name].astype(object)
        bad.at[bad.index[0], name] = 1 + 3j if form == "python" else np.complex128(1 + 3j)
    return bad


@pytest.mark.parametrize("form", ["native", "nullable", "python", "numpy", "category"])
def test_factor_rejects_boolean_prices_even_when_coercion_would_succeed(form):
    index = pd.bdate_range("2020-01-01", periods=253)
    prices = pd.DataFrame({"A": 100., "B": 101.}, index=index)
    with pytest.raises(ValueError, match="boolean"):
        momentum_252_21(_with_bool(prices, form))


@pytest.mark.parametrize("panel", ["open", "close"])
@pytest.mark.parametrize("form", ["native", "nullable", "python", "numpy", "category"])
def test_replay_rejects_boolean_price_even_when_unused(panel, form):
    dates, opens, closes, scores, eligible = cash_fixture()
    if panel == "open":
        opens = _with_bool(opens, form)
    else:
        closes = _with_bool(closes, form)
    with pytest.raises(ValueError, match="boolean"):
        replay_cash_account(opens, closes, scores, eligible, [dates[1]],
                            confirmed_no_corporate_actions_or_delistings=True)


@pytest.mark.parametrize("panel", ["open", "close"])
@pytest.mark.parametrize("form", ["native", "nullable", "python", "numpy", "category"])
def test_independent_ledger_rejects_boolean_prices(panel, form):
    daily, positions, orders, events, opens, closes, open_times, close_times = _ledger()
    if panel == "open":
        opens = _with_bool(opens, form)
    else:
        closes = _with_bool(closes, form)
    with pytest.raises(ValueError, match="boolean"):
        audit_ledger(daily, positions, orders, events, opens, closes, open_times, close_times)


@pytest.mark.parametrize("panel", ["adjusted", "open", "close"])
@pytest.mark.parametrize("form", ["native", "nullable", "python", "numpy", "category"])
def test_independent_strategy_audit_rejects_boolean_prices(sample, panel, form):
    adjusted, opens, closes, member, known, scores, actions, results, _ = sample
    if panel == "adjusted":
        adjusted = _with_bool(adjusted, form)
    elif panel == "open":
        opens = _with_bool(opens, form)
    else:
        closes = _with_bool(closes, form)
    result = results[False]
    with pytest.raises(ValueError, match="boolean"):
        audit_strategy(adjusted, opens, closes, member, known, scores, result.daily,
                       result.positions, result.orders, result.selections, result.events, actions)


def test_rank_diagnostic_rejects_boolean_adjusted_price():
    idx = pd.date_range("2005-01-01", periods=30, freq="B", tz="America/New_York")
    prices = pd.DataFrame({"A": 100., "B": 101.}, index=idx)
    members = pd.DataFrame(True, index=idx, columns=prices.columns)
    with pytest.raises(ValueError, match="boolean"):
        monthly_rank_ic(_with_bool(prices, "python"), members, prices)


def test_numeric_evaluation_rejects_boolean_fill_price():
    daily, _, orders, _, opens, _, _, _ = _ledger()
    orders["price"] = orders["price"].astype(object)
    orders.at[0, "price"] = True
    with pytest.raises(ValueError, match="non-boolean price"):
        validate_evaluation_ledger(daily, orders, opens.index)


def test_existing_missing_price_semantics_are_preserved():
    dates, opens, closes, scores, eligible = cash_fixture()
    opens.at[dates[2], "A"] = np.nan
    closes.at[dates[2], "B"] = np.nan
    result = replay_cash_account(opens, closes, scores, eligible, [dates[1]],
                                 confirmed_no_corporate_actions_or_delistings=True)
    assert result.orders.iloc[0].status == "unfilled"
    idx = pd.bdate_range("2020-01-01", periods=253)
    adjusted = pd.DataFrame({"A": 100., "B": 101.}, index=idx)
    adjusted.iloc[-1, 0] = np.nan
    assert pd.isna(momentum_252_21(adjusted).iloc[-1, 0])


@pytest.mark.parametrize("form", ["native", "python", "numpy", "category"])
def test_factor_rejects_complex_prices(form):
    idx = pd.bdate_range("2020-01-01", periods=253)
    prices = pd.DataFrame({"A": 100., "B": 101.}, index=idx)
    with pytest.raises(ValueError, match="complex"):
        momentum_252_21(_with_complex(prices, form))


@pytest.mark.parametrize("panel", ["open", "close"])
@pytest.mark.parametrize("form", ["native", "python", "numpy", "category"])
def test_replay_rejects_complex_prices(panel, form):
    dates, opens, closes, scores, eligible = cash_fixture()
    if panel == "open":
        opens = _with_complex(opens, form)
    else:
        closes = _with_complex(closes, form)
    with pytest.raises(ValueError, match="complex"):
        replay_cash_account(opens, closes, scores, eligible, [dates[1]],
                            confirmed_no_corporate_actions_or_delistings=True)


@pytest.mark.parametrize("panel", ["open", "close"])
@pytest.mark.parametrize("form", ["native", "python", "numpy", "category"])
def test_independent_ledger_rejects_complex_prices(panel, form):
    daily, positions, orders, events, opens, closes, open_times, close_times = _ledger()
    if panel == "open":
        opens = _with_complex(opens, form)
    else:
        closes = _with_complex(closes, form)
    with pytest.raises(ValueError, match="complex"):
        audit_ledger(daily, positions, orders, events, opens, closes, open_times, close_times)


@pytest.mark.parametrize("panel", ["adjusted", "open", "close"])
@pytest.mark.parametrize("form", ["native", "python", "numpy", "category"])
def test_independent_strategy_audit_rejects_complex_prices(sample, panel, form):
    adjusted, opens, closes, member, known, scores, actions, results, _ = sample
    if panel == "adjusted":
        adjusted = _with_complex(adjusted, form)
    elif panel == "open":
        opens = _with_complex(opens, form)
    else:
        closes = _with_complex(closes, form)
    result = results[False]
    with pytest.raises(ValueError, match="complex"):
        audit_strategy(adjusted, opens, closes, member, known, scores, result.daily,
                       result.positions, result.orders, result.selections, result.events, actions)


def test_rank_diagnostic_rejects_complex_adjusted_price():
    idx = pd.date_range("2005-01-01", periods=30, freq="B", tz="America/New_York")
    prices = pd.DataFrame({"A": 100., "B": 101.}, index=idx)
    members = pd.DataFrame(True, index=idx, columns=prices.columns)
    with pytest.raises(ValueError, match="complex"):
        monthly_rank_ic(_with_complex(prices, "numpy"), members, prices)


def test_numeric_evaluation_rejects_complex_fill_price():
    daily, _, orders, _, opens, _, _, _ = _ledger()
    orders["price"] = orders["price"].astype(object)
    orders.at[0, "price"] = np.complex128(10 + 3j)
    with pytest.raises(ValueError, match="complex"):
        validate_evaluation_ledger(daily, orders, opens.index)
