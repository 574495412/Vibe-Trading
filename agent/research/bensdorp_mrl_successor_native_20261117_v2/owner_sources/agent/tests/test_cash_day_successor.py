"""Sourced close conversion with day campaigns, actual cash and legal timing."""
from copy import deepcopy
from types import SimpleNamespace
import pandas as pd
import pytest
from backtest.engines.global_equity import GlobalEquityEngine
from tests.test_stock_successor import holding,quotes,DAY
from tests.test_stock_successor_close import close_event


def engine(action=None,**changes):
    dates=pd.DatetimeIndex(['2025-08-26','2025-08-27','2025-08-28','2025-08-29','2025-09-02','2025-09-03','2025-09-04'])
    cfg=dict(initial_cash=2000.,us_cash_account=True,us_whole_shares=True,interval='1D',leverage=1,
        us_cash_day_orders=True,us_cash_day_successor_retirement=True,position_adjustment='hold',
        us_corporate_actions=[action or close_event()],us_settlement_dates=list(dates.strftime('%Y-%m-%d'))+['2025-09-05'],
        us_commission=0.,us_minimum_fee=0.,slippage_us=0.)
    cfg.update(changes)
    return GlobalEquityEngine(cfg,market='us'),dates


def campaign():
    return dict(id='parent',entry_time=holding('A.US',5).entry_time.isoformat(),metadata=dict(stop=90.,target=110.))


def test_actual_day_orders_convert_only_at_close_and_do_not_block_unrelated_orders():
    e,all_dates=engine();dates=all_dates[1:]
    def bars(index,price):return pd.DataFrame(dict(open=price,high=price+1,low=price-1,close=price,volume=100000.),index=index)
    data={'A.US':bars(all_dates[:2],100.),'B.US':bars(all_dates[2:4],40.),'C.US':bars(all_dates,100.)}
    seen={}
    def planner(b,state,day):
        seen[str(day.date())]=deepcopy(state)
        if state['bootstrap']:
            return [dict(id='parent',kind='buy_limit',symbol='A.US',quantity=5,price=100.,metadata={})]
        if str(day.date())=='2025-08-27':
            parent=state['positions']['A.US']
            return [dict(id='parent-stop',kind='sell_stop',symbol='A.US',quantity=5,price=95.,campaign_id=parent['campaign']['id']),
                dict(id='unrelated',kind='buy_limit',symbol='C.US',quantity=10,price=100.,metadata={}),
                dict(id='child-premature',kind='buy_limit',symbol='B.US',quantity=1,price=40.,metadata={})]
        return []
    e.configure_cash_day_orders(planner,dates,data,sorted(data))
    closes=pd.DataFrame({s:f.close for s,f in data.items()}).reindex(dates)
    e._execute_bars(dates,data,closes,pd.DataFrame(0.,index=dates,columns=sorted(data)),sorted(data))
    event=[f for f in e.fill_records if f.timestamp==DAY]
    assert [(f.symbol,f.signed_quantity)for f in event]==[('C.US',10)]
    assert set(seen['2025-08-28']['positions'])=={'C.US'}
    assert seen['2025-08-28']['equity']==1700.
    assert seen['2025-08-28']['available_cash']==500.
    assert seen['2025-08-28']['modeled_pending_child_sales']=={'B.US':dict(size=5,date='2025-08-28')}
    sale=[f for f in e.fill_records if f.symbol=='B.US']
    assert len(sale)==1 and sale[0].timestamp==pd.Timestamp('2025-08-29')and sale[0].signed_quantity==-5
    assert sale[0].reason=='modeled_delivered_share_sale'
    assert seen['2025-08-29']['available_cash']==500.
    assert seen['2025-09-02']['available_cash']==500.
    assert seen['2025-09-03']['available_cash']==700.
    assert not e.positions and not e._day_successor_owned
    assert 'A.US'not in e._day_campaigns
    assert sum(r['event']=='retire_sourced_successor_campaign'for r in e._day_journal)==1
    cancelled=[r for r in e._day_journal if r.get('reason')=='sourced_close_successor_identity']
    assert {r['order']['symbol']for r in cancelled}=={'A.US','B.US'}
    assert len(e._stock_successor_entitlements)==1


@pytest.mark.parametrize('changes',[
    {'us_cash_day_successor_retirement':1},{'us_cash_day_successor_retirement':'true'},
    {'us_cash_day_orders':False},{'us_cash_day_units':True},{'position_adjustment':'rebalance'},
    {'rebalance_mask':[]},{'us_whole_shares':False},{'equity_profit_guard':True},
])
def test_explicit_restricted_optin(changes):
    with pytest.raises(ValueError):engine(**changes)


def test_old_close_contract_still_rejects_day_orders_without_optin():
    with pytest.raises(ValueError):engine(us_cash_day_successor_retirement=False)


def test_optin_does_not_admit_other_successor_phases():
    from tests.test_stock_successor import event
    with pytest.raises(ValueError):engine(action=event())


@pytest.mark.parametrize('problem',['missing_campaign','existing_child','related_fill','fractional_parent','invalid_child'])
def test_validation_failure_never_credits_stock_or_cash(problem):
    e,_=engine();e.capital=10.;e.positions={'A.US':holding('A.US',5.5 if problem=='fractional_parent' else 5)}
    e._pending_close_successors=[close_event()];e._day_campaigns={'A.US':campaign()};data=quotes()
    if problem=='missing_campaign':e._day_campaigns={}
    if problem=='existing_child':e.positions['B.US']=holding('B.US',2)
    if problem=='related_fill':e.fill_records.append(SimpleNamespace(symbol='A.US',timestamp=DAY))
    if problem=='invalid_child':data['B.US'].loc[DAY,'high']=39.
    before=deepcopy(e.positions)
    with pytest.raises(ValueError):e._apply_close_successors(DAY,data)
    assert e.positions==before and e.capital==10.
    assert not e._stock_successor_entitlements and not e._pending_child_sales and not e._day_successor_owned
