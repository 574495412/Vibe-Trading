import hashlib

import pandas as pd
import pytest

from backtest.loaders.issuer_event_news import issuer_event_news_at, EVENT_DOMAINS
from backtest.loaders.issuer_policy_news import issuer_policy_news_at, RELATIONS, RELATION_FIELDS


BODY=b'<html><h1>ACME CORPORATION</h1><p>ACME revised its own rate outlook.</p></html>'
SHA=hashlib.sha256(BODY).hexdigest()


def docs(**kw):
    return pd.DataFrame([dict(event_id='report',version_id='v1',symbol='ACME.US',issuer_id='cik:1',
        published_at='2022-03-31T20:30:00Z',available_at='2022-03-31T21:30:00Z',
        source_url='https://example.org/original.htm',content_sha256=SHA,**kw)])


def links(**kw):
    row=dict(link_id='review',event_id='report',version_id='v1',symbol='ACME.US',issuer_id='cik:1',
        known_at='2022-03-31T21:30:00Z',relation='corporate_macro_outlook',identity_evidence='ACME CORPORATION',
        relation_evidence='ACME revised its own rate outlook.',review_method='Source-explicit retrospective review')
    row.update(kw);return pd.DataFrame([row])


def read(d=None,r=None,*,clock='2022-04-01T20:00:00Z',bodies=None,symbol='ACME.US'):
    return issuer_event_news_at(docs() if d is None else d,links() if r is None else r,
        {SHA:BODY} if bodies is None else bodies,symbol=symbol,as_of=clock)


@pytest.mark.parametrize('relation,domain',EVENT_DOMAINS.items())
def test_typed_admission_preserves_domain_without_sentiment_or_policy_actual_claim(relation,domain):
    out=read(r=links(relation=relation))
    assert out.event_association_admitted.tolist()==[True]
    assert out.relation.tolist()==[relation] and out.event_domain.tolist()==[domain]
    assert not {'association_admitted','score','sentiment','surprise'}&set(out)
    assert not any(out.attrs[x] for x in ['corporate_forecasts_are_policy_actuals','coverage_complete','historical_first_seen_certified','semantic_inference_certified'])


def test_new_types_do_not_change_original_policy_contract_or_mutate_inputs():
    d=docs();r=links();before=r.copy(deep=True);old_types=set(RELATIONS)
    read(d,r);pd.testing.assert_frame_equal(r,before,check_exact=True)
    assert RELATIONS==old_types
    with pytest.raises(ValueError,match='supported relation'):
        issuer_policy_news_at(d,r,{SHA:BODY},symbol='ACME.US',as_of='2022-04-01T20:00:00Z')


def test_source_and_annotation_clocks_and_future_revision_prefix():
    assert read(clock='2022-03-31T20:00:00Z').empty
    assert read(clock='2022-03-31T21:30:00Z').event_association_admitted.all()
    delayed=links(known_at='2022-04-02T00:00:00Z')
    assert not read(r=delayed).event_association_admitted.any()
    revision=docs();revision['version_id']='v2';revision['available_at']='2022-04-02T01:00:00Z'
    pd.testing.assert_frame_equal(read(d=pd.concat([docs(),revision])),read(),check_exact=True)
    out=read(d=pd.concat([docs(),revision]),clock='2022-04-02T20:00:00Z')
    assert out.version_id.tolist()==['v2'] and not out.event_association_admitted.any()


@pytest.mark.parametrize('relation',['mention_only','unknown'])
def test_unresolved_mentions_and_absence_are_not_zero_news_or_admitted_event(relation):
    assert not read(r=links(relation=relation)).event_association_admitted.any()
    assert read(symbol='OTHER.US').empty and not read(symbol='OTHER.US').attrs['coverage_complete']
    unreviewed=read(r=pd.DataFrame(columns=RELATION_FIELDS))
    assert not unreviewed.event_association_admitted.any()
    assert unreviewed.relation.iloc[0] is None


def test_type_mapping_cannot_hide_conflicting_annotation():
    for conflicting in [links(relation='direct_business_subject'),links(link_id='other',relation='direct_business_subject')]:
        with pytest.raises(ValueError,match='Conflicting'):
            read(r=pd.concat([links(),conflicting]))
    pd.testing.assert_frame_equal(read(r=pd.concat([links(),links()])),read(),check_exact=True)


def test_source_bytes_exact_identity_and_relation_still_required():
    with pytest.raises(ValueError,match='source bytes'):read(bodies={SHA:BODY+b'bad'})
    with pytest.raises(ValueError,match='Exact visible'):read(r=links(identity_evidence='OTHER CORPORATION'))
    with pytest.raises(ValueError,match='Exact visible'):read(r=links(relation_evidence='The Fed already changed policy.'))
    with pytest.raises(ValueError,match='issuer identity'):read(r=links(symbol='OTHER.US'))
    with pytest.raises(ValueError,match='Unsupported'):read(r=links(relation='unreviewed_global_spillover'))
