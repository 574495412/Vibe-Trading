import numpy as np
import pandas as pd
import pytest

from src.factors.zoo.core import equity_lowvol36m, equity_mom12m, equity_npy24m


def panel():
    index = pd.date_range('2018-01-31', periods=80, freq='ME')
    rng = np.random.default_rng(372)
    return {
        'close': pd.DataFrame(100 * np.exp(rng.normal(.01, .05, (80, 4)).cumsum(axis=0)), index=index),
        'fund:reported_shares': pd.DataFrame(np.tile(np.arange(120, 40, -1)[:, None], (1, 4)), index=index),
        'fund:trailing_dividend_yield': pd.DataFrame(.02, index=index, columns=range(4)),
    }


def test_formula_and_share_repurchase_direction():
    p = panel()
    result = equity_npy24m.compute(p)
    assert result.iloc[40, 0] == pytest.approx(.02 + 1 - 80 / np.mean(np.arange(103, 79, -1)))
    assert result.iloc[40, 0] > .02
    p['fund:reported_shares'] *= 1000
    pd.testing.assert_frame_equal(result, equity_npy24m.compute(p))
    price = p['close'].iloc[4:41, 0].to_numpy()
    assert equity_lowvol36m.compute(p).iloc[40, 0] == pytest.approx(-np.std(price[1:] / price[:-1] - 1))
    assert equity_mom12m.compute(p).iloc[40, 0] == pytest.approx(p['close'].iloc[39, 0] / p['close'].iloc[28, 0] - 1)


@pytest.mark.parametrize('module', [equity_lowvol36m, equity_mom12m, equity_npy24m])
def test_future_independence_and_missing_month(module):
    p = panel()
    clean = module.compute(p)
    altered = {k: f.copy() for k, f in p.items()}
    for f in altered.values():
        f.iloc[50:] *= 7
    pd.testing.assert_frame_equal(clean.iloc[:50], module.compute(altered).iloc[:50])
    with pytest.raises(ValueError, match='consecutive'):
        module.compute({k: f.drop(f.index[35]) for k, f in p.items()})
    for dep in module.__alpha_meta__['columns_required']:
        missing = {k: f.copy() for k, f in p.items()}
        missing[dep].iloc[40, 0] = np.nan
        assert np.isnan(module.compute(missing).iloc[40, 0])
