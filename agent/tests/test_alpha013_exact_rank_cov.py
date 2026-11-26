from fractions import Fraction
import numpy as np
import pandas as pd
import pytest
from src.factors.registry import Registry
from src.factors.zoo.core.alpha013_exact_rank_cov import compute


def test_timeconstant_price_ranks_keep_exact_zero_covariance_ties():
    rng=np.random.default_rng(71);dates=pd.bdate_range('2020-01-01',periods=60);columns=list('ABCDEFGH')
    close=pd.DataFrame(np.tile(np.arange(1,9),(60,1)),index=dates,columns=columns,dtype=float)
    volume=pd.DataFrame(rng.integers(1,10000,(60,8)),index=dates,columns=columns,dtype=float)
    exact=Registry().compute('core_alpha013_exact_rank_cov',dict(close=close,volume=volume))
    assert exact.iloc[-1].eq(-4.5/8).all()
    legacy=Registry().compute('alpha101_013',dict(close=close,volume=volume))
    assert legacy.iloc[-1].nunique()>1


def test_rational_covariance_order_matches_nested_ranks_with_ties():
    rng=np.random.default_rng(151);dates=pd.bdate_range('2020-01-01',periods=12);columns=list('ABCDEFGH')
    close=pd.DataFrame(rng.integers(1,6,(12,8)),index=dates,columns=columns,dtype=float)
    volume=pd.DataFrame(rng.integers(1,8,(12,8)),index=dates,columns=columns,dtype=float)
    result=compute(dict(close=close,volume=volume))
    for day in dates[4:]:
        pos=dates.get_loc(day);ranks=[]
        for frame in [close,volume]:
            block=frame.iloc[pos-4:pos+1];ranks.append(block.rank(axis=1,method='average',pct=True))
        covariance=[]
        for symbol in columns:
            x=[Fraction(float(v)).limit_denominator(16)for v in ranks[0][symbol]]
            y=[Fraction(float(v)).limit_denominator(16)for v in ranks[1][symbol]]
            mx=sum(x)/5;my=sum(y)/5
            covariance.append(sum((a-mx)*(b-my)for a,b in zip(x,y))/4)
        for i,symbol in enumerate(columns):
            lower=sum(v<covariance[i]for v in covariance);equal=sum(v==covariance[i]for v in covariance)
            expected=-(lower+Fraction(equal+1,2))/8
            assert result.at[day,symbol]==float(expected)


def test_price_and_volume_positive_unit_rescaling_preserves_output():
    rng=np.random.default_rng(31);frame=pd.DataFrame(rng.uniform(1,100,(40,8)))
    volume=pd.DataFrame(rng.integers(1,1000,(40,8)))
    pd.testing.assert_frame_equal(compute(dict(close=frame,volume=volume)),compute(dict(close=frame*100,volume=volume*100)),check_exact=True)


def test_unknown_varying_cohort_does_not_get_filled():
    frame=pd.DataFrame(np.arange(80).reshape(10,8),dtype=float)+1;volume=frame.iloc[::-1].reset_index(drop=True)
    frame.iloc[7,0]=np.nan
    assert compute(dict(close=frame,volume=volume)).iloc[-1].isna().all()
    frame.iloc[7,0]=57
    volume.iloc[7,0]=np.nan
    assert compute(dict(close=frame,volume=volume)).iloc[-1].isna().all()
