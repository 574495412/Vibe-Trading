from copy import deepcopy
import pandas as pd
import numpy as np
from .coverage import extract
from .formation import panels
from .run import payment_schedule
from ..us_factor_promotion_20261104 import historical_execution as h
from src.factors.zoo.core import cfo_improvement_assets


def facts(rows):
    return {'Assets':{'units':{'USD':rows}}}


def test_same_accession_and_instant_only():
    rows = [{'accn':'new','end':'2023-12-31','val':200},
            {'accn':'old','end':'2023-12-31','val':999},
            {'accn':'new','start':'2023-01-01','end':'2023-12-31','val':888}]
    assert extract(facts(rows),'Assets','new','2023-12-31',instant=True)['value']=='200'
    assert extract(facts(rows),'Assets','missing','2023-12-31',instant=True)['status']=='UNKNOWN'


def test_conflicting_values_never_fill():
    row = {'accn':'a','end':'2023-12-31','val':200}
    assert extract(facts([row,dict(row)]),'Assets','a','2023-12-31',instant=True)['status']=='AVAILABLE'
    assert extract(facts([row,dict(row,val=201)]),'Assets','a','2023-12-31',instant=True)['reason']=='conflicting'


def test_quarters_currency_and_nonfinite_rejected():
    row = {'accn':'a','start':'2023-10-01','end':'2023-12-31','val':200}
    assert extract(facts([row]),'Assets','a','2023-12-31')['status']=='UNKNOWN'
    row.pop('start'); row['val']='NaN'
    assert extract(facts([row]),'Assets','a','2023-12-31',instant=True)['status']=='UNKNOWN'
    assert extract({'Assets':{'units':{'CAD':[dict(row,val=200)]}}},'Assets','a','2023-12-31',instant=True)['status']=='UNKNOWN'


def test_annual_alignment():
    row = {'accn':'a','start':'2022-02-01','end':'2023-01-31','val':200}
    assert extract(facts([row]),'Assets','a','2023-01-31',start='2022-02-01')['status']=='AVAILABLE'
    assert extract(facts([row]),'Assets','a','2023-01-31',start='2022-01-01')['status']=='UNKNOWN'


def test_future_or_missing_cfo_not_zero():
    at = pd.DatetimeIndex(['2023-03-01T21:05:00Z']); columns = ['A','B','C','D']
    frame = lambda v: pd.DataFrame([v],index=at,columns=columns)
    panel = {'fund:cfo':frame([-2,-1,4,7]), 'fund:previous_cfo':frame([2,1,np.nan,3]),
        'fund:total_assets':frame([10,10,10,10]),
        'available_at':pd.DataFrame({s:pd.Series(pd.to_datetime([t],utc=True),index=at) for s,t in
            zip(columns,['2023-02-01','2023-02-01','2023-02-01','2023-03-02'])})}
    result = cfo_improvement_assets.compute(panel)
    assert np.isfinite(result.iloc[0,:2]).all() and result.iloc[0,0]<result.iloc[0,1]
    assert result.iloc[0,2:].isna().all()


def test_payment_after_weekend_and_outside_window():
    actions = {'SPY':{'2023-03-16':{'ex_date':'2023-03-16','pay_date':'2023-03-18','amount':'1'},
                       '2026-09-18':{'ex_date':'2026-09-18','pay_date':'2026-10-30','amount':'2'}}}
    due = payment_schedule(actions,h.calendar())
    assert list(due)==['2023-03-20'] and due['2023-03-20'][0]['ex_date']=='2023-03-16'
