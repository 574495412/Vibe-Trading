from collections import defaultdict
from decimal import Decimal as D
import pandas as pd
from .rounding import quantities
from . import engine


def test_tracking_rounding_reduces_error_without_adding_symbols_or_overbudget():
    q, t=quantities('1000', {'A':'.5','B':'.5'}, {'A':'180','B':'210'}, 'tracking_rounding')
    assert q=={'A':3,'B':2}
    assert D(t['squared_error_after'])<D(t['squared_error_before'])
    assert sum(q[s]*D(v) for s,v in {'A':'180','B':'210'}.items())<=1000
    q,t=quantities('1000',{'A':'.5','B':'.5'},{'A':'1000','B':'1000'},'tracking_rounding')
    assert q=={'A':0,'B':0}  # no strict gain; do not rescue an expensive slot


def test_ties_are_deterministic_and_cash_has_no_position():
    q,t=quantities('100',{'B':'.5','A':'.5','C':'0'},{'A':'80','B':'80'},'tracking_rounding')
    assert q=={'B':0,'A':1}
    q,t=quantities('1000',{}, {},'tracking_rounding');assert q=={}


def setup(monkeypatch):
    days=['2022-12-30','2023-01-03','2023-01-04','2023-01-05','2023-01-06','2023-01-09']
    cal=pd.DataFrame({'open':pd.to_datetime([d+'T14:30Z' for d in days]),'close':pd.to_datetime([d+'T21:00Z' for d in days])},index=pd.to_datetime(days))
    monkeypatch.setattr(engine,'calendar',lambda:cal)
    monkeypatch.setattr(engine,'settlement',lambda market,day:'2023-01-05T21:00:00+00:00')
    prices={s:{d:{'open':'100','high':'100','low':'100','close':'100','volume':'1000000'} for d in days} for s in ['A','B']}
    decisions={days[0]:{'allocations':{'x':{'weights':{'A':'1','B':'0'}}}},days[1]:{'allocations':{'x':{'weights':{'A':'0','B':'1'}}}}}
    spec={'fee_bps':'30','slippage_bps':'10','minimum_fee':'1'}
    return prices,decisions,spec


def test_sale_settlement_and_day_expiry_are_separate_changes(monkeypatch):
    prices,decisions,spec=setup(monkeypatch)
    run=lambda mode:engine.execute('x','standard',prices,{},defaultdict(list),{},decisions,spec,mode=mode)
    baseline=run('baseline');instant=run('instant_sales_cf');retry=run('reissue_day_cf')
    assert not any(f['symbol']=='B' for f in baseline['fills'])
    assert any(f['symbol']=='B' and f['date']=='2023-01-04' for f in instant['fills'])
    assert any(f['symbol']=='B' and f['date']=='2023-01-06' for f in retry['fills'])
    assert all(D(r['cash'])>=0 for a in [baseline,instant,retry] for r in a['curve'])


def test_zero_cost_is_marked_counterfactual_and_default_claims_stay_nonspendable(monkeypatch):
    prices,decisions,spec=setup(monkeypatch)
    actions={'2023-01-04':[{'symbol':'A','screen_kind':'FIXED_GROSS_CASH_MERGER_RECEIVABLE','consideration':{'fixed_cash_usd_per_share':'100'}}]}
    run=lambda mode:engine.execute('x','standard',prices,actions,defaultdict(list),{},decisions,spec,mode=mode)
    b=run('baseline');c=run('instant_distributions_cf');z=run('zero_cost_cf')
    assert D(b['curve'][-1]['receivables'])>0
    assert not any(f['symbol']=='B' for f in b['fills'])
    assert any(f['symbol']=='B' for f in c['fills'])
    assert z['summary']['fees_usd']==z['summary']['slippage_usd']=='0'
    assert c['summary']['counterfactual_only'] and z['summary']['counterfactual_only']
