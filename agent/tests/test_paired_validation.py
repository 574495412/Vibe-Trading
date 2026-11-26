import numpy as np
import pandas as pd
import pytest

from backtest.validation import paired_block_bootstrap


def returns():
    dates = pd.date_range('2020-01-31', periods=42, freq='ME')
    a = pd.Series(np.random.default_rng(41).normal(.015, .05, 42), index=dates)
    b = pd.Series(np.random.default_rng(42).normal(.01, .045, 42), index=dates)
    return a, b


def test_identical_paired_paths_have_zero_uncertainty():
    a, _ = returns()
    r = paired_block_bootstrap(a, a, block_length=6, n_bootstrap=1000)
    assert r['cagr_spread'] == 0 and r['positive_resample_fraction'] == 0
    assert r['intervals'][0]['cagr_spread_lower'] == r['intervals'][0]['cagr_spread_upper'] == 0


def test_opposite_spread_symmetry_and_reproducibility():
    a, b = returns()
    r = paired_block_bootstrap(a, b, block_length=6, n_bootstrap=1000)
    again = paired_block_bootstrap(a, b, block_length=6, n_bootstrap=1000)
    reverse = paired_block_bootstrap(b, a, block_length=6, n_bootstrap=1000)
    assert r == again
    assert r['cagr_spread'] == pytest.approx(-reverse['cagr_spread'])
    assert r['intervals'][0]['cagr_spread_lower'] == pytest.approx(-reverse['intervals'][0]['cagr_spread_upper'])


def test_point_cagr_matches_seeded_native_equity_formula():
    a, b = returns()
    years = 1276 / 365.25
    r = paired_block_bootstrap(a, b, block_length=3, n_bootstrap=1000, annualization=len(a)/years)
    expected = np.prod(1+a) ** (1/years) - np.prod(1+b) ** (1/years)
    assert r['cagr_spread'] == pytest.approx(expected, abs=1e-12)


def test_larger_family_tail_is_wider_on_identical_draws():
    a, b = returns()
    r = paired_block_bootstrap(a, b, block_length=6, n_bootstrap=10000, family_sizes=(1,8))
    small, large = r['intervals']
    assert large['cagr_spread_lower'] <= small['cagr_spread_lower']
    assert large['cagr_spread_upper'] >= small['cagr_spread_upper']


def test_matches_independent_scalar_circular_resampling():
    a, b = returns(); seed=17; reps=1000; block=6
    rng=np.random.default_rng(seed); spreads=[]
    for _ in range(reps):
        starts=rng.integers(0,len(a),size=7)
        indices=[(int(start)+j)%len(a) for start in starts for j in range(block)][:len(a)]
        ca=np.prod(1+a.iloc[indices].to_numpy()) ** (12/len(a))-1
        cb=np.prod(1+b.iloc[indices].to_numpy()) ** (12/len(b))-1
        spreads.append(ca-cb)
    r=paired_block_bootstrap(a,b,block_length=block,n_bootstrap=reps,seed=seed)
    assert r['intervals'][0]['cagr_spread_lower'] == pytest.approx(np.quantile(spreads,.025), abs=1e-12)
    assert r['intervals'][0]['cagr_spread_upper'] == pytest.approx(np.quantile(spreads,.975), abs=1e-12)


@pytest.mark.parametrize('bad', [np.nan, np.inf, -1., -2.])
def test_missing_or_total_loss_return_is_not_dropped(bad):
    a,b=returns();a.iloc[5]=bad
    with pytest.raises(ValueError,match='complete finite'):
        paired_block_bootstrap(a,b,block_length=6,n_bootstrap=1000)


@pytest.mark.parametrize('kwargs', [{'block_length':22},{'block_length':True},{'family_sizes':(80,)},{'confidence':1},{'annualization':0},{'seed':-1}])
def test_invalid_contract(kwargs):
    a,b=returns();options={'block_length':6,'n_bootstrap':1000,**kwargs}
    with pytest.raises(ValueError):paired_block_bootstrap(a,b,**options)


def test_pair_alignment_is_exact_and_chronological():
    a,b=returns()
    with pytest.raises(ValueError,match='matching'):
        paired_block_bootstrap(a,b.iloc[::-1],block_length=6,n_bootstrap=1000)
    with pytest.raises(ValueError,match='chronological'):
        paired_block_bootstrap(a.iloc[::-1],b.iloc[::-1],block_length=6,n_bootstrap=1000)
