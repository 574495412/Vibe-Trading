from copy import deepcopy
import numpy as np
import pandas as pd
import pytest

from backtest.loaders.industry_peer_inputs import prepare_industry_peer_inputs


def inputs():
    index=pd.date_range('2023-01-31',periods=3,freq='ME')
    frame=pd.DataFrame(100.,index=index,columns=['A.US'])
    clock=pd.Series(['2023-01-31T21:15Z','2023-02-28T21:15Z','2023-03-31T20:15Z'],index=index)
    membership={'A.US':dict(cik='0000000001',historical_symbol='A')}
    header={'0000000001':dict(cik='0000000001',sic='3571',available_at='2022-02-01T20:00Z')}
    snapshots={}
    for date,stamp in zip(index,clock):
        snapshots[str(date.date())]={'0000000001':dict(asof=stamp,symbols=['A'],lifecycle_exclusion=None,
            market_proxy_unknown_reason=None,market_value_proxy='1000',nominal_quote='10',
            reported_shares=dict(status='AVAILABLE_REPORTED_SHARES',unit='shares',value='100',available_at='2023-01-01T00:00Z',observation_date='2022-12-31'),
            rolled_shares=dict(status='AVAILABLE_SPLIT_ROLLED_REPORTED_SHARES',value='100'))}
    return dict(monthly_close=frame,monthly_return=frame*0+.02,decision_clocks=clock,
                security_members=membership,classifications=header,market_value_snapshots=snapshots)


def test_source_known_panels_and_explicit_identity():
    panel,audit=prepare_industry_peer_inputs(**inputs())
    assert panel['industry_code'].eq(35).all().all()
    assert panel['market_value_proxy'].eq(1000).all().all() and len(audit)==3


def test_no_previous_month_proxy_fill():
    data=inputs();del data['market_value_snapshots']['2023-02-28']
    panel,audit=prepare_industry_peer_inputs(**data)
    assert np.isnan(panel['market_value_proxy'].iloc[1,0])
    assert audit[1]['proxy_unknown_reason']=='missing_same_month_snapshot'


def test_earlier_in_month_snapshot_is_not_month_end_proxy():
    data=inputs();row=data['market_value_snapshots'].pop('2023-01-31')
    row['0000000001']['asof']='2023-01-30T21:05Z'
    data['market_value_snapshots']['2023-01-30']=row
    panel,audit=prepare_industry_peer_inputs(**data)
    assert np.isnan(panel['market_value_proxy'].iloc[0,0])
    assert audit[0]['proxy_unknown_reason']=='not_decision_session_snapshot'


def test_snapshot_key_cannot_hide_a_different_clock():
    data=inputs();data['market_value_snapshots']['2023-01-31']['0000000001']['asof']='2023-01-30T21:05Z'
    with pytest.raises(ValueError,match='clock disagree'):prepare_industry_peer_inputs(**data)


@pytest.mark.parametrize('problem',['future_header','future_snapshot','future_shares','old_shares',
                                  'missing_proxy','multiple_classes','lifecycle','unknown_unit'])
def test_unknown_components_not_borrowed_or_zero_filled(problem):
    data=inputs();r=data['market_value_snapshots']['2023-01-31']['0000000001']
    if problem=='future_header':data['classifications']['0000000001']['available_at']='2023-04-01T00:00Z'
    elif problem=='future_snapshot':r['asof']='2023-02-01T00:00Z'
    elif problem=='future_shares':r['reported_shares']['available_at']='2023-02-01T00:00Z'
    elif problem=='old_shares':r['reported_shares']['observation_date']='2022-01-01'
    elif problem=='missing_proxy':r['market_value_proxy']=None
    elif problem=='multiple_classes':r['symbols']=['A','B']
    elif problem=='lifecycle':r['lifecycle_exclusion']='suspended'
    elif problem=='unknown_unit':r['reported_shares']['unit']='weighted_average_shares'
    panel,audit=prepare_industry_peer_inputs(**data)
    if problem=='future_header':assert np.isnan(panel['industry_code'].iloc[0,0])
    else:assert np.isnan(panel['market_value_proxy'].iloc[0,0]) and audit[0]['proxy_unknown_reason']


def test_exact_proxy_components_required():
    data=inputs();data['market_value_snapshots']['2023-01-31']['0000000001']['market_value_proxy']='1001'
    with pytest.raises(ValueError,match='disagrees'):prepare_industry_peer_inputs(**data)


def test_future_source_change_does_not_change_earlier_inputs():
    data=inputs();base,_=prepare_industry_peer_inputs(**data)
    r=data['market_value_snapshots']['2023-03-31']['0000000001'];r.update(market_value_proxy='9000',nominal_quote='90')
    changed,_=prepare_industry_peer_inputs(**data)
    for key in base:pd.testing.assert_frame_equal(base[key].iloc[:2],changed[key].iloc[:2])


@pytest.mark.parametrize('problem',['identity','duplicate_month','naive_clock','clock_month','input_axes','gap'])
def test_invalid_input_contract_raises(problem):
    data=inputs()
    if problem=='identity':data['security_members']['A.US']['cik']='1'
    elif problem=='duplicate_month':data['market_value_snapshots']['2023-01-30']=deepcopy(data['market_value_snapshots']['2023-01-31'])
    elif problem=='naive_clock':data['decision_clocks'].iloc[0]='2023-01-31'
    elif problem=='clock_month':data['decision_clocks'].iloc[0]='2023-02-01T00:00Z'
    elif problem=='input_axes':data['monthly_return']=data['monthly_return'].iloc[::-1]
    elif problem=='gap':
        for key in ['monthly_close','monthly_return','decision_clocks']:data[key]=data[key].drop(data[key].index[1])
    with pytest.raises(ValueError):prepare_industry_peer_inputs(**data)
