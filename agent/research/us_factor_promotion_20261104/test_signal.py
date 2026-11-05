from copy import deepcopy
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path

import pytest

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('us_forward_signal',HERE/'signal.py')
signal=importlib.util.module_from_spec(spec);spec.loader.exec_module(signal)
RULES=json.loads((HERE/'policy.json').read_text())
ASOF=datetime(2026,11,4,15,tzinfo=timezone.utc)


def financial_fixture():
    rows=[{'form':'10-K','reportDate':'2025-12-31','acceptanceDateTime':'2026-02-01T15:00:00Z',
           'accessionNumber':'new','primaryDocument':'annual.htm'},
          {'form':'10-K','reportDate':'2024-12-31','acceptanceDateTime':'2025-02-01T15:00:00Z',
           'accessionNumber':'old','primaryDocument':'older.htm'}]
    subs={'cik':'1','filings':{'recent':{k:[r[k] for r in rows] for k in rows[0]}}}
    facts={'facts':{'us-gaap':{}}}
    for k,val in [('cfo',20),('income',5),('assets',100)]:
        entries=[]
        for acc,year in [('new',2025),('old',2024)]:
            f={'accn':acc,'end':f'{year}-12-31','val':val}
            if k!='assets':f['start']=f'{year}-01-01'
            entries.append(f)
        facts['facts']['us-gaap'][RULES['formula'][k+'_tag']]={
            'label':'Net Income (Loss) Attributable to Parent' if k=='income' else k,
            'units':{'USD':entries}}
    return facts,subs


def test_latest_annual_and_exact_parent_tag():
    f,s=financial_fixture()
    out=signal.annual_signal(f,s,ASOF,RULES['formula'])
    assert out['score']=='0.15' and out['accession']=='new'
    f['facts']['us-gaap']['NetIncomeLoss']['label']='Consolidated profit'
    assert signal.annual_signal(f,s,ASOF,RULES['formula'])['reason']=='income_semantics_unverified'


def test_latest_incomplete_never_falls_back_to_old_filing():
    f,s=financial_fixture()
    f['facts']['us-gaap']['Assets']['units']['USD']=f['facts']['us-gaap']['Assets']['units']['USD'][1:]
    out=signal.annual_signal(f,s,ASOF,RULES['formula'])
    assert out['status']=='UNKNOWN' and out['accession']=='new'


def test_future_filing_does_not_change_past_score():
    f,s=financial_fixture()
    f2,s2=deepcopy(f),deepcopy(s)
    s2['filings']['recent']['acceptanceDateTime'][0]='2027-02-01T15:00:00Z'
    out=signal.annual_signal(f2,s2,ASOF,RULES['formula'])
    assert out['accession']=='old'
    f2['facts']['us-gaap']['NetIncomeLoss']['units']['USD'][0]['val']=10**20
    assert signal.annual_signal(f2,s2,ASOF,RULES['formula'])==out


def test_period_mismatch_is_unknown():
    f,s=financial_fixture()
    f['facts']['us-gaap']['NetIncomeLoss']['units']['USD'][0]['start']='2025-01-03'
    assert signal.annual_signal(f,s,ASOF,RULES['formula'])['reason']=='fiscal_period_or_assets_invalid'


def states_for(n_known):
    members=[{'symbol':f'S{i}'} for i in range(10)]
    states={m['symbol']:{'eligible_for_reference_weights':i!=9,
        'fundamental':{'status':'AVAILABLE','score':str(i),'core_score':str(i)} if i<n_known
        else {'status':'UNKNOWN'}} for i,m in enumerate(members)}
    return members,states


def test_ineligible_member_keeps_denominator_and_cash_budget():
    members,states=states_for(8)
    out=signal.portfolio(members,states,RULES['portfolio'])
    assert out['reference_weights']['S9']=='0'
    assert out['cash_weight']=='0.3280'
    assert len(out['selected'])==5


def test_fewer_than_five_known_leaves_quality_in_cash():
    members,states=states_for(4)
    out=signal.portfolio(members,states,RULES['portfolio'])
    assert out['selected']==[] and out['cash_weight']=='0.712'


def test_owning_factor_preserves_unknown_and_matches_decimal():
    f,s=financial_fixture()
    good=signal.annual_signal(f,s,ASOF,RULES['formula'])
    states={'KNOWN':{'fundamental':good,'source_known_at_utc':'2026-11-04T14:00:00Z'},
            'UNKNOWN':{'fundamental':{'status':'UNKNOWN'},'source_known_at_utc':'2026-11-04T14:00:00Z'}}
    receipt=signal.bind_workspace_factor(states,ASOF)
    assert receipt['compared_known_values']==1 and receipt['preserved_unknown_values']==1
    assert states['KNOWN']['fundamental']['core_score']=='0.15'


def test_capture_refuses_overwrite(tmp_path):
    with pytest.raises(ValueError,match='already exists'):
        signal.capture(RULES,tmp_path)


def test_month_end_after_close_before_decision_keeps_same_decision():
    clocks=signal.decision_clocks(signal.stamp('2026-11-30T21:02:00Z'))
    assert clocks==('2026-11-30','2026-12-01T14:30:00+00:00','2026-11-30T21:05:00+00:00')
