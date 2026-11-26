import hashlib
import pandas as pd
import pytest
from backtest.loaders.issuer_policy_news import _text
from backtest.loaders.issuer_repurchase_source_reviews import (
    issuer_repurchase_source_reviews_at, REVIEW_FIELDS,
)
from backtest.loaders.repurchase_calendar import repurchase_notice_calendar
from .test_repurchase_calendar import fixture as notice_fixture


def fixture():
    body = b'<html><h1>ACME</h1><p>The issuer announced the pricing of senior notes.</p></html>'
    digest = hashlib.sha256(body).hexdigest()
    text = _text(body)
    document = dict(event_id='1__a2__ACME.US', version_id='v1', symbol='ACME.US',
                    issuer_id='cik:1', published_at='2024-03-11T15:00:00Z',
                    available_at='2024-03-11T16:00:00Z',
                    source_url='https://example.org/notes', content_sha256=digest)
    relation = dict(link_id='R2', event_id=document['event_id'], version_id='v1',
                    symbol='ACME.US', issuer_id='cik:1', known_at='2026-11-14T16:00:00Z',
                    relation='direct_business_subject', identity_evidence='ACME',
                    relation_evidence=text, review_method='manual_full_primary_review')
    review = dict(link_id='R2', review_known_at='2026-11-14T16:00:01Z',
                  classification='no_current_authorization_notice_in_primary',
                  review_topic='financing_or_security_terms', scope='full_visible_primary_only',
                  visible_text_sha256=hashlib.sha256(text.encode()).hexdigest(),
                  scope_start=0, scope_end=len(text),
                  review_evidence='The issuer announced the pricing of senior notes.',
                  review_method='manual_full_primary_review')
    return pd.DataFrame([document]), pd.DataFrame([relation]), pd.DataFrame([review]), {digest: body}


def query(values=None, as_of='2026-11-14T16:00:02Z'):
    return issuer_repurchase_source_reviews_at(*(fixture() if values is None else values),
                symbol='ACME.US', as_of=as_of, lookback_days=2200)


def test_review_does_not_backdate_or_certify_absence_of_other_news():
    before = query(as_of='2024-03-12T20:00:00Z').iloc[0]
    assert not before.source_review_known and not before.review_excludes_current_notice
    assert not query(as_of='2026-11-14T16:00:00Z').source_review_known.any()
    after = query()
    assert after.source_review_known.all() and after.review_excludes_current_notice.all()
    for flag in ['semantic_inference_certified', 'no_other_company_news_certified',
                 'linked_exhibits_reviewed', 'actual_repurchases_certified']:
        assert not after.attrs[flag]


@pytest.mark.parametrize('key,value', [
    ('scope_start', 1), ('scope_end', 4), ('visible_text_sha256', '0'*64),
    ('review_evidence', 'No event has ever happened.'),
    ('scope', 'all_company_news'), ('classification', 'no_news'),
    ('review_topic', 'unresolved'), ('review_method', 'automatic'),
    ('review_known_at', '2026-11-14T15:59:59Z'), ('link_id', 'missing'),
])
def test_false_scope_clocks_and_evidence_reject(key, value):
    values = list(fixture()); values[2][key] = value
    with pytest.raises(ValueError): query(values)


def test_full_relation_scope_and_direct_issuer_cannot_be_borrowed():
    values = list(fixture()); values[1]['relation_evidence'] = 'The issuer announced the pricing of senior notes.'
    with pytest.raises(ValueError): query(values)
    values = list(fixture()); values[1]['relation'] = 'mention_only'
    with pytest.raises(ValueError): query(values)
    values = list(fixture()); digest = next(iter(values[3])); values[3][digest] += b'changed'
    with pytest.raises(ValueError): query(values)


def test_conflicting_reviews_and_extra_execution_fields_reject():
    values = list(fixture()); values[2] = pd.concat([values[2], values[2].assign(review_topic='business_personnel_update')])
    with pytest.raises(ValueError): query(values)
    values = list(fixture()); values[2]['executed_cash'] = 500
    with pytest.raises(ValueError): query(values)


def test_unresolved_and_missing_review_cannot_clear_uncertainty():
    values = list(fixture()); values[2]['classification'] = 'unresolved'; values[2]['review_topic'] = 'unresolved'
    assert query(values).source_review_known.all() and not query(values).review_excludes_current_notice.any()
    values = list(fixture()); values[2] = pd.DataFrame(columns=REVIEW_FIELDS)
    assert not query(values).source_review_known.any()


def test_new_unreviewed_version_invalidates_review_and_future_prefix_is_exact():
    values = list(fixture()); later = values[0].copy(); later['version_id'] = 'v2'; later['available_at'] = '2026-11-15T16:00:00Z'
    values[0] = pd.concat([values[0], later], ignore_index=True)
    pd.testing.assert_frame_equal(query(values), query(), check_exact=True)
    after = query(values, as_of='2026-11-16T16:00:00Z')
    assert after.version_id.iloc[0] == 'v2' and not after.review_excludes_current_notice.any()


def calendar_values():
    values = list(notice_fixture())
    documents, relations, reviews, bodies = fixture()
    values[3].update(bodies)
    values[4].append(dict(source_id='1__a2', symbols=['ACME.US'],
        published_at=documents.published_at.iloc[0], available_at=documents.available_at.iloc[0],
        status='primary_source_ready_for_semantic_review'))
    return values, dict(documents=documents, relations=relations, reviews=reviews)


def test_calendar_counterfactual_is_explicit_and_only_reviewed_source_is_removed():
    values, ledger = calendar_values()
    before = ledger['reviews'].copy(deep=True)
    actual = repurchase_notice_calendar(*values, source_review_ledger=ledger)
    assert actual['uncertainty']['2024-03-11']
    counter = repurchase_notice_calendar(*values, counterfactual_review_clock=True,
                                        source_review_ledger=ledger)
    default = repurchase_notice_calendar(*values, counterfactual_review_clock=True)
    assert counter['notices'] == default['notices']
    assert default['uncertainty']['2024-03-11'] and not counter['uncertainty']
    pd.testing.assert_frame_equal(ledger['reviews'], before)


def test_calendar_review_must_match_feed_clocks_and_cannot_contradict_positive():
    values, ledger = calendar_values()
    values[4][1]['available_at'] = '2024-03-11T17:00:00Z'
    with pytest.raises(ValueError, match='exact original source feed'):
        repurchase_notice_calendar(*values, counterfactual_review_clock=True, source_review_ledger=ledger)
    values = list(notice_fixture())
    d, r = values[:2]
    r = r.copy(); r['relation_evidence'] = _text(next(iter(values[3].values())))
    text = r.relation_evidence.iloc[0]
    review = fixture()[2].copy(); review['link_id'] = r.link_id.iloc[0]
    review['visible_text_sha256'] = hashlib.sha256(text.encode()).hexdigest()
    review['scope_end'] = len(text); review['review_evidence'] = text
    ledger = dict(documents=d, relations=r, reviews=review)
    with pytest.raises(ValueError, match='contradicts'):
        repurchase_notice_calendar(*values, counterfactual_review_clock=True, source_review_ledger=ledger)
