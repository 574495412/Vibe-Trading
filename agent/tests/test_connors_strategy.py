from copy import deepcopy
import math

import exchange_calendars as xcals
import numpy as np
import pandas as pd
import pytest

from backtest.loaders.connors_inputs import connors_daily_inputs, source_ema_rsi2
from src.factors.registry import Registry
from src.quantlib.connors_allocation import connors_weights


def prices():
    days = xcals.get_calendar('XNYS').sessions_in_range('2022-01-03','2024-01-31')
    return pd.DataFrame({'A':100+np.sin(np.arange(len(days)))*2+np.arange(len(days))*.1},index=days)


def test_source_ema_is_not_wilder_and_uses_price_differences():
    close=pd.DataFrame({'A':[100.,110.,105.,115.]})
    result,_=source_ema_rsi2(close)
    up=(20/3)/3; down=10/3
    assert result.iloc[2,0]==pytest.approx(100-100/(1+up/down))
    up=up/3+20/3;down=down/3
    assert result.iloc[3,0]==pytest.approx(100-100/(1+up/down))
    assert result.iloc[0,0]==0


def test_complete_200_observations_and_registry_exact_math():
    f=prices();v=connors_daily_inputs(f,[],[])
    assert v['source_rsi2'].iloc[:199].isna().all().all()
    assert v['sma200'].iloc[199,0]==pytest.approx(f.iloc[:200,0].mean())
    panel=dict(close=f,source_rsi2=v['source_rsi2'],source_previous_rsi2=v['source_previous_rsi2'])
    one=Registry().compute('core_source_ema_rsi2_reversion',panel)
    two=Registry().compute('core_source_cum_ema_rsi2_reversion',panel)
    assert one.iloc[-1,0]==100-v['source_rsi2'].iloc[-1,0]
    assert two.iloc[-1,0]==200-v['source_rsi2'].iloc[-1,0]-v['source_rsi2'].iloc[-2,0]


@pytest.mark.parametrize('gap',[True,False])
def test_gap_or_nonordinary_restarts_support_without_compression(gap):
    frame=prices();stamp=frame.index[220];events=[]
    if gap:frame.loc[stamp]=np.nan
    else:events=[dict(symbol='A',date=str(stamp.date()),source='fixture')]
    loaded=connors_daily_inputs(frame,[],events)
    first=221 if gap else 220
    assert loaded['source_rsi2'].iloc[first:first+199].isna().all().all()
    assert math.isfinite(loaded['source_rsi2'].iloc[first+199,0])


def test_pure_split_units_and_prefix_causality():
    original=prices();raw=original.copy();raw.iloc[250:]/=2
    event=dict(symbol='A',date=str(raw.index[250].date()),ratio=2.,source='fixture')
    loaded=connors_daily_inputs(raw,[event],[]);control=connors_daily_inputs(original,[],[])
    for key in ['price','source_rsi2','source_previous_rsi2','sma200']:
        pd.testing.assert_frame_equal(loaded[key],control[key],check_exact=True)
    changed=raw.copy();changed.iloc[301:]*=13
    short=connors_daily_inputs(raw.iloc[:301],[event],[]);future=connors_daily_inputs(changed,[event],[])
    for key in ['price','source_rsi2','source_previous_rsi2','sma200']:
        pd.testing.assert_frame_equal(loaded[key].iloc[:301],short[key],check_exact=True)
        pd.testing.assert_frame_equal(loaded[key].iloc[:301],future[key].iloc[:301],check_exact=True)


def test_bad_unit_or_compressed_calendar_reject():
    f=prices()
    with pytest.raises(ValueError,match='Complete XNYS'):connors_daily_inputs(f.drop(f.index[10]),[],[])
    e=dict(symbol='A',date=str(f.index[30].date()),ratio=0,source='fixture')
    with pytest.raises(ValueError,match='positive'):connors_daily_inputs(f,[e],[])


def feature(**kwargs):
    return dict(rsi2=10.,previous_rsi2=15.,entry_eligible=True,above_ma200=True,
                vix_rsi2=95.,vix_open=30.,vix_previous_close=29.,**kwargs)


def state(cash=1000.,positions=None):
    return dict(equity=1000.,available_cash=cash,opens={s:100. for s in ['A','B','C','D']},
                positions={} if positions is None else positions)


def position(qty):return dict(size=qty,direction=1,leverage=1,entry_price=90.)


def run(features,book=None,policy='vix_rsi'):
    return connors_weights(features,state() if book is None else book,policy=policy,execution='2024-01-03')


def test_same_underlying_control_isolates_vix_gate_and_strict_thresholds():
    f=feature();f['vix_rsi2']=90
    assert run({'A':f})=={}
    assert run({'A':f},policy='rsi30_control')=={'A':1.}
    f=feature();f['vix_open']=29
    assert run({'A':f})=={}
    f=feature();f['rsi2']=30
    assert run({'A':f},policy='rsi30_control')=={}
    f=feature();f['previous_rsi2']=25
    assert run({'A':f},policy='cumulative_rsi')=={}


def test_retained_quantity_is_not_daily_equal_weight_or_trend_exit():
    book=state(cash=300,positions={'A':position(7)})
    f=feature();f.update(rsi2=65,above_ma200=False,vix_rsi2=0,entry_eligible=False)
    before=deepcopy(book)
    assert run({'A':f,'B':feature()},book)=={'A':.7,'B':.3}
    assert book==before


def test_exit_cannot_spend_unsettled_sale_or_reenter_same_session():
    book=state(cash=0,positions={'A':position(10)})
    f=feature();f['rsi2']=66
    assert run({'A':f,'B':feature()},book)=={}
    f['rsi2']=float('nan')
    assert run({'A':f},book)=={}


@pytest.mark.parametrize('owned',[0,2])
def test_delivery_protection_not_source_ownership(owned):
    book=state(cash=(1000-(3+owned)*100),positions={'A':position(3+owned)})
    book['modeled_pending_child_sales']={'A':dict(size=3,date='2024-01-03')}
    f=feature();f['rsi2']=80
    result=run({'A':f,'B':feature()},book)
    assert result['A']==.3
    assert result['B']==pytest.approx((1000-(3+owned)*100)/1000)


def test_nonmember_delivered_child_allowed_but_unowned_ordinary_position_rejects():
    book=state(cash=700,positions={'D':position(3)})
    book['modeled_pending_child_sales']={'D':dict(size=3,date='2024-01-03')}
    assert run({'A':feature()},book)=={'D':.3,'A':.7}
    del book['modeled_pending_child_sales']
    with pytest.raises(ValueError,match='ownership'):run({'A':feature()},book)


def test_top_ten_and_canonical_tie_break_without_hidden_positions():
    features={f'S{i:02}':feature() for i in range(12)}
    result=run(features)
    assert list(result)==[f'S{i:02}' for i in range(10)]
    assert sum(result.values())==pytest.approx(1)
