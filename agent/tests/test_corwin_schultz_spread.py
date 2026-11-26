import numpy as np
import pandas as pd
import pytest
import exchange_calendars as xcals
from backtest.loaders.corwin_schultz_spread import monthly_corwin_schultz

@pytest.fixture
def inputs():
    cal=xcals.get_calendar('XNYS',start='2023-01-01',end='2023-04-30')
    index=cal.sessions_in_range('2023-01-03','2023-03-31')
    p={name:pd.DataFrame({'A':value,'B':value*2},index=index)for name,value in [('high',102.),('low',98.),('close',100.)]}
    v=pd.DataFrame(100.,index=index,columns=['A','B']);m=pd.DataFrame(False,index=index,columns=v.columns)
    return p,v,m,pd.DatetimeIndex(['2023-01-31','2023-02-28','2023-03-31'])

def run(p,v,m,d):return monthly_corwin_schultz(p,v,d,event_mask=m)

def test_constant_range_known_spread_and_scale_invariance(inputs):
    p,v,m,d=inputs;r=run(p,v,m,d)
    np.testing.assert_allclose(r['spread'].to_numpy(),.04,atol=1e-14,rtol=0)
    assert r['daily_spread'].iloc[0].isna().all()
    altered={k:x*5 for k,x in p.items()}
    np.testing.assert_allclose(run(altered,v,m,d)['spread'],r['spread'],atol=1e-14,rtol=0)

@pytest.mark.parametrize('bad',['volume_zero','range_equal','range_reversed','close_outside'])
def test_bad_bar_no_range_imputation_and_twelve_pair_minimum(inputs,bad):
    p,v,m,d=inputs;source=p['close'].index[p['close'].index.month==2][:10]
    if bad=='volume_zero':v.loc[source,'A']=0
    if bad=='range_equal':p['high'].loc[source,'A']=98
    if bad=='range_reversed':p['high'].loc[source,'A']=97
    if bad=='close_outside':p['close'].loc[source,'A']=110
    r=run(p,v,m,d)
    assert r['daily_spread'].loc[source,'A'].isna().all()
    assert pd.isna(r['spread'].loc[d[1],'A'])and r['spread'].B.notna().all()
    assert r['spread'].loc[d[2],'A']==pytest.approx(.04)

def test_action_crossing_source_month_and_previous_session(inputs):
    p,v,m,d=inputs;m.loc['2023-01-31','A']=True;r=run(p,v,m,d)['spread']
    assert r.A.iloc[:2].isna().all()and r.A.iloc[2]==pytest.approx(.04)

def test_future_ohlc_volume_and_prefix_invariance(inputs):
    p,v,m,d=inputs;r=run(p,v,m,d)['spread']
    changed={k:f.copy()for k,f in p.items()};v2=v.copy()
    for f in changed.values():f.loc['2023-03-01':]*=7
    v2.loc['2023-03-01':]*=11
    pd.testing.assert_frame_equal(r.iloc[:2],run(changed,v2,m,d[:2])['spread'],check_exact=True)
    pd.testing.assert_frame_equal(r.iloc[:2],run({k:f.loc[:d[1]]for k,f in p.items()},v.loc[:d[1]],m.loc[:d[1]],d[:2])['spread'],check_exact=True)

def test_grid_and_monthend_validation(inputs):
    p,v,m,d=inputs;drop=v.index[3]
    with pytest.raises(ValueError,match='Complete XNYS'):
        run({k:f.drop(drop)for k,f in p.items()},v.drop(drop),m.drop(drop),d)
    with pytest.raises(ValueError,match='Completed XNYS'):
        run(p,v,m,pd.DatetimeIndex(['2023-03-30']))

def test_daily_clipping_precedes_monthly_aggregation(inputs):
    p,v,m,d=inputs
    p['close'].loc[v.index[9],'A']=102
    day=v.index[10]
    for name,value in [('high',104.),('low',102.),('close',103.)]:p[name].loc[day,'A']=value
    r=run(p,v,m,d);assert (r['daily_spread_zero'].fillna(0)>=0).all().all()
    assert r['daily_spread'].loc[day,'A']<0
    for day in d:
        idx=v.index[v.index.to_period('M')==day.to_period('M')]
        expected=r['daily_spread'].loc[idx,'A'].clip(lower=0).mean()
        assert r['spread'].loc[day,'A']==pytest.approx(expected)
    january=r['daily_spread'].loc['2023-01','A']
    assert r['spread'].loc[d[0],'A']>max(january.mean(),0)

def test_overnight_additive_range_adjustment(inputs):
    p,v,m,d=inputs;day=v.index[10]
    p['close'].loc[v.index[9],'A']=102
    control={name:frame.copy()for name,frame in p.items()}
    for name,value in [('high',114.),('low',110.),('close',112.)]:p[name].loc[day,'A']=value
    for name,value in [('high',106.),('low',102.),('close',104.)]:control[name].loc[day,'A']=value
    # The source shifts the overnight gap additively:114/110 ->106/102.
    a=run(p,v,m,d)['daily_spread'].loc[day,'A'];b=run(control,v,m,d)['daily_spread'].loc[day,'A']
    assert np.isfinite(a)and a==pytest.approx(b,abs=1e-15)

def test_partial_initial_month_not_accepted(inputs):
    p,v,m,d=inputs
    r=run({k:f.iloc[2:]for k,f in p.items()},v.iloc[2:],m.iloc[2:],d)['spread']
    assert r.loc[d[0]].isna().all()and r.loc[d[1]:].notna().all().all()
