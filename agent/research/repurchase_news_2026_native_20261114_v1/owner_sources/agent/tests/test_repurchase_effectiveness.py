import hashlib
import pandas as pd
import pytest
from backtest.loaders.issuer_repurchase_news import issuer_repurchase_news_at


def fixture():
    evidence="On January 3, 2022, the Company's Board authorized an additional repurchase of common stock."
    body=('<html><h1>ACME CORPORATION</h1><p>'+evidence+'</p></html>').encode();digest=hashlib.sha256(body).hexdigest()
    d=pd.DataFrame([dict(event_id='acme-report',version_id='v1',symbol='ACME.US',issuer_id='cik:1',published_at='2022-01-04T15:00:00Z',available_at='2022-01-04T16:00:00Z',source_url='https://example.org/a.htm',content_sha256=digest)])
    r=pd.DataFrame([dict(link_id='r1',event_id='acme-report',version_id='v1',symbol='ACME.US',issuer_id='cik:1',known_at='2022-01-06T16:00:00Z',relation='direct_business_subject',identity_evidence='ACME CORPORATION',relation_evidence=evidence,review_method='Exact-source technical fixture')])
    t=pd.DataFrame([dict(link_id='r1',terms_known_at='2022-01-06T16:00:00Z',authorization_state='current_authorization_disclosure',program_change='additional',instrument_scope='common_equity',authorization_date='2022-01-03',authorization_date_text='January 3, 2022',effective_date=None,effective_date_text=None,terms_evidence=evidence,completion_status='not_certified')])
    return d,r,t,{digest:body}


def query(values=None,as_of='2022-01-07T16:00:00Z'):
    return issuer_repurchase_news_at(*(fixture()if values is None else values),symbol='ACME.US',as_of=as_of)


def evidence_fixture(text,scope='common_equity',state='current_authorization_disclosure',change='additional'):
    values=list(fixture());body=('<html><h1>ACME CORPORATION</h1><p>'+text+'</p></html>').encode();digest=hashlib.sha256(body).hexdigest()
    values[0]['content_sha256']=digest;values[1]['relation_evidence']=text;values[2]['terms_evidence']=text
    values[2]['instrument_scope']=scope;values[2]['authorization_state']=state;values[2]['program_change']=change
    values[2]['authorization_date']=None;values[2]['authorization_date_text']=None
    values[3]={digest:body};return values


def test_capacity_increase_direct_clause_without_borrowed_dividend_approval():
    text='The Board increased capacity under the issuer share repurchase program to $5 billion.'
    values=evidence_fixture(text,scope='issuer_share_program_unspecified',change='increase')
    row=query(values).iloc[0]
    assert row.is_current_authorization_disclosure and row.authorization_date is None
    assert row.instrument_scope=='issuer_share_program_unspecified'


def test_ordinary_equity_mandate_keeps_unknown_program_status():
    values=evidence_fixture('Shareholders approved authority for the Board to repurchase ordinary shares.',scope='ordinary_equity',state='unresolved',change='unspecified')
    row=query(values).iloc[0]
    assert row.instrument_scope=='ordinary_equity'and row.is_current_authorization_disclosure is None


def test_other_entity_rights_never_promote_to_issuer_own_share_program():
    values=evidence_fixture('ACME reported a condition under which EXTERNAL may repurchase interests in EXTERNAL.',scope='other_entity_or_instrument',state='unresolved',change='unspecified')
    assert query(values).is_current_authorization_disclosure.iloc[0]is None
    values[2]['authorization_state']='current_authorization_disclosure'
    with pytest.raises(ValueError,match='Other-entity'):query(values)


def test_mixed_immediate_conditional_terms_do_not_claim_full_execution():
    text='The Board authorized repurchases of common stock. Only $500 million is effective immediately;the remaining $3 billion requires closing and cash receipt.'
    values=evidence_fixture(text)
    values[2]['effectiveness_status']='mixed_immediate_and_conditional'
    values[2]['effectiveness_evidence']='Only $500 million is effective immediately;the remaining $3 billion requires closing and cash receipt.'
    row=query(values).iloc[0]
    assert row.repurchase_terms_known and row.effectiveness_status=='mixed_immediate_and_conditional'
    assert row.completion_status=='not_certified'and 'executed_amount'not in row
    values[2]['terms_known_at']='2022-01-08T16:00:00Z'
    before=query(values).iloc[0]
    assert not before.repurchase_terms_known and before.effectiveness_status is None and before.effectiveness_evidence is None


@pytest.mark.parametrize('status',['deferred_or_contingent','disclosed_after_close','disclosed_immediate'])
def test_qualified_effectiveness_source_fields_are_explicit(status):
    values=evidence_fixture('The Board authorized repurchases of common stock subject to the stated timing.')
    values[2]['effectiveness_status']=status;values[2]['effectiveness_evidence']='subject to the stated timing.'
    assert query(values).effectiveness_status.iloc[0]==status
    values[2]['effectiveness_evidence']='unseen immediate cash'
    with pytest.raises(ValueError,match='effectiveness evidence'):query(values)


def test_old_terms_schema_keeps_old_output_columns_and_absent_optional_is_unknown():
    out=query()
    assert not {'effectiveness_status','effectiveness_evidence'}&set(out)
    values=list(fixture());values[2]['effectiveness_status']='not_classified';values[2]['effectiveness_evidence']=None
    extra=query(values)
    pd.testing.assert_frame_equal(out,extra[out.columns],check_exact=True)
    assert extra.effectiveness_status.iloc[0]=='not_classified'


def test_partial_or_fabricated_optional_terms_schema_rejects():
    values=list(fixture());values[2]['effectiveness_status']='disclosed_immediate'
    with pytest.raises(ValueError,match='schema'):query(values)
    values[2]['effectiveness_evidence']='not in source'
    with pytest.raises(ValueError,match='effectiveness evidence'):query(values)


@pytest.mark.parametrize('text',[
    'The Board approved a one-year extension to the existing share repurchase program.',
    'The Board approved the current share repurchase program being extended through next year.',
])
def test_existing_program_term_extension_is_not_new_capacity_or_execution(text):
    values=evidence_fixture(text,scope='issuer_share_program_unspecified',change='extension')
    row=query(values).iloc[0]
    assert row.program_change=='extension'and row.is_current_authorization_disclosure
    assert row.authorization_date is None and row.effective_date is None
    assert row.completion_status=='not_certified'
    assert not query(values,as_of='2022-01-05T16:00:00Z').repurchase_terms_known.any()


@pytest.mark.parametrize('text',[
    'The Board approved a new share repurchase program.',
    'The Board approved an extension to the share repurchase program.',
])
def test_extension_requires_both_existing_program_and_explicit_extension(text):
    values=evidence_fixture(text,scope='issuer_share_program_unspecified',change='extension')
    with pytest.raises(ValueError,match='Extension requires'):query(values)


def test_unresolved_mandate_cannot_be_promoted_to_confirmed_extension():
    values=evidence_fixture('Shareholders approved an extension of the existing share repurchase mandate.',scope='issuer_share_program_unspecified',state='unresolved',change='extension')
    with pytest.raises(ValueError,match='Extension requires'):query(values)


def test_extension_with_remaining_balance_uses_narrow_terms_not_report_header():
    text='The Company announced the Board approved the extension of the common stock repurchase program, of which $224.9 million remains available, through next year.'
    values=evidence_fixture(text,change='extension')
    row=query(values).iloc[0]
    assert row.program_change=='extension'and row.is_current_authorization_disclosure
    assert row.authorization_date is None and row.effective_date is None
    assert row.completion_status=='not_certified'


def test_outer_relation_cannot_supply_missing_existing_program_terms_cue():
    text='This Current Report concerns an extension. The Board approved an extension of a common stock repurchase program.'
    values=evidence_fixture(text,change='extension')
    values[2]['terms_evidence']='The Board approved an extension of a common stock repurchase program.'
    with pytest.raises(ValueError,match='Extension requires'):query(values)


def test_combined_increase_and_extension_preserves_both_source_terms():
    values=evidence_fixture('The Board approved an increase to the existing common stock repurchase program and an extension of its duration.',change='increase_and_extension')
    row=query(values).iloc[0]
    assert row.program_change=='increase_and_extension'and row.is_current_authorization_disclosure
    assert row.completion_status=='not_certified'and row.authorization_date is None


@pytest.mark.parametrize('text',[
    'The Board approved an extension of the existing common stock repurchase program.',
    'The Board approved an increase to the existing common stock repurchase program.',
    'The Board approved an increase and extension of a common stock repurchase program.',
])
def test_combined_terms_reject_missing_component_or_existing_program(text):
    values=evidence_fixture(text,change='increase_and_extension')
    with pytest.raises(ValueError,match='Extension requires|requires both terms'):query(values)


def test_replacement_with_carryover_does_not_cancel_unspent_prior_authority():
    text='The Board approved a common stock repurchase plan that replaces previous authorizations, except that officers may continue unused prior authorizations.'
    row=query(evidence_fixture(text,change='replacement_with_carryover')).iloc[0]
    assert row.program_change=='replacement_with_carryover'and row.is_current_authorization_disclosure
    assert row.completion_status=='not_certified'and 'carried_amount'not in row


@pytest.mark.parametrize('text,state',[
    ('The Board approved a common stock repurchase plan that replaces previous authorizations.','current_authorization_disclosure'),
    ('The Board approved a common stock repurchase plan that replaces previous authorizations, except that they terminate.','current_authorization_disclosure'),
    ('The Board approved a common stock repurchase plan that replaces previous authorizations, except that officers may continue unused prior authorizations.','unresolved'),
])
def test_carryover_requires_current_disclosure_and_explicit_exception(text,state):
    values=evidence_fixture(text,change='replacement_with_carryover',state=state)
    with pytest.raises(ValueError,match='Carryover replacement'):query(values)
