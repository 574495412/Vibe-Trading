"""Gross proceeds are not net debt,missing zeros,or partial-year flows."""
from copy import deepcopy
import pytest
from backtest.loaders.sec_debt_issuance import TAG,index_debt_issuance_facts,annual_debt_issuance_snapshot

def fixture(value):
    selected=dict(accession='0000000001-24-000001',period_end='2023-12-31',filed='2024-02-01',form='10-K',available_at='2024-02-01T21:00:00+00:00')
    row=dict(accn=selected['accession'],end=selected['period_end'],start='2023-01-01',filed=selected['filed'],form='10-K',val=value)
    facts={'facts':{'us-gaap':{TAG:{'units':{'USD':[row]}}}}}
    return selected,facts

def run(selected,facts):return annual_debt_issuance_snapshot(selected,index_debt_issuance_facts(facts),asof='2024-03-01T21:00:00Z')

@pytest.mark.parametrize('value',[0,100])
def test_literal_gross_zero_and_positive(value):
    selected,facts=fixture(value);r=run(selected,facts);assert r['status']=='KNOWN_GROSS_LONGTERM_DEBT_ISSUANCE'and r['value']==str(value)

@pytest.mark.parametrize('problem',['missing','net_tag','quarter','wrong_unit','negative','different_filed','conflict'])
def test_no_field_or_period_substitutes(problem):
    selected,facts=fixture(100);gaap=facts['facts']['us-gaap'];row=gaap[TAG]['units']['USD'][0]
    if problem=='missing':del gaap[TAG]
    elif problem=='net_tag':gaap['ProceedsFromIssuanceOfLongTermDebtAndCapitalSecuritiesNet']=gaap.pop(TAG)
    elif problem=='quarter':row['start']='2023-10-01'
    elif problem=='wrong_unit':gaap[TAG]['units']['HKD']=gaap[TAG]['units'].pop('USD')
    elif problem=='negative':row['val']=-100
    elif problem=='different_filed':row['filed']='2024-02-02'
    else:gaap[TAG]['units']['USD'].append(dict(row,val=101))
    assert run(selected,facts)['status']=='UNKNOWN'
