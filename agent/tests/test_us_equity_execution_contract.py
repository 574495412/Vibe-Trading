"""Opt-in US execution contracts on the native GlobalEquityEngine."""
import pytest
from backtest.engines.global_equity import GlobalEquityEngine


def test_us_integer_and_minimum_fee_contract():
    engine=GlobalEquityEngine({'us_whole_shares':True,'us_commission':.003,'us_minimum_fee':1},market='us')
    assert engine.round_size(2.9,100)==2
    assert engine.round_size(.9,100)==0
    for side in [-1,1]:
        for opening in [False,True]:
            assert engine.calc_commission(1,100,side,opening)==1
            assert engine.calc_commission(10,100,side,opening)==3
            assert engine.calc_commission(0,100,side,opening)==0


@pytest.mark.parametrize('key,value',[('us_whole_shares','true'),('us_whole_shares',1),('us_commission',-1),('us_commission',float('nan')),('us_minimum_fee',float('inf')),('us_minimum_fee',True)])
def test_invalid_us_execution_configuration_fails(key,value):
    with pytest.raises(ValueError):GlobalEquityEngine({key:value},market='us')


def test_default_and_other_markets_keep_existing_rules():
    us=GlobalEquityEngine({},market='us')
    assert us.round_size(2.567,100)==2.57
    assert us.calc_commission(10,100,1,True)==0
    hk=GlobalEquityEngine({'us_whole_shares':True,'us_commission':.9,'us_minimum_fee':1000},market='hk')
    assert hk.round_size(299,100)==200
    assert hk.calc_commission(100,100,1,True)<1000


@pytest.mark.parametrize('mode',['hold','rebalance'])
def test_residual_completion_keeps_single_share_sleeve_and_cash(mode):
    import pandas as pd
    dates=pd.bdate_range('2024-01-02',periods=2)
    config={'initial_cash':1000,'us_whole_shares':True,'us_complete_buy_allocation':True,
            'us_minimum_fee':1,'slippage_us':0,'position_adjustment':mode}
    e=GlobalEquityEngine(config)
    data={s:pd.DataFrame({'open':p,'close':p},index=dates) for s,p in [('A.US',500),('B.US',100)]}
    close=pd.DataFrame({s:df.close for s,df in data.items()})
    weights=pd.DataFrame({'A.US':.5,'B.US':.5},index=dates)
    e._execute_bars(dates,data,close,weights,list(data))
    opening=[f for f in e.fill_records if f.action=='open']
    assert {f.symbol:f.signed_quantity for f in opening}=={'A.US':1,'B.US':4}
    assert all(s.capital>=0 for s in e.equity_snapshots)


def cash_engine(**overrides):
    import pandas as pd
    config={'initial_cash':1000,'us_cash_account':True,'us_whole_shares':True,
            'us_complete_buy_allocation':True,'slippage_us':0,'position_adjustment':'rebalance',
            'us_settlement_dates':[str(d.date()) for d in pd.bdate_range('2024-05-20','2024-06-20') if str(d.date())!='2024-05-27']}
    return GlobalEquityEngine({**config,**overrides})


def test_settlement_transition_and_partial_reduction_cash():
    import pandas as pd
    e=cash_engine()
    assert e._settlement_date(pd.Timestamp('2024-05-24'))=='2024-05-29'
    assert e._settlement_date(pd.Timestamp('2024-05-28'))=='2024-05-29'
    dates=pd.bdate_range('2024-05-28',periods=4)
    data={s:pd.DataFrame({'open':100,'close':100},index=dates) for s in ['A.US','B.US']}
    close=pd.DataFrame({s:df.close for s,df in data.items()})
    targets=pd.DataFrame({'A.US':[1,.5,.5,.5],'B.US':[0,.5,.5,.5]},index=dates)
    e._execute_bars(dates,data,close,targets,list(data))
    buys=[f for f in e.fill_records if f.symbol=='B.US' and f.action=='open']
    assert len(buys)==1 and buys[0].timestamp==pd.Timestamp('2024-05-31')
    assert e._cash_journal[1]['available_cash']==0
    assert e._cash_journal[1]['unavailable_claims']==500


def test_split_dividend_entitlement_and_unknown_event():
    import pandas as pd
    from backtest.models import Position
    e=cash_engine(us_corporate_actions=[
        {'symbol':'A.US','date':'2024-05-28','kind':'split','ratio':2,'priority':0,'source':'fixture'},
        {'symbol':'A.US','date':'2024-05-28','kind':'dividend','amount':1,'pay_date':'2024-05-30','source':'fixture'},
        {'symbol':'A.US','date':'2024-05-31','kind':'unsupported','source':'fixture'}])
    e.capital=0;e.positions['A.US']=Position('A.US',1,100,pd.Timestamp('2024-05-20'),10)
    ts=pd.Timestamp('2024-05-28');data={'A.US':pd.DataFrame({'open':[50],'close':[50]},index=[ts])}
    e.before_rebalance_bar(ts,data,list(data))
    assert e.positions['A.US'].size==20 and e.positions['A.US'].entry_price==50
    assert e.capital==20 and e.available_cash(ts)==0
    assert e.available_cash(pd.Timestamp('2024-05-31'))==20
    with pytest.raises(ValueError,match='UNRESOLVED_MATERIAL_ACTION'):
        e.before_rebalance_bar(pd.Timestamp('2024-05-31'),data,list(data))


def test_distributed_increment_does_not_liquidate_existing_child_holdings():
    import pandas as pd
    from backtest.models import Position
    e=cash_engine(us_corporate_actions=[{'symbol':'A.US','date':'2024-05-28','kind':'distribution','child':'B.US','ratio':.5,'source':'fixture'}])
    e.capital=0
    e.positions['A.US']=Position('A.US',1,50,pd.Timestamp('2024-05-20'),10)
    e.positions['B.US']=Position('B.US',1,50,pd.Timestamp('2024-05-20'),10)
    dates=pd.bdate_range('2024-05-28',periods=2)
    data={s:pd.DataFrame({'open':50,'close':50},index=dates) for s in ['A.US','B.US']}
    e._bar_ts=dates[0];e.before_rebalance_bar(dates[0],data,list(data))
    assert e.positions['B.US'].size==15
    assert not e.can_execute('B.US',0,data['B.US'].iloc[0])
    e._bar_ts=dates[1];e.before_rebalance_bar(dates[1],data,list(data))
    assert e.positions['B.US'].size==10
    assert e.capital==250 and e.available_cash(dates[1])==0


def test_unknown_cash_merger_is_nonspendable_under_both_valuations():
    import pandas as pd
    from backtest.models import Position
    for mode,claim in [('gross',1000),('zero',0)]:
        e=cash_engine(us_unknown_cash_claim_value=mode,us_corporate_actions=[{'symbol':'A.US','date':'2024-05-28','kind':'merger','amount':100,'source':'fixture'}])
        e.capital=0;e.positions['A.US']=Position('A.US',1,50,pd.Timestamp('2024-05-20'),10)
        ts=pd.Timestamp('2024-05-28');e.before_rebalance_bar(ts,{},[])
        assert not e.positions and e.capital==claim and e.available_cash(ts)==0
        assert not e.can_execute('A.US',1,pd.Series())


def test_residual_completion_respects_intent_and_has_no_affordable_increment():
    import random
    from backtest.engines.base import _OpenOrder
    rng=random.Random(20261106)
    for _ in range(100):
        e=GlobalEquityEngine({'us_whole_shares':True,'us_complete_buy_allocation':True,'us_commission':.003,'us_minimum_fee':1})
        orders=[]
        for i in range(rng.randrange(2,15)):
            price=rng.uniform(2,700);qty=rng.randrange(1,30)
            orders.append(_OpenOrder(f'{i}.US',1,price,qty,1,price*qty,max(1,price*qty*.003)))
        budget=rng.uniform(0,sum(o.cost for o in orders))
        fitted=e.complete_open_allocation(orders,[],budget)
        quantities={o.symbol:o.size for o in fitted};spent=sum(o.cost for o in fitted)
        assert spent<=budget+1e-8
        for order in orders:
            q=quantities.get(order.symbol,0)
            assert q==int(q) and 0<=q<=order.size
            if q<order.size:
                previous=q*order.price+max(1,q*order.price*.003) if q else 0
                next_cost=(q+1)*order.price+max(1,(q+1)*order.price*.003)
                assert next_cost-previous>budget-spent-1e-8
