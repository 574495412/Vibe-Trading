from copy import deepcopy
import numpy as np
import pandas as pd
import pytest
from backtest.loaders.annual_filing_inputs import index_annual_rnd_facts,admit_annual_rnd
from backtest.loaders.industry_peer_inputs import admit_reported_market_proxy
from src.factors.registry import Registry


def annual():
    return dict(accession='A',form='10-K',annual_start='2023-01-01',period_end='2023-12-31',
                available_at='2024-03-15T20:00:00Z',annual_start_conflict=False)


def facts():
    return dict(facts={'us-gaap':{'ResearchAndDevelopmentExpense':{'units':{'USD':[
        dict(accn='A',form='10-K',start='2023-01-01',end='2023-12-31',filed='2024-03-15',val=20)]}}}})


def snapshot():
    return dict(asof='2024-03-28T20:05:00Z',symbols=['TEST'],lifecycle_exclusion=None,market_proxy_unknown_reason=None,
        nominal_quote='100',market_value_proxy='100000',reported_shares=dict(status='AVAILABLE_REPORTED_SHARES',
            accession='Q',form='10-Q',report_date='2023-12-31',filed_date='2024-03-15',
            available_at='2024-03-15T20:00:00Z',observation_date='2024-03-01',unit='shares',
            tag='dei:EntityCommonStockSharesOutstanding',value='1000',source_rows=[
                dict(accn='Q',form='10-Q',end='2024-03-01',filed='2024-03-15',val=1000)]),
        rolled_shares=dict(status='AVAILABLE_SPLIT_ROLLED_REPORTED_SHARES',value='1000',events=[]))


def rd(a=None,f=None,asof='2024-03-28T20:05:00Z'):
    return admit_annual_rnd(a or annual(),index_annual_rnd_facts(f or facts()),asof=asof)


def cap(row=None,quote=100,asof='2024-03-28T20:05:00Z'):
    return admit_reported_market_proxy(row or snapshot(),symbol='TEST',asof=asof,source_date='2024-03-28',nominal_quote=quote)


def test_source_rnd_ratio_and_native_market_proxy_arithmetic():
    r,c=rd(),cap();assert r['status']=='KNOWN_REPORTED_RND' and c['status']=='KNOWN_REPORTED_MARKET_PROXY'
    p={k:pd.DataFrame([[v]],index=[pd.Timestamp('2024-03-28')],columns=['TEST']) for k,v in
       [('fund:annual_rd',float(r['value'])),('fund:reported_market_proxy',float(c['value']))]}
    assert Registry().compute('core_annual_rd_market_proxy',p).iat[0,0]==pytest.approx(.0002)


@pytest.mark.parametrize('value',[0,-20,20])
def test_reported_finite_signed_values_are_not_missing_or_imputed(value):
    f=facts();f['facts']['us-gaap']['ResearchAndDevelopmentExpense']['units']['USD'][0]['val']=value
    assert rd(f=f)['value']==str(value)
    f['facts']['us-gaap'].clear();assert rd(f=f)['status']=='UNKNOWN'


def test_wrong_unit_other_tag_components_and_conflict_cannot_rescue():
    f=facts();node=f['facts']['us-gaap']['ResearchAndDevelopmentExpense']
    node['units']['EUR']=node['units'].pop('USD');assert rd(f=f)['reason']=='wrong_rnd_unit'
    f=facts();rows=f['facts']['us-gaap']['ResearchAndDevelopmentExpense']['units']['USD'];rows.append(dict(rows[0],val=21))
    assert rd(f=f)['reason']=='conflicting_rnd_values'
    f=facts();f['facts']['us-gaap']['ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost']=f['facts']['us-gaap'].pop('ResearchAndDevelopmentExpense')
    assert rd(f=f)['status']=='UNKNOWN'


@pytest.mark.parametrize('change',[{'available_at':'2024-04-01T20:00:00Z'},{'available_at':'2020-03-15T20:00:00Z'},
    {'annual_start':'2023-10-01'},{'annual_start_conflict':True},{'accession':'NEW','form':'10-K/A'}])
def test_future_stale_nonannual_or_new_missing_filing_remains_unknown(change):
    a=annual();a.update(change);assert rd(a=a)['status']=='UNKNOWN'


def test_future_fact_rows_do_not_rewrite_prior_rnd_state():
    f=facts();expected=rd(f=f);rows=f['facts']['us-gaap']['ResearchAndDevelopmentExpense']['units']['USD']
    rows.append(dict(rows[0],filed='2025-03-15',val=999))
    assert rd(f=f)==expected


@pytest.mark.parametrize('value',[np.inf,np.nan,'1e309','1e-400'])
def test_nonfinite_or_unrepresentable_rnd_stays_unknown(value):
    f=facts();f['facts']['us-gaap']['ResearchAndDevelopmentExpense']['units']['USD'][0]['val']=value
    assert rd(f=f)['status']=='UNKNOWN'


def test_source_integer_share_roll_forward_and_bad_quote_binding():
    row=snapshot();row['rolled_shares'].update(value='2000',events=[dict(symbol='TEST',kind='INTEGER_FORWARD_SPLIT_MODEL',session='2024-03-15',ratio='2')])
    row['market_value_proxy']='200000';assert cap(row)['status']=='KNOWN_REPORTED_MARKET_PROXY'
    row['rolled_shares']['value']='3000';row['market_value_proxy']='300000'
    assert cap(row)['reason']=='rolled_share_quantity_mismatch'
    assert cap(quote=101)['reason']=='nominal_quote_binding_mismatch'


@pytest.mark.parametrize('change',[
    lambda r:r.update(symbols=['TEST','OTHER']),lambda r:r.update(lifecycle_exclusion='suspended'),
    lambda r:r['reported_shares'].update(available_at='2024-04-01T20:00:00Z'),
    lambda r:r['reported_shares'].update(tag='WeightedAverageNumberOfSharesOutstandingBasic'),
    lambda r:r['reported_shares']['source_rows'][0].update(val=1001),
    lambda r:r['reported_shares'].update(observation_date='2023-01-01'),
    lambda r:r['reported_shares'].update(report_date='2024-03-10'),
])
def test_unverified_share_classes_clocks_facts_or_units_stay_unknown(change):
    row=snapshot();change(row);assert cap(row)['status']=='UNKNOWN'


def test_invalid_proxy_arithmetic_raises_instead_of_accepting_false_source():
    row=snapshot();row['market_value_proxy']='1'
    with pytest.raises(ValueError,match='disagrees'):cap(row)
