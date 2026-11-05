"""Synthetic filing-chain and immutable-proof tests; no downloaded prices or orders."""
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path

import pytest
from research.us_factor_promotion_20261104 import reviewed_amendments as resolver
from research.us_factor_promotion_20261104 import signal
from research.cross_market_promotion_20261104.market_inputs import verify_us_resolution

HERE=Path(__file__).resolve().parent
RULES=json.loads((HERE/'policy.json').read_text())['formula']
ASOF=datetime(2026,11,4,18,tzinfo=timezone.utc)
BASE_SHA=resolver.sha(HERE/'policy.json')


def test_working_forward_parser_still_matches_its_frozen_proof():
    """A historical parser improvement must not break the next real capture."""
    policy=json.loads((HERE/'reviewed_amendments_policy_v1.json').read_text())
    artifact=policy['artifacts']['parser_source']
    assert resolver.sha(HERE/Path(artifact['source_path']).name)==artifact['sha256']


@pytest.fixture
def fixture(tmp_path):
    fields={'cfo':'20','income':'5','assets':'100'}
    entry={'cik':'0000000001','symbol':'SYN','financial_accession':'original',
           'amendment_accession':'amendment','period_end':'2025-12-31','annual_start':'2025-01-01',
           'verified_fields_usd':fields,'reviewed_at_utc':'2026-11-04T16:50:00Z',
           'review_artifact':'review','financial_document_artifact':'original',
           'financial_receipt_artifact':'receipt','amendment_source':'https://example.invalid/synthetic-amendment'}
    original=tmp_path/'original.htm';original.write_text('Synthetic proof, not an actual SEC filing.')
    receipt={'status':200,'sha256':resolver.sha(original),'url':'https://example.invalid/synthetic-original'}
    review={'symbol':'SYN','financial_accession':'original',
            'frozen_fundamental_status':{'accession':'amendment','period_end':'2025-12-31'},
            'original_fields_usd':fields,'original_receipt':receipt,
            'amendment_source':entry['amendment_source'],'actual_reviewed_at':entry['reviewed_at_utc']}
    (tmp_path/'review.json').write_text(json.dumps(review));(tmp_path/'receipt.json').write_text(json.dumps(receipt))
    artifacts={name:{'source_path':str(tmp_path/file),'sha256':resolver.sha(tmp_path/file),'snapshot_name':file}
               for name,file in [('original','original.htm'),('review','review.json'),('receipt','receipt.json')]}
    policy={'schema':'reviewed-financial-amendment-policy.v1','revision_id':'synthetic-test-v1',
            'registered_at_utc':'2026-11-04T17:00:00Z','base_policy_sha256':BASE_SHA,
            'orders_enabled':False,'entries':[entry],'artifacts':artifacts}
    path=tmp_path/'policy.json';path.write_text(json.dumps(policy))
    output=tmp_path/'snapshot';output.mkdir()
    binding=resolver.freeze(output,path);package=resolver.load(output,binding,BASE_SHA)
    rows=[{'form':'10-K/A','reportDate':'2025-12-31','acceptanceDateTime':'2026-04-30T21:00:00Z',
           'accessionNumber':'amendment','primaryDocument':'amended.htm'},
          {'form':'10-K','reportDate':'2025-12-31','acceptanceDateTime':'2026-01-29T01:00:00Z',
           'accessionNumber':'original','primaryDocument':'original.htm'}]
    subs={'cik':'1','filings':{'recent':{k:[r[k] for r in rows] for k in rows[0]}}}
    facts={'cik':1,'facts':{'us-gaap':{}}}
    for field,value in fields.items():
        fact={'accn':'original','end':'2025-12-31','val':int(value)}
        if field!='assets':fact['start']='2025-01-01'
        facts['facts']['us-gaap'][RULES[field+'_tag']]={
            'label':'Net Income (Loss) Attributable to Parent' if field=='income' else field,
            'units':{'USD':[fact]}}
    return output,binding,package,facts,subs


def calculate(fixture,asof=ASOF):
    _,_,package,facts,subs=fixture
    base=signal.annual_signal(facts,subs,asof,RULES)
    return base,resolver.resolve(base,facts,subs,asof,RULES,signal.annual_signal,package)


def test_exact_review_recovers_values_without_resetting_financial_age(fixture):
    base,out=calculate(fixture)
    assert base['status']=='UNKNOWN' and out['score']=='0.15'
    assert out['accession']=='original' and out['filing_available_at_utc']=='2026-01-29T02:00:00+00:00'
    assert out['resolution_available_at_utc']=='2026-11-04T17:00:00Z'
    assert out['input_resolution']['reviewed_at_utc']=='2026-11-04T16:50:00Z'


def test_before_registration_retains_unknown(fixture):
    base,out=calculate(fixture,datetime(2026,11,4,16,59,tzinfo=timezone.utc))
    assert out==base and out['status']=='UNKNOWN'


@pytest.mark.parametrize('change',['new_amendment','intervening','other_year','wrong_cik','changed_value','amendment_value','missing_original'])
def test_unreviewed_or_changed_chain_never_inherits(fixture,change):
    _,_,_,facts,subs=fixture;columns=subs['filings']['recent']
    if change=='new_amendment':columns['accessionNumber'][0]='unreviewed'
    elif change=='intervening':
        row={k:v[0] for k,v in columns.items()};row.update(accessionNumber='intervening',acceptanceDateTime='2026-03-01T00:00:00Z')
        for k,v in row.items():columns[k].append(v)
    elif change=='other_year':columns['reportDate'][0]='2026-12-31'
    elif change=='wrong_cik':facts['cik']=2
    elif change=='changed_value':facts['facts']['us-gaap'][RULES['cfo_tag']]['units']['USD'][0]['val']=21
    elif change=='amendment_value':
        facts['facts']['us-gaap'][RULES['assets_tag']]['units']['EUR']=[{'accn':'amendment','end':'2025-12-31','val':100}]
    else:
        for values in columns.values():values.pop()
    base,out=calculate(fixture)
    assert out==base and out['status']=='UNKNOWN'


def test_future_filing_does_not_change_current_resolution(fixture):
    before=calculate(fixture)[1];columns=fixture[4]['filings']['recent']
    row={k:v[0] for k,v in columns.items()};row.update(accessionNumber='future',acceptanceDateTime='2027-01-01T00:00:00Z')
    for k,v in row.items():columns[k].append(v)
    assert calculate(fixture)[1]==before


def test_recent_amendment_cannot_extend_original_financial_freshness(fixture):
    base,out=calculate(fixture,datetime(2027,8,5,tzinfo=timezone.utc))
    assert base['reason'].startswith('latest_annual_missing') and out==base


@pytest.mark.parametrize('change',['modified','missing','escaped','base_policy'])
def test_frozen_proof_must_be_complete_and_unchanged(fixture,change):
    output,binding,_,_,_=fixture;binding=deepcopy(binding);base=BASE_SHA
    if change=='modified':(output/'reviewed_inputs/original.htm').write_text('changed')
    elif change=='missing':binding['artifacts'].pop()
    elif change=='escaped':binding['artifacts'][0]['file']='../original.htm'
    else:base='0'*64
    with pytest.raises(ValueError):resolver.load(output,binding,base)


def envelope(fixture):
    _,binding,package,_,_=fixture
    manifest={'reviewed_amendments':binding,'generated_at_utc':ASOF.isoformat()}
    result={'reviewed_amendments':binding,'input_policy_revision':package['policy']['revision_id'],
            'policy_sha256':BASE_SHA,'computed_at_utc':ASOF.isoformat(),
            'members':{'SYN':{'cik':'0000000001','fundamental':calculate(fixture)[1]}}}
    return result,manifest


def test_paper_reader_accepts_bound_proofs_and_legacy_unresolved_inputs(fixture):
    result,manifest=envelope(fixture)
    verify_us_resolution(fixture[0],result,manifest)
    verify_us_resolution(fixture[0],{'members':{'SYN':{'fundamental':{'status':'UNKNOWN'}}}}, {})


@pytest.mark.parametrize('change',['modified_proof','changed_value','future_policy','missing_binding','escape'])
def test_paper_reader_blocks_changed_or_unavailable_resolution(fixture,change):
    result,manifest=deepcopy(envelope(fixture))
    if change=='modified_proof':(fixture[0]/'reviewed_inputs/review.json').write_text('{}')
    elif change=='changed_value':result['members']['SYN']['fundamental']['facts_usd']['cfo']='999'
    elif change=='future_policy':manifest['generated_at_utc']='2026-11-04T16:00:00Z'
    elif change=='missing_binding':manifest.pop('reviewed_amendments')
    else:
        result['reviewed_amendments']['artifacts'][0]['file']='../original.htm'
    with pytest.raises(ValueError):verify_us_resolution(fixture[0],result,manifest)
