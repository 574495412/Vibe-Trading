from copy import deepcopy
import pandas as pd
import pytest
from backtest.loaders.sec_quarterly_income import quarterly_parent_income_records,select_parent_income_snapshot,TAG

def fixture(value=-5):
    metadata=[dict(accessionNumber='A',form='10-Q',reportDate='2023-03-31',filingDate='2023-05-01',acceptanceDateTime='2023-05-01T20:00:00Z')]
    row=dict(accn='A',form='10-Q',start='2023-01-01',end='2023-03-31',filed='2023-05-01',val=value)
    return metadata,{TAG:{'units':{'USD':[row]}}}

@pytest.mark.parametrize('value',[-5,0,9])
def test_direct_parent_measure_preserves_signed_and_zero_values(value):
    metadata,gaap=fixture(value);before=deepcopy(gaap);records=quarterly_parent_income_records(metadata,gaap)
    assert select_parent_income_snapshot(records,'2023-05-01T20:59:59Z')['value']is None
    state=select_parent_income_snapshot(records,'2023-05-01T21:00:00Z')
    assert state['value']==str(value)and state['source_tag']==TAG and gaap==before

@pytest.mark.parametrize('change',['ytd','wrong_unit','wrong_form','wrong_filed','conflict','bool','nan','nci_alias'])
def test_missing_and_non_equivalent_inputs_never_become_income(change):
    metadata,gaap=fixture();row=gaap[TAG]['units']['USD'][0]
    if change=='ytd':row['start']='2022-10-01'
    elif change=='wrong_unit':gaap[TAG]['units']={'EUR':[row]}
    elif change=='wrong_form':row['form']='10-K'
    elif change=='wrong_filed':row['filed']='2023-05-02'
    elif change=='conflict':gaap[TAG]['units']['USD'].append(dict(row,val=-4))
    elif change=='bool':row['val']=True
    elif change=='nan':row['val']='NaN'
    else:gaap['IncomeLossFromContinuingOperationsIncludingPortionAttributableToNoncontrollingInterest']=gaap.pop(TAG)
    records=quarterly_parent_income_records(metadata,gaap)
    assert select_parent_income_snapshot(records,'2023-05-02T21:00:00Z')['value']is None

def test_missing_new_quarter_invalidates_old_and_unreported_q4_is_not_synthesized():
    metadata,gaap=fixture();records=quarterly_parent_income_records(metadata,gaap)
    missing=dict(metadata[0],accessionNumber='B',reportDate='2023-06-30',filingDate='2023-08-01',acceptanceDateTime='2023-08-01T20:00:00Z')
    newer=quarterly_parent_income_records(metadata+[missing],gaap)
    assert select_parent_income_snapshot(newer,'2023-08-01T21:00:00Z')['status']=='UNKNOWN'
    annual=dict(missing,accessionNumber='K',form='10-K',reportDate='2023-12-31',filingDate='2024-02-01',acceptanceDateTime='2024-02-01T20:00:00Z')
    assert quarterly_parent_income_records(metadata+[annual],gaap)==records

def test_conflicting_accession_and_missing_clock_reject():
    metadata,gaap=fixture()
    with pytest.raises(ValueError):quarterly_parent_income_records(metadata*2,gaap)
    metadata[0]['acceptanceDateTime']='2023-05-01T20:00:00'
    with pytest.raises(ValueError):quarterly_parent_income_records(metadata,gaap)

def test_future_report_period_cannot_become_known_before_filing():
    metadata,gaap=fixture();metadata[0]['acceptanceDateTime']='2023-03-01T20:00:00Z'
    with pytest.raises(ValueError):quarterly_parent_income_records(metadata,gaap)

def test_latest_known_version_and_future_prefix_unchanged():
    metadata,gaap=fixture();base=quarterly_parent_income_records(metadata,gaap)
    amendment=dict(metadata[0],accessionNumber='B',form='10-Q/A',filingDate='2023-05-05',acceptanceDateTime='2023-05-05T20:00:00Z')
    row=dict(gaap[TAG]['units']['USD'][0],accn='B',form='10-Q/A',filed='2023-05-05',val=-3)
    gaap[TAG]['units']['USD'].append(row);all_records=quarterly_parent_income_records(metadata+[amendment],gaap)
    assert select_parent_income_snapshot(all_records,'2023-05-02T21:00:00Z')==select_parent_income_snapshot(base,'2023-05-02T21:00:00Z')
    assert select_parent_income_snapshot(all_records,'2023-05-05T21:00:00Z')['value']=='-3'
    assert select_parent_income_snapshot(all_records,'2023-11-01T21:00:00Z')['status']=='STALE'
