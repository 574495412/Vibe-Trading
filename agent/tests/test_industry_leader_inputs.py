"""Source boundary, grouping, native input and real-prefix regression checks."""
from copy import deepcopy
import numpy as np
import pandas as pd
import pytest

from backtest.loaders.industry_peer_inputs import prepare_industry_leader_inputs,completed_leader_price_months
from src.factors.registry import Registry


def inputs(n=12):
    days=pd.date_range('2023-01-31',periods=3,freq='ME')
    columns=[f'S{i}.US'for i in range(1,n+1)]
    close=pd.DataFrame(10.,index=days,columns=columns)
    returns=pd.DataFrame(np.tile(np.arange(1,n+1)/100,(3,1)),index=days,columns=columns)
    clocks=pd.Series(['2023-01-31T21:05Z','2023-02-28T21:05Z','2023-03-31T20:05Z'],index=days)
    members={};headers={};snapshots={str(d.date()):{}for d in days}
    for i,symbol in enumerate(columns,1):
        cik=f'{i:010d}';original=symbol[:-3];accn=cik+'-23-000001'
        members[symbol]=dict(cik=cik,historical_symbol=original)
        headers[cik]=dict(cik=cik,sic='3571',available_at='2022-02-01T20:00Z',unknown_reason=None)
        share=dict(status='AVAILABLE_REPORTED_SHARES',unit='shares',value=str(i*100),
            available_at='2023-01-01T10:00Z',observation_date='2022-12-31',
            report_date='2022-12-31',filed_date='2023-01-01',form='10-Q',
            accession=accn,tag='dei:EntityCommonStockSharesOutstanding',
            source_rows=[dict(accn=accn,form='10-Q',end='2022-12-31',filed='2023-01-01',val=i*100)])
        for day,clock in clocks.items():
            snapshots[str(day.date())][cik]=dict(asof=clock,symbols=[original],lifecycle_exclusion=None,
                market_proxy_unknown_reason=None,market_value_proxy=str(i*1000),nominal_quote='10',
                reported_shares=deepcopy(share),rolled_shares=dict(status='AVAILABLE_SPLIT_ROLLED_REPORTED_SHARES',value=str(i*100),events=[]))
    return dict(monthly_nominal_close=close,monthly_price_return=returns,decision_clocks=clocks,
        security_members=members,classifications=headers,market_value_snapshots=snapshots,
        ff48_mapping={**{f'{i:04d}':i for i in range(1,49)},'3571':35,'2834':13})


def compute(data):
    panel,audit=prepare_industry_leader_inputs(**data)
    return Registry().compute('core_industry_leader_return',panel),panel,audit


def test_source_current_month_unweighted_mean_and_only_smaller_recipients():
    raw,panel,audit=compute(inputs())
    np.testing.assert_allclose(raw.iloc[:,:8],.105)
    assert raw.iloc[:,8:].isna().all().all()
    assert panel['industry_ff48'].eq(35).all().all() and len(audit)==36
    # A cap-weighted mean would be different and is not the source rule.
    assert .105 != pytest.approx(sum(i*i/100 for i in [9,10,11,12])/sum([9,10,11,12]))


def test_exact_seventieth_percentile_in_neither_group_python_not_stata():
    raw,_,_=compute(inputs(10))
    np.testing.assert_allclose(raw.iloc[:,:6],.09)
    assert raw.iloc[:,6:].isna().all().all()
    assert not np.isclose(raw.iloc[0,0],.085)  # Stata's >=.7 leader result.


def test_average_rank_ties_not_ordinal_column_order():
    data=inputs(10)
    for rows in data['market_value_snapshots'].values():
        rows['0000000007']['reported_shares']['value']='800'
        rows['0000000007']['reported_shares']['source_rows'][0]['val']=800
        rows['0000000007']['rolled_shares']['value']='800'
        rows['0000000007']['market_value_proxy']='8000'
    raw,_,_=compute(data)
    np.testing.assert_allclose(raw.iloc[:,:6],.085)
    assert raw.iloc[:,6:].isna().all().all()


def test_missing_leader_return_does_not_reselect_smaller_leader():
    data=inputs(10);data['monthly_price_return'].iloc[:,9]=np.nan
    raw,_,_=compute(data)
    np.testing.assert_allclose(raw.iloc[:,:6],.085)  # only original leaders8&9 observed


def test_other_ff48_group_cannot_transmit_its_return():
    data=inputs()
    for i in [9,10,11,12]:data['classifications'][f'{i:010d}']['sic']='2834'
    raw,_,_=compute(data)
    # Computer group1..8 leaders6..8;pharma9..12 leaders11..12.
    assert raw.iloc[0,0]==pytest.approx(.07)
    assert raw.iloc[0,8]==pytest.approx(.115)


@pytest.mark.parametrize('problem',['wrong_quote','share_rows','stale_shares','future_header','future_snapshot','missing_month','multiple_class'])
def test_native_unknowns_do_not_reuse_old_cap_or_classification(problem):
    data=inputs();row=data['market_value_snapshots']['2023-02-28']['0000000001']
    if problem=='wrong_quote':data['monthly_nominal_close'].iloc[1,0]=11
    elif problem=='share_rows':row['reported_shares']['source_rows'][0]['val']=101
    elif problem=='stale_shares':row['reported_shares']['observation_date']='2022-01-01'
    elif problem=='future_header':data['classifications']['0000000001']['available_at']='2023-04-01T00:00Z'
    elif problem=='future_snapshot':row['asof']='2023-03-01T00:00Z'
    elif problem=='missing_month':del data['market_value_snapshots']['2023-02-28']
    elif problem=='multiple_class':row['symbols']=['S1','S1B']
    raw,panel,_=compute(data)
    key='industry_ff48'if problem=='future_header'else'market_value_proxy'
    assert pd.isna(panel[key].iloc[1,0]) and pd.isna(raw.iloc[1,0])


def test_unknown_sic_not_other_or_two_digit_substitute():
    data=inputs();data['classifications']['0000000001']['sic']='9999'
    raw,panel,_=compute(data)
    assert panel['industry_ff48'].iloc[:,0].isna().all() and raw.iloc[:,0].isna().all()


def test_actual_future_return_and_cap_change_prefix_exact():
    data=inputs();raw,_,_=compute(data)
    changed=deepcopy(data);changed['monthly_price_return'].iloc[2]*=20
    row=changed['market_value_snapshots']['2023-03-31']['0000000001']
    row['reported_shares']['value']='9900';row['reported_shares']['source_rows'][0]['val']=9900
    row['rolled_shares']['value']='9900';row['market_value_proxy']='99000'
    alternate,_,_=compute(changed)
    pd.testing.assert_frame_equal(raw.iloc[:2],alternate.iloc[:2],check_exact=True)
    short=deepcopy(data)
    for key in ['monthly_nominal_close','monthly_price_return','decision_clocks']:short[key]=short[key].iloc[:2]
    del short['market_value_snapshots']['2023-03-31']
    truncated,_,_=compute(short)
    pd.testing.assert_frame_equal(raw.iloc[:2],truncated,check_exact=True)


@pytest.mark.parametrize('bad',['missing_group','two_digit','boolean_group'])
def test_invalid_ff48_mapping_rejected(bad):
    data=inputs()
    if bad=='missing_group':del data['ff48_mapping']['0048']
    elif bad=='two_digit':data['ff48_mapping']['35']=35
    else:data['ff48_mapping']['3571']=True
    with pytest.raises(ValueError,match='complete FF48'):compute(data)


def test_monthly_grid_cannot_compress_missing_month():
    data=inputs()
    for key in ['monthly_nominal_close','monthly_price_return','decision_clocks']:data[key]=data[key].iloc[[0,2]]
    with pytest.raises(ValueError,match='Consecutive calendar months'):compute(data)


def test_completed_month_formation_never_reads_following_month_outcomes():
    import exchange_calendars as xcals
    cal=xcals.get_calendar('XNYS',start='2022-01-01',end='2024-01-01')
    days=cal.sessions_in_range('2023-01-03','2023-04-28')
    price=pd.DataFrame({'A':np.arange(len(days),dtype=float)+100},index=days)
    blocked=pd.DataFrame(False,index=days,columns=['A'])
    decision=pd.Timestamp('2023-03-31')
    clocks=pd.Series([cal.session_close(decision)+pd.Timedelta(minutes=5)],index=pd.DatetimeIndex([decision]))
    native=completed_leader_price_months(price,clocks,event_mask=blocked)
    assert native['windows'][0]['start']=='2023-02-28'and native['windows'][0]['end']=='2023-03-31'
    assert native['returns'].iloc[0,0]==pytest.approx(price.at[decision,'A']/price.at[pd.Timestamp('2023-02-28'),'A']-1)
    altered=price.copy();altered.loc['2023-04-01':]*=77
    changed=completed_leader_price_months(altered,clocks,event_mask=blocked)
    pd.testing.assert_frame_equal(native['returns'],changed['returns'],check_exact=True)
    truncated=completed_leader_price_months(price.loc[:decision],clocks,event_mask=blocked.loc[:decision])
    pd.testing.assert_frame_equal(native['returns'],truncated['returns'],check_exact=True)
    blocked.at[pd.Timestamp('2023-03-01'),'A']=True
    assert completed_leader_price_months(price,clocks,event_mask=blocked)['returns'].isna().all().all()


def test_intraday_current_month_close_cannot_be_admitted():
    import exchange_calendars as xcals
    cal=xcals.get_calendar('XNYS',start='2022-01-01',end='2024-01-01')
    days=cal.sessions_in_range('2023-01-03','2023-03-31')
    frame=pd.DataFrame(100.,index=days,columns=['A']);day=days[-1]
    clocks=pd.Series([cal.session_close(day)-pd.Timedelta(minutes=1)],index=pd.DatetimeIndex([day]))
    with pytest.raises(ValueError,match='already be completed'):
        completed_leader_price_months(frame,clocks,event_mask=frame.eq(0))
