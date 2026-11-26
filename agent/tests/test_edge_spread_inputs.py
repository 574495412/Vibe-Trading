from pathlib import Path
import numpy as np
import pandas as pd
import pytest
import exchange_calendars as xcals
from backtest.loaders.edge_spread_inputs import rolling_edge_spread
from src.quantlib.vendor_bidask.edge import edge
from src.factors.registry import Registry


def panels():
    index=xcals.get_calendar('XNYS').sessions_in_range('2024-01-02','2024-04-30')
    rng=np.random.default_rng(2057);close=100*np.exp(np.cumsum(rng.normal(0,.01,(len(index),2)),axis=0))
    opened=close*np.exp(rng.normal(0,.004,close.shape))
    high=np.maximum(opened,close)*(1+rng.uniform(.001,.02,close.shape))
    low=np.minimum(opened,close)*(1-rng.uniform(.001,.02,close.shape))
    return {name:pd.DataFrame(value,index=index,columns=['A','B']) for name,value in
        dict(open=opened,close=close,high=high,low=low).items()}


def test_author_published_signed_and_absolute_golden_case():
    frame=pd.read_csv(Path(__file__).parent/'fixtures/bidask_ohlc_first10.csv')
    values=[frame[name].to_numpy() for name in ['Open','High','Low','Close']]
    assert edge(*values,sign=True)==pytest.approx(-.016889917516422,abs=1e-13)
    assert edge(*values)==pytest.approx(.016889917516422,abs=1e-13)


@pytest.mark.parametrize('window',[21,63])
def test_native_windows_match_author_kernel_and_warmup(window):
    data=panels();dates=data['close'].index[[window-2,window-1,window+2]]
    result=rolling_edge_spread(data,dates,window=window)['spread']
    assert result.iloc[0].isna().all()
    for day in dates[1:]:
        for symbol in result:
            values=[data[n].loc[:day,symbol].iloc[-window:].to_numpy() for n in ['open','high','low','close']]
            assert result.at[day,symbol]==pytest.approx(edge(*values),abs=1e-14)


def test_future_perturbation_and_global_unit_invariance():
    data=panels();dates=data['close'].index[20::10];pivot=dates[2]
    result=rolling_edge_spread(data,dates,window=21)['spread']
    changed={n:f.copy() for n,f in data.items()}
    for frame in changed.values():frame.loc[frame.index>pivot]*=9
    other=rolling_edge_spread(changed,dates,window=21)['spread']
    pd.testing.assert_frame_equal(result.loc[:pivot],other.loc[:pivot],check_exact=True)
    scaled=rolling_edge_spread({n:f*100 for n,f in data.items()},dates,window=21)['spread']
    np.testing.assert_allclose(result,scaled,atol=1e-14)


@pytest.mark.parametrize('bad',['missing','nonpositive','range'])
def test_invalid_session_invalidates_full_window_without_row_drop(bad):
    data=panels();index=data['close'].index;day=index[25]
    if bad=='missing':data['open'].loc[day,'A']=np.nan
    elif bad=='nonpositive':data['low'].loc[day,'A']=0
    else:data['high'].loc[day,'A']=data['low'].loc[day,'A']*.9
    dates=index[[24,25,45,46]];result=rolling_edge_spread(data,dates,window=21)['spread']
    assert result['A'].notna().tolist()==[True,False,False,True]
    assert result['B'].notna().all()


def test_known_action_mask_does_not_zero_fill_or_leak_other_symbols():
    data=panels();index=data['close'].index;mask=pd.DataFrame(False,index=index,columns=['A','B']);mask.iloc[25,0]=True
    result=rolling_edge_spread(data,index[[24,25,45,46]],window=21,event_mask=mask)['spread']
    assert result['A'].notna().tolist()==[True,False,False,True]
    assert result['B'].notna().all()


def test_flat_uninformative_ohlc_remains_unknown():
    data={n:f*0+100 for n,f in panels().items()};dates=data['close'].index[20:22]
    assert rolling_edge_spread(data,dates,window=21)['spread'].isna().all().all()


def test_axis_and_exchange_session_validation():
    data=panels();dates=data['close'].index[20:22]
    missing={n:f.drop(f.index[2]) for n,f in data.items()}
    with pytest.raises(ValueError,match='Complete XNYS'):rolling_edge_spread(missing,dates,window=21)
    changed={**data,'high':data['high'].iloc[::-1]}
    with pytest.raises(ValueError,match='aligned'):rolling_edge_spread(changed,dates,window=21)
    with pytest.raises(ValueError,match='Window'):rolling_edge_spread(data,dates,window=True)
    with pytest.raises(ValueError,match='observed'):rolling_edge_spread(data,pd.DatetimeIndex(['2024-01-06']),window=21)


@pytest.mark.parametrize('window',[21,63])
def test_registry_negative_direction_and_invalid_statistics(window):
    index=pd.date_range('2024-01-31',periods=3,freq='ME');close=pd.DataFrame(100.,index=index,columns=['A','B'])
    estimate=pd.DataFrame([[.01,.02],[-.01,np.inf],[0.,np.nan]],index=index,columns=close.columns)
    result=Registry().compute(f'core_equity_neg_edge_spread_{window}',dict(close=close,**{f'estimated_edge_spread_{window}':estimate}))
    assert result.iloc[0].tolist()==[-.01,-.02]
    assert result.iloc[1].isna().all() and np.isnan(result.iloc[2,1])
    assert result.iloc[2,0]==0
