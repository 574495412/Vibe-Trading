from copy import deepcopy
import pandas as pd
import pytest
from backtest.loaders.sec_quarterly_cash import quarterly_cash_records,select_quarterly_cash
from backtest.loaders.sec_cash_productivity import TAGS

def fixture(amount=20,combined=True):
    m=dict(accessionNumber='A',form='10-Q',reportDate='2023-03-31',filingDate='2023-05-01',acceptanceDateTime='2023-05-01T20:00:00Z')
    def row(tag,value):return {'units':{'USD':[dict(accn='A',form='10-Q',filed=m['filingDate'],end=m['reportDate'],val=value)]}}
    gaap={TAGS[0]:row(TAGS[0],100)}
    if combined:gaap[TAGS[1]]=row(TAGS[1],amount)
    else:gaap[TAGS[2]]=row(TAGS[2],amount);gaap[TAGS[3]]=row(TAGS[3],0)
    return [m],dict(facts={'us-gaap':gaap})

@pytest.mark.parametrize('amount',[0,20,100])
@pytest.mark.parametrize('combined',[True,False])
def test_literal_and_two_explicit_components_preserve_zero(amount,combined):
    metadata,facts=fixture(amount,combined);before=deepcopy(facts);rows=quarterly_cash_records(metadata,facts)
    assert select_quarterly_cash(rows,'2023-05-01T20:59:59Z')['cash_investments']is None
    r=select_quarterly_cash(rows,'2023-05-01T21:00:00Z');assert float(r['cash_investments'])==amount and r['assets']=='100'
    assert facts==before

@pytest.mark.parametrize('mode',['absent_sti','wrong_unit','flow','wrong_filed','conflict','bool','negative','cash_exceeds','combined_components_disagree'])
def test_unknown_or_conflicting_sources_remain_unknown(mode):
    metadata,facts=fixture(20,mode!='absent_sti');g=facts['facts']['us-gaap'];tag=TAGS[1]if mode!='absent_sti'else TAGS[2];row=g[tag]['units']['USD'][0]
    if mode=='absent_sti':g.pop(TAGS[3])
    elif mode=='wrong_unit':g[tag]['units']={'EUR':[row]}
    elif mode=='flow':row['start']='2023-01-01'
    elif mode=='wrong_filed':row['filed']='2023-05-02'
    elif mode=='conflict':g[tag]['units']['USD'].append(dict(row,val=30))
    elif mode=='bool':row['val']=True
    elif mode=='negative':row['val']=-1
    elif mode=='cash_exceeds':row['val']=101
    else:
        _,other=fixture(20,False);g.update(other['facts']['us-gaap']);g[TAGS[3]]['units']['USD'][0]['val']=1
    r=select_quarterly_cash(quarterly_cash_records(metadata,facts),'2023-05-02T21:00:00Z')
    assert r['status']=='UNKNOWN'and r['cash_investments']is None

def test_latest_missing_invalidates_old_and_future_data_cannot_rewrite_prefix():
    metadata,facts=fixture();old=quarterly_cash_records(metadata,facts)
    new=dict(metadata[0],accessionNumber='B',reportDate='2023-06-30',filingDate='2023-07-15',acceptanceDateTime='2023-07-15T20:00:00Z')
    rows=quarterly_cash_records(metadata+[new],facts)
    assert select_quarterly_cash(rows,'2023-07-01T21:00:00Z')==select_quarterly_cash(old,'2023-07-01T21:00:00Z')
    assert select_quarterly_cash(rows,'2023-07-15T21:00:00Z')['status']=='UNKNOWN'

def test_source_three_month_support_and_new_york_boundary():
    metadata,facts=fixture();metadata[0]['acceptanceDateTime']='2023-05-01T00:00:00Z';metadata[0]['filingDate']='2023-04-30'
    for tag in facts['facts']['us-gaap'].values():tag['units']['USD'][0]['filed']='2023-04-30'
    rows=quarterly_cash_records(metadata,facts)
    assert select_quarterly_cash(rows,'2023-06-30T20:00:00Z')['status']=='AVAILABLE'
    assert select_quarterly_cash(rows,'2023-07-03T20:00:00Z')['status']=='EXPIRED_PUBLICATION_MONTH'

def test_annual_balance_is_valid_without_inventing_flow_quarter():
    metadata,facts=fixture();metadata[0]['form']='10-K'
    for tag in facts['facts']['us-gaap'].values():tag['units']['USD'][0]['form']='10-K'
    assert quarterly_cash_records(metadata,facts)[0]['status']=='AVAILABLE'

def test_bad_original_metadata_rejects_and_explicit_fiscal_age_expires():
    metadata,facts=fixture()
    with pytest.raises(ValueError):quarterly_cash_records(metadata*2,facts)
    metadata[0]['acceptanceDateTime']='2023-05-01T20:00:00'
    with pytest.raises(ValueError):quarterly_cash_records(metadata,facts)
    metadata,facts=fixture();metadata[0]['acceptanceDateTime']='2023-10-01T20:00:00Z';metadata[0]['filingDate']='2023-10-01'
    for tag in facts['facts']['us-gaap'].values():tag['units']['USD'][0]['filed']='2023-10-01'
    assert select_quarterly_cash(quarterly_cash_records(metadata,facts),'2023-10-01T21:00:00Z')['status']=='STALE_QUARTER'
