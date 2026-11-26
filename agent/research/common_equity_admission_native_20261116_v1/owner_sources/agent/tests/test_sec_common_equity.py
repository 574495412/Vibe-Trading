"""No missing-preferred-as-zero and no parent/NCI/par substitution."""
from copy import deepcopy
import pytest
from backtest.loaders.sec_common_equity import index_common_equity_facts,common_equity_snapshot
from backtest.loaders.annual_operating_inputs import index_annual_operating_filings

ACC='0000000001-24-000001'

def fixture():
    filings=index_annual_operating_filings([dict(accessionNumber=ACC,reportDate='2023-12-31',filingDate='2024-02-01',form='10-K',acceptanceDateTime='2024-02-01T20:00:00Z')])
    gaap={}
    for tag,value,unit in [('StockholdersEquity',100,'USD'),('PreferredStockSharesIssued',0,'shares'),('PreferredStockValue',0,'USD')]:
        gaap[tag]={'units':{unit:[dict(accn=ACC,end='2023-12-31',filed='2024-02-01',form='10-K',val=value)]}}
    return filings,dict(facts={'us-gaap':gaap})

def run(filings,facts,asof='2024-03-01T21:00:00Z'):
    return common_equity_snapshot(filings,index_common_equity_facts(facts),asof=asof)

def test_explicit_zero_identity_and_negative_parent_preserved():
    f,x=fixture();r=run(f,x);assert r['value']=='100'and r['method']=='explicit_no_issued_preferred_identity'
    x['facts']['us-gaap']['StockholdersEquity']['units']['USD'][0]['val']=-20
    assert run(f,x)['value']=='-20'

@pytest.mark.parametrize('tag',['StockholdersEquity','PreferredStockSharesIssued','PreferredStockValue'])
def test_missing_required_field_never_zero(tag):
    f,x=fixture();del x['facts']['us-gaap'][tag];assert run(f,x)['status']=='UNKNOWN'

@pytest.mark.parametrize('tag,unit,value',[('PreferredStockSharesIssued','shares',1),('PreferredStockValue','USD',1),('PreferredStockSharesIssued','shares',.5),('PreferredStockValue','USD',True)])
def test_preferred_nonzero_fractional_or_invalid_does_not_derive(tag,unit,value):
    f,x=fixture();x['facts']['us-gaap'][tag]['units'][unit][0]['val']=value
    assert run(f,x)['status']=='UNKNOWN'

def test_outstanding_zero_does_not_replace_issued_zero():
    f,x=fixture();gaap=x['facts']['us-gaap'];gaap['PreferredStockSharesOutstanding']=gaap.pop('PreferredStockSharesIssued')
    assert run(f,x)['status']=='UNKNOWN'

def test_nci_total_does_not_replace_parent():
    f,x=fixture();gaap=x['facts']['us-gaap'];gaap['StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest']=gaap.pop('StockholdersEquity')
    assert run(f,x)['status']=='UNKNOWN'

@pytest.mark.parametrize('problem',['unit','filed','period','duration','conflict'])
def test_exact_filing_point_identity(problem):
    f,x=fixture();node=x['facts']['us-gaap']['StockholdersEquity'];row=node['units']['USD'][0]
    if problem=='unit':node['units']['HKD']=node['units'].pop('USD')
    elif problem=='filed':row['filed']='2024-02-02'
    elif problem=='period':row['end']='2022-12-31'
    elif problem=='duration':row['start']='2023-01-01'
    else:node['units']['USD'].append(dict(row,val=200))
    assert run(f,x)['status']=='UNKNOWN'

def test_literal_and_identity_conflicts_not_rescued():
    f,x=fixture();row=deepcopy(x['facts']['us-gaap']['StockholdersEquity']);x['facts']['us-gaap']['CommonStockholdersEquity']=row
    assert run(f,x)['method']=='literal_common_equity'
    row['units']['USD'][0]['val']=99;assert run(f,x)['reason']=='literal_and_zero_preferred_identity_disagree'

def test_invalid_present_literal_not_rescued_by_identity():
    f,x=fixture();row=deepcopy(x['facts']['us-gaap']['StockholdersEquity']);row['units']['USD'][0]['val']=True
    x['facts']['us-gaap']['CommonStockholdersEquity']=row
    assert run(f,x)['reason']=='invalid_present_literal_common_equity'

def test_known_contradictory_preferred_controls():
    f,x=fixture();row=deepcopy(x['facts']['us-gaap']['PreferredStockSharesIssued']);row['units']['shares'][0]['val']=1
    x['facts']['us-gaap']['PreferredStockSharesOutstanding']=row
    assert run(f,x)['reason']=='contradictory_or_invalid_preferred_control'

def test_latest_missing_amendment_and_source_clock():
    f,x=fixture();assert run(f,x,'2024-02-01T20:30:00Z')['reason']=='no_known_annual'
    new=dict(f[0],accession='0000000001-24-000002',available_at='2024-02-10T21:00:00+00:00',filed='2024-02-10',form='10-K/A')
    assert run(f+[new],x)['status']=='UNKNOWN'
    assert run(f,x,'2026-03-01T21:00:00Z')['reason']=='stale_latest_annual'
