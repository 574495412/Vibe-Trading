import hashlib

import pandas as pd
import pytest

from backtest.loaders.issuer_policy_news import (
    DOCUMENT_FIELDS, RELATION_FIELDS, issuer_policy_news_at,
)


BODY = b'<html><h1>ACME CORPORATION</h1><p>New licensing requirements cover the ACME X1 product.</p><p>No material near-term financial impact is anticipated.</p></html>'
SHA = hashlib.sha256(BODY).hexdigest()


def documents(**changes):
    row = dict(event_id='license', version_id='v1', symbol='ACME.US',
               issuer_id='cik:0000000001', published_at='2023-10-17T21:27:14Z',
               available_at='2023-10-17T22:27:14Z',
               source_url='https://example.org/original.htm', content_sha256=SHA)
    row.update(changes)
    return pd.DataFrame([row], columns=DOCUMENT_FIELDS)


def relations(**changes):
    row = dict(link_id='license-acme-v1', event_id='license', version_id='v1',
               symbol='ACME.US', issuer_id='cik:0000000001',
               known_at='2023-10-17T22:27:14Z', relation='named_affected_product',
               identity_evidence='ACME CORPORATION',
               relation_evidence='New licensing requirements cover the ACME X1 product.',
               review_method='source-explicit review v1; no price or sentiment input')
    row.update(changes)
    return pd.DataFrame([row], columns=RELATION_FIELDS)


def read(docs=None, links=None, **kwargs):
    return issuer_policy_news_at(
        documents() if docs is None else docs,
        relations() if links is None else links,
        kwargs.pop('source_bodies', {SHA: BODY}),
        symbol=kwargs.pop('symbol', 'ACME.US'),
        as_of=kwargs.pop('as_of', '2023-10-18T20:00:00Z'), **kwargs)


def test_after_close_disclosure_not_available_same_close_no_direction_assigned():
    assert read(as_of='2023-10-17T20:00:00Z').empty
    result = read()
    assert result.association_admitted.tolist() == [True]
    assert not {'score', 'sentiment', 'event_score'} & set(result)
    assert not any(result.attrs[k] for k in ['coverage_complete', 'sentiment_assigned',
                                            'historical_first_seen_certified',
                                            'semantic_inference_certified'])


def test_processing_lag_and_annotation_lag_are_both_respected():
    assert read(as_of='2023-10-17T22:00:00Z').empty
    links = relations(known_at='2023-10-19T12:00:00Z')
    before = read(links=links)
    assert not before.association_admitted.any()
    assert before.reason.tolist() == ['unreviewed_current_version']
    assert read(links=links, as_of='2023-10-19T20:00:00Z').association_admitted.all()


@pytest.mark.parametrize('relation', ['mention_only', 'unknown'])
def test_mentions_and_unknown_are_not_affected_company_signals(relation):
    result = read(links=relations(relation=relation))
    assert result.reason.tolist() == ['relationship_unresolved']
    assert not result.association_admitted.any()


def test_no_company_spillover_or_empty_corpus_zero_inference():
    other = read(symbol='OTHER.US')
    assert other.empty and not other.attrs['coverage_complete']
    assert read(links=pd.DataFrame(columns=RELATION_FIELDS)).reason.tolist() == ['unreviewed_current_version']


def test_source_bytes_and_exact_evidence_are_required():
    with pytest.raises(ValueError, match='source bytes'):
        read(source_bodies={SHA: BODY + b'changed'})
    with pytest.raises(ValueError, match='Exact visible'):
        read(links=relations(relation_evidence='The whole technology sector will underperform.'))
    with pytest.raises(ValueError, match='Exact visible'):
        read(links=relations(identity_evidence='OTHER CORPORATION'))


def test_hidden_script_cannot_supply_evidence():
    body = BODY + b'<script>The policy benefits all peers.</script><ix:hidden>Secret evidence</ix:hidden>'
    sha = hashlib.sha256(body).hexdigest()
    with pytest.raises(ValueError, match='Exact visible'):
        read(docs=documents(content_sha256=sha),
             links=relations(relation_evidence='The policy benefits all peers.'),
             source_bodies={sha: body})
    with pytest.raises(ValueError, match='Exact visible'):
        read(docs=documents(content_sha256=sha),
             links=relations(relation_evidence='Secret evidence'), source_bodies={sha: body})


@pytest.mark.parametrize('attribute', ['hidden', 'aria-hidden="true"', 'style="display: none"'])
def test_hidden_html_nodes_cannot_supply_evidence(attribute):
    body = BODY + f'<div {attribute}><span>Unsupported hidden assertion</span></div>'.encode()
    sha = hashlib.sha256(body).hexdigest()
    with pytest.raises(ValueError, match='Exact visible'):
        read(docs=documents(content_sha256=sha),
             links=relations(relation_evidence='Unsupported hidden assertion'),
             source_bodies={sha: body})


def test_future_new_document_and_annotation_do_not_change_prefix():
    future = documents(event_id='future', published_at='2023-10-20T10:00:00Z',
                       available_at='2023-10-20T11:00:00Z')
    future_link = relations(link_id='future-review', known_at='2023-10-20T11:00:00Z',
                            relation='unknown')
    actual = read(docs=pd.concat([documents(), future]),
                  links=pd.concat([relations(), future_link]))
    pd.testing.assert_frame_equal(actual, read(), check_exact=True)


def test_latest_unreviewed_revision_cannot_inherit_old_relation():
    revision = documents(version_id='v2', available_at='2023-10-19T12:00:00Z')
    docs = pd.concat([documents(), revision])
    pd.testing.assert_frame_equal(read(docs=docs), read(), check_exact=True)
    after = read(docs=docs, as_of='2023-10-19T20:00:00Z')
    assert after.version_id.tolist() == ['v2']
    assert after.reason.tolist() == ['unreviewed_current_version']
    assert not after.association_admitted.any()


def test_latest_known_annotation_can_withdraw_a_relation():
    withdrawn = relations(link_id='withdrawn', relation='unknown',
                           known_at='2023-10-19T12:00:00Z')
    links = pd.concat([relations(), withdrawn])
    pd.testing.assert_frame_equal(read(links=links), read(), check_exact=True)
    assert not read(links=links, as_of='2023-10-19T20:00:00Z').association_admitted.any()


def test_duplicate_does_not_multiply_and_conflicting_versions_reject():
    pd.testing.assert_frame_equal(read(docs=pd.concat([documents(), documents()]),
                                     links=pd.concat([relations(), relations()])), read())
    with pytest.raises(ValueError, match='Conflicting'):
        read(links=pd.concat([relations(), relations(relation='unknown')]))
    with pytest.raises(ValueError, match='Conflicting'):
        read(docs=pd.concat([documents(), documents(source_url='https://other.org/x')]))


@pytest.mark.parametrize('changes', [{'symbol': 'OTHER.US'}, {'issuer_id': 'cik:0000000002'}])
def test_relation_cannot_change_source_issuer(changes):
    with pytest.raises(ValueError, match='issuer identity'):
        read(links=relations(**changes))


def test_naive_and_impossible_clocks_reject():
    with pytest.raises(ValueError, match='timezone'):
        read(as_of='2023-10-18T20:00:00')
    with pytest.raises(ValueError, match='precede document'):
        read(links=relations(known_at='2023-10-17T21:27:14Z'))
    with pytest.raises(ValueError, match='precede publication'):
        read(docs=documents(available_at='2023-10-17T20:00:00Z'))


def test_unknown_document_and_event_identity_changes_reject():
    with pytest.raises(ValueError, match='exact document version'):
        read(links=relations(version_id='missing'))
    revision = documents(version_id='v2', issuer_id='cik:0000000002',
                         available_at='2023-10-19T12:00:00Z')
    with pytest.raises(ValueError, match='cannot change issuer'):
        read(docs=pd.concat([documents(), revision]))


def test_expired_evidence_does_not_become_zero_news_or_reappear():
    result = read(as_of='2023-11-30T21:00:00Z')
    assert result.empty and not result.attrs['coverage_complete']
