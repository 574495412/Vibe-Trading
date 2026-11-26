"""Scoped manual source reviews for an issuer-authorization notice stream.

Local input extension, not an automatic classifier, a complete news feed or
proof that no economic event occurred. The native versioned issuer reader owns
source bytes, issuer links and annotation clocks. Full visible-primary hashes
bind an explicit reviewer attestation; validation cannot prove its meaning.
"""
import hashlib
import pandas as pd

from backtest.loaders.historical_events import _utc
from backtest.loaders.issuer_policy_news import _text
from backtest.loaders.issuer_event_news import issuer_event_news_at

REVIEW_FIELDS = (
    'link_id', 'review_known_at', 'classification', 'review_topic',
    'scope', 'visible_text_sha256', 'scope_start', 'scope_end',
    'review_evidence', 'review_method',
)
CLASSIFICATIONS = {'no_current_authorization_notice_in_primary', 'unresolved'}
TOPICS = {'existing_program_execution_arrangement',
          'execution_arrangement_without_new_authorization_in_primary',
          'financing_or_security_terms', 'business_personnel_update',
          'distribution_disclosure', 'unresolved'}


def issuer_repurchase_source_reviews_at(documents, relations, reviews, source_bodies,
                                        *, symbol, as_of, lookback_days=30):
    """Read explicit full-primary reviews after all actual availability clocks.

    This excludes only a new authorization notification in the reviewed primary
    bytes. It never certifies executed purchases, unchanged risk, the contents
    of linked exhibits or the absence of other company news. A future review or
    a newer unreviewed document cannot clear historical uncertainty.
    """
    cutoff = _utc([as_of], 'decision')[0]
    if not isinstance(reviews, pd.DataFrame) or set(reviews.columns) != set(REVIEW_FIELDS):
        raise ValueError('Exact scoped source-review schema required')
    table = reviews.drop_duplicates().copy()
    if table.link_id.duplicated().any() or not table.link_id.map(lambda s: isinstance(s, str) and bool(s)).all():
        raise ValueError('One immutable source review per link required')
    table['review_known_at'] = _utc(table.review_known_at, 'source review availability')
    if (not table.classification.isin(CLASSIFICATIONS).all()
            or not table.review_topic.isin(TOPICS).all()
            or not table.scope.eq('full_visible_primary_only').all()
            or not table.review_method.eq('manual_full_primary_review').all()):
        raise ValueError('Explicit scoped primary review classification required')
    result = issuer_event_news_at(documents, relations, source_bodies,
                                 symbol=symbol, as_of=cutoff, lookback_days=lookback_days)
    links = relations.drop_duplicates().set_index('link_id')
    docs = documents.drop_duplicates().set_index(['event_id', 'version_id'])
    for row in table.itertuples(index=False):
        if row.link_id not in links.index:
            raise ValueError('Source review requires an existing issuer link')
        link = links.loc[row.link_id]
        if link.relation != 'direct_business_subject':
            raise ValueError('Source review requires exact direct issuer evidence')
        if row.review_known_at < _utc([link.known_at], 'relation review availability')[0]:
            raise ValueError('Source review cannot precede its relation review')
        doc = docs.loc[(link.event_id, link.version_id)]
        text = _text(source_bodies[doc.content_sha256])
        if (isinstance(row.scope_start, bool) or isinstance(row.scope_end, bool)
                or not isinstance(row.scope_start, int) or not isinstance(row.scope_end, int)
                or row.scope_start != 0 or row.scope_end != len(text)
                or row.visible_text_sha256 != hashlib.sha256(text.encode()).hexdigest()):
            raise ValueError('Exact full visible-primary scope and hash required')
        if (' '.join(link.relation_evidence.split()) != text
                or not isinstance(row.review_evidence, str) or not row.review_evidence
                or row.review_evidence not in text):
            raise ValueError('Full-primary reviewer scope and exact observed evidence required')
        if ((row.classification == 'unresolved') != (row.review_topic == 'unresolved')):
            raise ValueError('Unresolved classification and topic must agree')
    lookup = table.set_index('link_id')
    output = []
    for row in result.to_dict('records'):
        row.update(source_review_known=False, review_excludes_current_notice=False,
                   source_review_available_at=pd.NaT, source_review_topic=None,
                   review_scope='full_visible_primary_only')
        key = row['link_id']
        if row['event_association_admitted'] and key in lookup.index:
            review = lookup.loc[key]
            if review.review_known_at <= cutoff:
                row.update(source_review_known=True,
                           review_excludes_current_notice=(review.classification == 'no_current_authorization_notice_in_primary'),
                           source_review_available_at=review.review_known_at,
                           source_review_topic=review.review_topic)
        output.append(row)
    enriched = ['source_review_known', 'review_excludes_current_notice',
                'source_review_available_at', 'source_review_topic', 'review_scope']
    frame = pd.DataFrame(output, columns=list(result.columns)+enriched)
    frame.attrs.update(result.attrs, semantic_inference_certified=False,
                       no_other_company_news_certified=False,
                       linked_exhibits_reviewed=False, actual_repurchases_certified=False)
    return frame
