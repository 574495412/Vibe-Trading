import numpy as np
import pandas as pd
import pytest
from src.factors.registry import Registry
from src.factors.zoo.core.equity_intraday_momentum_252_21 import compute


def panel():
    index = pd.bdate_range('2020-01-01', periods=550)
    opened = pd.DataFrame({'A': np.linspace(20., 45., len(index)), 'B': np.linspace(70., 50., len(index))}, index=index)
    closed = opened * pd.DataFrame({'A': 1.001, 'B': .999}, index=index)
    return {'open': opened, 'close': closed}


def test_exact_product_and_full_history():
    p = panel(); actual = Registry().compute('core_equity_intraday_momentum_252_21', p)
    assert actual.iloc[:251].isna().all().all()
    assert actual.iloc[251]['A'] == pytest.approx(1.001**231 - 1, abs=1e-12)
    assert actual.iloc[251]['B'] == pytest.approx(.999**231 - 1, abs=1e-12)
    for t in [251, 312, 549]:
        direct = (p['close'].iloc[t-251:t-20] / p['open'].iloc[t-251:t-20]).prod() - 1
        np.testing.assert_allclose(actual.iloc[t], direct, atol=1e-12, rtol=0)


def test_daily_adjustment_units_cancel_but_overnight_gaps_are_not_a_day_signal():
    p = panel(); original = compute(p)
    factors = pd.Series(np.geomspace(.01, 100., len(p['open'])), index=p['open'].index)
    scaled = {k: f.mul(factors, axis=0) for k, f in p.items()}
    pd.testing.assert_frame_equal(compute(scaled), original, atol=1e-12, rtol=1e-12)
    # Identical open/close at each date: any cross-day jump is overnight only.
    assert compute({'open': scaled['open'], 'close': scaled['open']}).iloc[251:].eq(0).all().all()


@pytest.mark.parametrize('column,value', [('open', np.nan), ('open', 0.), ('open', -1.), ('close', np.inf), ('close', -2.)])
def test_bad_quote_is_not_a_zero_return_or_missing_open_roll(column, value):
    p = panel(); p[column].iloc[200, 0] = value
    actual = compute(p)
    assert actual['A'].iloc[251:452].isna().all()
    assert pd.notna(actual['A'].iloc[452])


def test_recent_skip_and_future_prefix_are_causal():
    p = panel(); original = compute(p); changed = {k: f.copy() for k, f in p.items()}
    changed['close'].iloc[400:] *= 2
    pd.testing.assert_frame_equal(compute(changed).iloc[:421], original.iloc[:421])
    assert compute(changed).iloc[421, 0] != original.iloc[421, 0]
    truncated = {k: f.iloc[:400] for k, f in p.items()}
    pd.testing.assert_frame_equal(compute(truncated), original.iloc[:400])
