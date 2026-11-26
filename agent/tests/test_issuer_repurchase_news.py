import hashlib
import pandas as pd
import pytest
from backtest.loaders.issuer_repurchase_news import issuer_repurchase_news_at,TERMS_FIELDS

EVIDENCE="On January 3, 2022, the Company's Board authorized an additional repurchase of common stock."
BODY=('<html><h1>ACME CORPORATION</h1><p>'+EVIDENCE+'</p></html>').encode()
SHA=hashlib.sha256(BODY).hexdigest()

def fixture():
    documents=pd.DataFrame([dict(event_id='acme-report',version_id='v1',symbol='ACME.US',issuer_id='cik:1',
        published_at='2022-01-04T15:00:00Z',available_at='2022-01-04T16:00:00Z',source_url='https://example.org/a.htm',content_sha256=SHA)])
    relations=pd.DataFrame([dict(link_id='r1',event_id='acme-report',version_id='v1',symbol='ACME.US',issuer_id='cik:1',
        known_at='2022-01-06T16:00:00Z',relation='direct_business_subject',identity_evidence='ACME CORPORATION',
        relation_evidence=EVIDENCE,review_method='Exact original review;no price labels')])
    terms=pd.DataFrame([dict(link_id='r1',terms_known_at='2022-01-06T16:00:00Z',authorization_state='current_authorization_disclosure',
        program_change='additional',instrument_scope='common_equity',authorization_date='2022-01-03',authorization_date_text='January 3, 2022',
        effective_date=None,effective_date_text=None,terms_evidence=EVIDENCE,completion_status='not_certified')],columns=TERMS_FIELDS)
    return documents,relations,terms,{SHA:BODY}

def query(values=None,as_of='2022-01-07T16:00:00Z',symbol='ACME.US'):
    return issuer_repurchase_news_at(*(fixture()if values is None else values),symbol=symbol,as_of=as_of)

def test_reviewed_authorization_is_not_completed_buyback_or_cash():
    row=query().iloc[0]
    assert row.repurchase_terms_known and row.is_current_authorization_disclosure
    assert row.authorization_date=='2022-01-03'and row.effective_date is None
    assert row.completion_status=='not_certified'
    assert not {'amount','executed_amount','score','cash','shares_purchased'}&set(query())
    for flag in ['completed_repurchases_certified','security_class_purchase_certified','coverage_complete','sentiment_assigned']:
        assert not query().attrs[flag]

def test_annotation_and_terms_clocks_both_required():
    before=query(as_of='2022-01-05T16:00:00Z').iloc[0]
    assert not before.repurchase_terms_known and before.is_current_authorization_disclosure is None
    values=list(fixture());values[2]['terms_known_at']='2022-01-08T16:00:00Z'
    assert not query(values).repurchase_terms_known.any()
    assert query(values,as_of='2022-01-08T16:00:00Z').repurchase_terms_known.all()

def test_historical_execution_update_not_new_authorization_or_execution_certification():
    values=list(fixture());values[2]['authorization_state']='historical_authorization_execution';values[2]['program_change']='not_current'
    row=query(values).iloc[0]
    assert row.repurchase_terms_known and not row.is_current_authorization_disclosure
    assert row.completion_status=='not_certified'

def test_dates_can_stay_unknown_without_inventing_approval_on_publication_day():
    values=list(fixture());values[2]['authorization_date']=None;values[2]['authorization_date_text']=None
    row=query(values).iloc[0]
    assert row.repurchase_terms_known and row.authorization_date is None

def test_unreviewed_document_revision_invalidates_prior_terms_and_prefix_unchanged():
    values=list(fixture());revision=values[0].copy();revision['version_id']='v2';revision['available_at']='2022-01-08T16:00:00Z'
    values[0]=pd.concat([values[0],revision],ignore_index=True)
    pd.testing.assert_frame_equal(query(values),query(),check_exact=True)
    row=query(values,as_of='2022-01-09T16:00:00Z').iloc[0]
    assert row.version_id=='v2'and not row.repurchase_terms_known and row.is_current_authorization_disclosure is None

def test_missing_terms_and_other_issuer_are_unknown_not_zero_news():
    values=list(fixture());values[2]=pd.DataFrame(columns=TERMS_FIELDS)
    assert query(values).is_current_authorization_disclosure.iloc[0]is None
    other=query(symbol='OTHER.US');assert other.empty and not other.attrs['coverage_complete']

@pytest.mark.parametrize('change',['date_without_quote','wrong_date_text','future_approval','false_evidence','execution_true','bad_scope','unknown_link','terms_before_review','extra_cash','duplicate','bad_change'])
def test_unbacked_dates_fields_and_conflicting_reviews_reject(change):
    values=list(fixture());terms=values[2]
    if change=='date_without_quote':terms['authorization_date_text']=None
    elif change=='wrong_date_text':terms['authorization_date']='2022-01-02'
    elif change=='future_approval':values[0]['published_at']='2022-01-01T15:00:00Z';values[0]['available_at']='2022-01-01T16:00:00Z'
    elif change=='false_evidence':terms['terms_evidence']='The issuer executed a completed buyback.'
    elif change=='execution_true':terms['completion_status']='completed'
    elif change=='bad_scope':terms['instrument_scope']='ordinary_equity_and_CDI'
    elif change=='unknown_link':terms['link_id']='other-review'
    elif change=='terms_before_review':terms['terms_known_at']='2022-01-05T16:00:00Z'
    elif change=='extra_cash':terms['executed_amount']=100
    elif change=='bad_change':terms['program_change']='not_current'
    else:values[2]=pd.concat([terms,terms.assign(program_change='new')],ignore_index=True)
    with pytest.raises(ValueError):query(values)

def test_source_bytes_binding_and_unknown_review_do_not_bypass_parent_owner():
    values=list(fixture());values[3]={SHA:BODY+b'changed'}
    with pytest.raises(ValueError):query(values)
    values=list(fixture());values[1]['relation']='unknown'
    with pytest.raises(ValueError):query(values)

def test_exact_duplicates_do_not_double_events_or_mutate_inputs():
    values=list(fixture());before=[x.copy(deep=True)for x in values[:3]]
    values[2]=pd.concat([values[2],values[2]],ignore_index=True)
    result=query(values);assert len(result)==1
    for x,y in zip(values[:2],before[:2]):pd.testing.assert_frame_equal(x,y,check_exact=True)
