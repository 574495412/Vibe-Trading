import numpy as np
import pandas as pd
import pytest
from src.factors.zoo.core.sec_drift_eps_surprise import compute


def eps():return pd.DataFrame(np.random.default_rng(1221).normal(2,.4,(81,3)),index=pd.date_range('2020-01-31',periods=81,freq='ME'),columns=['A','B','C'])
def calculate(f):return compute({'fund:basic_eps_snapshot':f})

def test_future_values_and_truncated_history_leave_exact_prefix():
 f=eps();a=calculate(f);other=f.copy();other.iloc[52:]*=-17
 pd.testing.assert_frame_equal(a.iloc[:52],calculate(other).iloc[:52],check_exact=True)
 pd.testing.assert_frame_equal(a.iloc[:52],calculate(f.iloc[:52]),check_exact=True)

def test_no_current_innovation_in_historical_standard_deviation():
 f=eps();a=calculate(f);changed=f.copy();changed.iloc[-1,0]+=2
 # Current numerator increases2;historical innovations/SD are unchanged.
 growth=f-f.shift(12);drift=pd.concat([growth.A.shift(3*j) for j in range(1,9)],axis=1).mean(axis=1);u=growth.A-drift
 sd=pd.Series([u.shift(3*j).iloc[-1] for j in range(1,9)]).std(ddof=1)
 assert calculate(changed).iloc[-1,0]-a.iloc[-1,0]==pytest.approx(2/sd)


def test_source_missing_history_is_skipped_not_filled_or_required_to_have_eight_events():
 f=eps().iloc[:22];a=calculate(f)
 assert a.iloc[:21].isna().all().all() and a.iloc[21].notna().all()
 # At the first valid observation only two prior innovations are available.
 f.iloc[15,0]=np.nan;assert pd.isna(calculate(f).iloc[21,0])


def test_zero_variance_negative_eps_and_nonfinite_inputs():
 f=eps()*0-2;assert calculate(f).isna().all().all()
 f=eps()*-1;assert calculate(f).iloc[-1].notna().all()
 f.iloc[-1,0]=np.inf;assert pd.isna(calculate(f).iloc[-1,0])


@pytest.mark.parametrize('change',[lambda f:f.drop(f.index[8]),lambda f:f.iloc[::-1],lambda f:f.set_axis(f.index.tz_localize('UTC')),lambda f:pd.concat([f,f.iloc[-1:]])])
def test_bad_monthly_clock_rejects(change):
 with pytest.raises(ValueError):calculate(change(eps()))
