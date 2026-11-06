from collections import defaultdict
from decimal import Decimal as D
import pandas as pd
from . import screen_engine as engine


def setup(monkeypatch, symbol='SPY'):
    days=['2022-12-30','2023-01-03','2023-01-04','2023-01-05','2023-01-06']
    index=pd.to_datetime(days)
    cal=pd.DataFrame({'open':pd.to_datetime([d+'T14:30:00Z' for d in days]),
                      'close':pd.to_datetime([d+'T21:00:00Z' for d in days])},index=index)
    monkeypatch.setattr(engine,'calendar',lambda:cal)
    monkeypatch.setattr(engine,'settlement',lambda country,day:'2023-01-06T21:00:00+00:00')
    prices={symbol:{d:{'open':'100' if i<2 else '500','high':'500','low':'100','close':'100' if i<2 else '500','volume':'1000000'} for i,d in enumerate(days)}}
    decisions={days[0]:{'allocations':{'test':{'weights':{symbol:'1'}}}},days[1]:{'allocations':{'test':{'weights':{symbol:'0'}}}}}
    spec={'fee_bps':'30','slippage_bps':'0','minimum_fee':'1'}
    return prices,decisions,spec


def test_net_sell_fees_do_not_require_cash_and_sales_wait_for_settlement(monkeypatch):
    prices,decisions,spec=setup(monkeypatch)
    r=engine.execute('test','standard',prices,{},defaultdict(list),{},decisions,spec)
    assert r['summary']['full_window']
    buy,sell=r['fills'];assert D(sell['fee'])>D(r['curve'][0]['cash'])
    assert r['curve'][1]['cash']==r['curve'][0]['cash']
    assert D(r['curve'][1]['receivables'])==D(sell['price'])*sell['quantity']-D(sell['fee'])
    assert D(r['curve'][-1]['receivables'])==0
    assert all(D(x['cash'])>=0 for x in r['curve'])


def test_fixed_cash_merger_is_not_invented_spendable_cash(monkeypatch):
    prices,decisions,spec=setup(monkeypatch,'CTLT')
    actions={'2023-01-04':[{'symbol':'CTLT','screen_kind':'FIXED_GROSS_CASH_MERGER_RECEIVABLE','consideration':{'fixed_cash_usd_per_share':'63.50'}}]}
    r=engine.execute('test','standard',prices,actions,defaultdict(list),{},decisions,spec)
    qty=r['fills'][0]['quantity']
    assert len(r['fills'])==1
    assert D(r['curve'][-1]['receivables'])==qty*D('63.50')
    assert r['curve'][-1]['cash']==r['curve'][0]['cash']
    z=engine.execute('test','standard',prices,actions,defaultdict(list),{},decisions,spec,'unresolved_cash_zero')
    assert D(z['curve'][-1]['receivables'])==0


def test_too_expensive_fixed_slot_stays_cash_without_fractional_rescue(monkeypatch):
    prices,decisions,spec=setup(monkeypatch)
    for bar in prices['SPY'].values():bar.update(open='1000',high='1000',low='1000',close='1000')
    decisions['2022-12-30']['allocations']['test']['weights']['SPY']='.05'
    r=engine.execute('test','standard',prices,{},defaultdict(list),{},decisions,spec)
    assert r['fills']==[] and r['summary']['metrics']['total_return']==0
