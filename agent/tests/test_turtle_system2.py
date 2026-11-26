"""Native source features,weekly clock,notional risk and actual funded caps."""
from copy import deepcopy
import numpy as np
import pandas as pd
import pytest
from src.quantlib.turtle_system2 import system2_inputs,TurtleSystem2Policy
from tests.test_cash_unit_orders import wide,ladder,once,unit_run,snapshot

def inputs():
    import exchange_calendars as xcals
    dates=xcals.get_calendar('XNYS').sessions_in_range('2023-01-03','2023-05-01')
    close=pd.DataFrame({'A.US':100.+np.arange(len(dates))*.1},index=dates)
    ohlc={'open':close.copy(),'close':close.copy(),'high':close+1,'low':close-1}
    return ohlc,close,close.lt(0)

def test_wilder_seed_channels_and_fiftyfive_return():
    o,p,b=inputs();r=system2_inputs(o,p,b)
    assert r['N'].iloc[:20].isna().all().all()
    assert np.allclose(r['N'].iloc[20:],2.)
    assert not r['known'].iloc[:55].any().any()and r['known'].iloc[55:].all().all()
    assert r['entry'].iloc[55,0]==pytest.approx(o['high'].iloc[1:56,0].max()+.01)
    assert r['exit'].iloc[55,0]==pytest.approx(o['low'].iloc[36:56,0].min()-.01)

def test_nonordinary_and_missing_reset_support_without_filling():
    o,p,b=inputs();b.iloc[60]=True;p.iloc[70]=np.nan;r=system2_inputs(o,p,b)
    assert not r['known'].iloc[60:].any().any()
    assert r['N'].iloc[60:80].isna().all().all()

def test_good_friday_holiday_prefix_matches_full_week_sheet():
    o,p,b=inputs();full=system2_inputs(o,p,b);cut=p.index.get_loc('2023-04-06')+1
    prefix=system2_inputs({k:f.iloc[:cut]for k,f in o.items()},p.iloc[:cut],b.iloc[:cut])
    for k in full:pd.testing.assert_frame_equal(full[k].iloc[:cut],prefix[k],check_exact=True)
    assert full['weekly_N'].loc['2023-04-06'].notna().all()

def test_future_values_do_not_change_any_prior_source_feature():
    o,p,b=inputs();a=system2_inputs(o,p,b);cut=65;oo={k:f.copy()for k,f in o.items()};pp=p.copy()
    for f in [*oo.values(),pp]:f.iloc[cut:]*=7
    c=system2_inputs(oo,pp,b)
    for k in a:pd.testing.assert_frame_equal(a[k].iloc[:cut],c[k].iloc[:cut],check_exact=True)

def test_current_nominal_split_rescales_channels_n_and_weekly_sheet():
    o,p,b=inputs();a=system2_inputs(o,p,b);split=65
    for f in o.values():f.iloc[split:]/=2
    c=system2_inputs(o,p,b)
    assert c['N'].iloc[split,0]==pytest.approx(a['N'].iloc[split,0]/2)
    assert c['weekly_N'].iloc[split,0]==pytest.approx(a['weekly_N'].iloc[split,0]/2)
    assert c['entry'].iloc[split,0]==pytest.approx((a['entry'].iloc[split,0]-.01)/2+.01)

def test_notional_loss_steps_recovery_and_yearly_reset():
    p=TurtleSystem2Policy();p._notional(10000,2023);p._notional(9000,2023)
    assert p.notional==8000;p._notional(8200,2023);assert p.notional==6400
    p._notional(10000,2023);assert p.notional==10000
    p._notional(12000,2024);assert p.reference==p.notional==12000
    p._notional(5000,2024);assert p.notional==0

def test_source_plans_sorted_and_funded_add_anchor():
    policy=TurtleSystem2Policy();bar=dict(turtle_known=1,turtle_weekly_N=2.,turtle_strength=.1,turtle_entry=110.,turtle_exit=90.)
    bars={'B.US':dict(bar,turtle_strength=.2),'A.US':bar}
    state=dict(equity=10000.,positions={},bootstrap=True)
    orders=policy.plan(bars,state,pd.Timestamp('2023-04-06'),pd.Timestamp('2023-04-10'))
    assert [x['symbol']for x in orders]==['B.US','A.US']and all(x['quantity']==50 for x in orders)
    state['positions']={'A.US':dict(campaign=dict(id='actual',last_fill=115.))}
    orders=policy.plan(bars,state,pd.Timestamp('2023-04-10'),pd.Timestamp('2023-04-11'))
    add=next(x for x in orders if x['kind']=='unit_ladder'and x['symbol']=='A.US')
    assert add['price']==116. and add['campaign_id']=='actual'and add['unit_ceiling_mode']=='live'

def test_sheet_share_count_rescales_inside_week():
    p=TurtleSystem2Policy();bar=dict(turtle_known=1,turtle_weekly_N=2.,turtle_strength=.1,turtle_entry=110.,turtle_exit=90.)
    state=dict(equity=10000.,positions={})
    p.plan({'A.US':bar},state,pd.Timestamp('2023-04-10'),pd.Timestamp('2023-04-11'))
    orders=p.plan({'A.US':dict(bar,turtle_weekly_N=1.)},state,pd.Timestamp('2023-04-11'),pd.Timestamp('2023-04-12'))
    assert orders[0]['quantity']==100

@pytest.mark.parametrize('which,maximum',[('market',2),('close',3),('loose',3),('direction',3)])
def test_native_limits_bind_actual_units_not_submitted_unfilled_intents(which,maximum):
    d,f=wide();other=f['A.US'].copy();f['B.US']=other
    limits=dict(market=4,close=6,loose=10,direction=12,groups={s:dict(close='sector',loose='US')for s in f})
    limits[which]=maximum
    def plan(bars,state,day):return[ladder(quantity=1),ladder(id='B',symbol='B.US',quantity=1)]if state['bootstrap']else[]
    e=unit_run(plan,f,us_cash_unit_limits=limits)
    plan0=snapshot(e,d[0]);counts={s:len(p['campaign']['units'])for s,p in plan0['positions'].items()}
    assert (max(counts.values())<=maximum)if which=='market'else(sum(counts.values())==maximum)

def test_new_live_ceiling_can_refill_after_partial_stop_without_reusing_identity():
    d,f=wide();f['A.US'].loc[d[0],['high','close']]=[105.,104.]
    f['A.US'].loc[d[1],['open','high','low','close']]=[130.,131.,125.,130.]
    f['A.US'].loc[d[2],['open','high','low','close']]=[120.,125.,100.,120.]
    f['A.US'].loc[d[3],['open','high','low','close']]=[135.,140.,130.,138.]
    def plan(bars,state,day):
        if state['bootstrap']:return[ladder(max_units=2,unit_ceiling_mode='live')]
        if day in [d[0],d[2]]:
            p=state['positions']['A.US'];return[ladder(id=str(day),campaign_id=p['campaign']['id'],price=p['campaign']['last_fill']+5.,max_units=2,unit_ceiling_mode='live')]
        return[]
    e=unit_run(plan,f);adds=[r for r in e._day_journal if r['event']=='unit_add'];assert len(adds)==3
    assert len({r['unit']['id']for r in adds})==3

def test_exact_integral_split_rebases_live_units_and_protection():
    d,f=wide();f['A.US'].loc[d[1]:,['open','high','low','close']]=[60.,65.,55.,60.]
    e=unit_run(once(ladder()),f,us_cash_unit_split_rebase=True,us_corporate_actions=[dict(date=str(d[1].date()),kind='split',symbol='A.US',ratio=2.,source='fixture')])
    r=next(r for r in e._day_journal if r['event']=='unit_split_rebase')
    assert sum(u['quantity']for u in r['units'])==16 and all(u['stop']==50. for u in r['units'])

@pytest.mark.parametrize('limits',[{},dict(market=True,close=6,loose=10,direction=12,groups={}),dict(market=4,close=6,loose=10,direction=12,groups={'A.US':{'close':'only'}})])
def test_invalid_native_risk_limits_fail(limits):
    with pytest.raises(ValueError):unit_run(once(ladder()),us_cash_unit_limits=limits)

def test_compact_journal_changes_no_native_financial_path():
    d,f=wide();a=unit_run(once(ladder()),f);b=unit_run(once(ladder()),f,us_cash_unit_compact_journal=True)
    assert a.fill_records==b.fill_records and a._cash_journal==b._cash_journal
    assert all('order_id'in r and 'order'not in r for r in b._day_journal if r['event']=='unit_resolve')
