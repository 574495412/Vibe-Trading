import numpy as np
import pandas as pd
import pytest
from research.factor_etf_combinations_20261105_v1.signals import calculate, targets, FACTORS
from research.factor_etf_combinations_20261105_v1.account import simulate
from research.factor_etf_combinations_20261105_v1.run import clocks


def test_causality_missing_and_ties():
    idx=pd.bdate_range('2020-01-01',periods=500)
    p=pd.DataFrame({s:100*np.exp(.001*np.arange(500)+.001*np.sin(np.arange(500))) for s in FACTORS},index=idx)
    a=targets(calculate(p),idx[300]);changed=p.copy();changed.loc[idx[301]:]*=1e5
    assert a==targets(calculate(changed),idx[300])
    assert a['ranking']==sorted(FACTORS)
    assert a['weights']['relative_momentum_two']=={'MTUM':.5,'QUAL':.5}
    p.loc[idx[290],'QUAL']=np.nan
    with pytest.raises(ValueError):targets(calculate(p),idx[300])


def toy(zero=False):
    ds=['2014-12-31','2015-01-02','2015-01-05','2015-01-06','2015-01-07']
    prices={'A':{d:{'open':'100','close':'100','volume':'0' if zero else '1000000'} for d in ds}}
    data={'prices':prices,'dividends':{'A':{'2015-01-05':{'amount':'1','pay_date':'2015-01-06'}}}}
    f={'2014-12-31':{'weights':{'x':{'A':.5}}},'2015-01-02':{'weights':{'x':{}}}}
    return ds,data,f


def test_ex_dividend_before_sale_and_cash_payment():
    ds,data,f=toy()
    a=simulate('x',{'fee_bps':30,'minimum_fee':1,'slippage_bps':10},data,f,ds[1:],
               {d:'2015-01-07' for d in ds[1:]},{('A','2015-01-05'):'2015-01-06'})
    dividends=[e for e in a['events'] if e['kind']=='dividend']
    assert dividends[0]['quantity']==500 and float(dividends[0]['amount'])==350
    assert a['curve'][1]['positions']['A']==0
    assert sum(r['kind']=='sale' for r in a['curve'][1]['receivables'].values())==1
    assert float(a['curve'][2]['cash'])-float(a['curve'][1]['cash'])==350
    assert not a['curve'][-1]['receivables']


def test_zero_volume_cannot_fill_and_cash_never_negative():
    ds,data,f=toy(True)
    a=simulate('x',{'fee_bps':30,'minimum_fee':1,'slippage_bps':10},data,f,ds[1:],
               {d:'2015-01-07' for d in ds[1:]},{('A','2015-01-05'):'2015-01-06'})
    assert all(r['nav']=='100000.0' or float(r['nav'])==100000 for r in a['curve'])
    assert not [e for e in a['events'] if e['kind']=='fill']


def test_historical_settlement_transitions():
    _,s,_=clocks({'dividends':{}})
    assert s['2017-09-01']=='2017-09-07'
    assert s['2017-09-05']=='2017-09-07'
    assert s['2024-05-24']=='2024-05-29'
    assert s['2024-05-28']=='2024-05-29'
