import numpy as np
import pandas as pd
import pytest
import exchange_calendars as xcals
from backtest.loaders.vcp_inputs import vcp_daily_inputs


def inputs():
    dates=xcals.get_calendar('XNYS',start='2021-01-01',end='2023-01-01').sessions[:330]
    rng=np.random.default_rng(155)
    c=pd.DataFrame({s:50*np.exp(np.arange(len(dates))*.0015+np.cumsum(rng.normal(0,.004,len(dates))))
                    for s in ['A','B','C']},index=dates)
    ohlc={'open':c.copy(),'high':c*1.01,'low':c*.99,'close':c.copy()}
    return ohlc,c,pd.DataFrame(1e6,index=dates,columns=c.columns),pd.DataFrame(False,index=dates,columns=c.columns),c.A*.95


def test_complete_support_and_nonordinary_boundary_restart():
    o,c,v,b,spy=inputs();b.iloc[270,0]=True;c.iloc[260,1]=np.nan
    out=vcp_daily_inputs(o,c,v,b,spy)
    assert not out['known'].iloc[:251].to_numpy().any()
    assert out['known'].iloc[251].all()
    assert not out['known'].A.iloc[270:].any() and not out['known'].B.iloc[260:].any()
    assert out['known'].C.iloc[251:].all()


def test_inverse_volume_units_preserve_source_dollar_liquidity_and_patterns():
    o,c,v,b,spy=inputs();expected=vcp_daily_inputs(o,c,v,b,spy)
    split={key:frame.copy() for key,frame in o.items()};shares=v.copy()
    for frame in split.values():frame.iloc[280:,0]/=2
    shares.iloc[280:,0]*=2
    actual=vcp_daily_inputs(split,c,shares,b,spy)
    for key in ['known','setup','rs','pivot','stop','tight','dry','volume','avgvol','regime']:
        pd.testing.assert_frame_equal(expected[key],actual[key],check_exact=True)
    np.testing.assert_allclose(actual['ma200'].A.iloc[280:],expected['ma200'].A.iloc[280:]/2)
    assert (actual['unit_scale'].A.iloc[280:]==2).all()


def test_source_indicator_arithmetic_matches_completed_synthetic_windows():
    o,c,v,b,spy=inputs();out=vcp_daily_inputs(o,c,v,b,spy)
    for i in range(251,len(c)):
        for symbol in c:
            assert out['ma200'].iloc[i][symbol]==pytest.approx(np.mean(c[symbol].iloc[i-199:i+1]))
            assert out['avgvol'].iloc[i][symbol]==pytest.approx(1e6)
            expected=c[symbol].iloc[i]/c[symbol].iloc[i-126]-spy.iloc[i]/spy.iloc[i-126]
            assert out['rs'].iloc[i][symbol]==pytest.approx(expected)


def test_future_perturbation_and_truncation_do_not_change_prefix():
    o,c,v,b,spy=inputs();expected=vcp_daily_inputs(o,c,v,b,spy);cut=290
    truncated=vcp_daily_inputs({k:f.iloc[:cut] for k,f in o.items()},c.iloc[:cut],v.iloc[:cut],b.iloc[:cut],spy.iloc[:cut])
    changed=c.copy();changed.iloc[cut:]*=100
    altered=vcp_daily_inputs(o,changed,v,b,spy)
    for key in expected:
        pd.testing.assert_frame_equal(expected[key].iloc[:cut],truncated[key],check_exact=True)
        pd.testing.assert_frame_equal(expected[key].iloc[:cut],altered[key].iloc[:cut],check_exact=True)


def test_unknown_volume_and_bad_axes_rejected_or_kept_unknown():
    o,c,v,b,spy=inputs();v.iloc[260,0]=np.nan
    out=vcp_daily_inputs(o,c,v,b,spy)
    assert not out['known'].A.iloc[260:].any() and pd.isna(out['volume'].A.iloc[260])
    with pytest.raises(ValueError,match='aligned'):
        vcp_daily_inputs(o,c,v.iloc[:-1],b,spy)
