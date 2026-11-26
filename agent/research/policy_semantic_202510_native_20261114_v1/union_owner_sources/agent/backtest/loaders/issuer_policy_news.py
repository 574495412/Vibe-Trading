"""Source-backed issuer policy-news associations, without sentiment or returns.

Local native input extension. A reviewed assertion and an exact source excerpt
are evidence of a declared relationship, not automated semantic certification.
This sparse ledger never establishes complete company-news coverage.
"""
from __future__ import annotations

import hashlib
import re
from urllib.parse import urlsplit

from bs4 import BeautifulSoup
import pandas as pd

from backtest.loaders.historical_events import _utc


DOCUMENT_FIELDS = (
    'event_id', 'version_id', 'symbol', 'issuer_id', 'published_at',
    'available_at', 'source_url', 'content_sha256',
)
RELATION_FIELDS = (
    'link_id', 'event_id', 'version_id', 'symbol', 'issuer_id', 'known_at',
    'relation', 'identity_evidence', 'relation_evidence', 'review_method',
)
RELATIONS = {'direct_policy_subject', 'named_affected_product', 'mention_only', 'unknown'}
OUTPUT_FIELDS = DOCUMENT_FIELDS + (
    'link_id', 'relation', 'identity_evidence', 'relation_evidence',
    'review_method', 'relation_available_at', 'association_admitted', 'reason',
)


def _text(body: bytes) -> str:
    if not isinstance(body, bytes) or not body or len(body) > 2 * 1024 * 1024:
        raise ValueError('Complete nonempty HTML source <=2MiB required')
    soup = BeautifulSoup(body.decode('utf-8', errors='strict'), 'html.parser')
    for tag in soup.find_all():
        if tag.decomposed or tag.attrs is None:  # A parent already removed this child.
            continue
        style = re.sub(r'\s+', '', tag.get('style', '').lower())
        if (tag.name in {'script', 'style', 'noscript', 'ix:hidden', 'ix:header'}
                or tag.has_attr('hidden') or tag.get('aria-hidden', '').lower() == 'true'
                or 'display:none' in style or 'visibility:hidden' in style):
            tag.decompose()
    return ' '.join(soup.get_text(' ', strip=True).split())


def _nonempty(frame, fields):
    for field in fields:
        if not frame[field].map(lambda v: isinstance(v, str) and bool(v.strip())).all():
            raise ValueError(f'Nonempty {field} required')


def issuer_policy_news_at(documents, relations, source_bodies, *, symbol,
                          as_of, lookback_days=30):
    """Read known document/annotation versions at an explicit decision instant.

    Source bodies are keyed by their SHA256. Documents must be original issuer
    disclosures with a separately verified symbol/issuer binding. This function
    checks that binding agrees with annotations; it does not discover tickers.
    Callers use the actual venue decision close, then the native next-session
    execution lag. Relation ``known_at`` includes source-processing availability.
    A newer unreviewed document invalidates its predecessor's association.

    Returned rows contain no sentiment, score or inferred sector propagation.
    Coverage is always uncertified: missing rows must not become zero news.
    """
    cutoff = _utc([as_of], 'decision')[0]
    if (not isinstance(symbol, str) or not symbol.strip() or symbol == '*'
            or isinstance(lookback_days, bool) or not isinstance(lookback_days, int)
            or lookback_days < 1):
        raise ValueError('Company symbol and positive integer lookback required')
    if (not isinstance(documents, pd.DataFrame)
            or not set(DOCUMENT_FIELDS) <= set(documents)
            or not isinstance(relations, pd.DataFrame)
            or not set(RELATION_FIELDS) <= set(relations)
            or not isinstance(source_bodies, dict)):
        raise ValueError('Document, relation and source-body contracts required')
    docs = documents.loc[:, DOCUMENT_FIELDS].drop_duplicates().copy()
    links = relations.loc[:, RELATION_FIELDS].drop_duplicates().copy()
    _nonempty(docs, [f for f in DOCUMENT_FIELDS if f not in {'published_at', 'available_at'}])
    _nonempty(links, [f for f in RELATION_FIELDS if f != 'known_at'])
    for field in ['published_at', 'available_at']:
        docs[field] = _utc(docs[field], field)
    links['known_at'] = _utc(links['known_at'], 'relation availability')
    if (docs.available_at < docs.published_at).any():
        raise ValueError('Document availability cannot precede publication')
    if (docs.duplicated(['event_id', 'version_id']).any()
            or docs.duplicated(['event_id', 'available_at']).any()
            or links.link_id.duplicated().any()
            or links.duplicated(['event_id', 'version_id', 'known_at']).any()):
        raise ValueError('Conflicting document or annotation versions')
    if (docs.groupby('event_id')[['symbol', 'issuer_id']].nunique() > 1).any().any():
        raise ValueError('Event identity cannot change issuer')
    if not links.relation.isin(RELATIONS).all():
        raise ValueError('Explicit supported relation type required')
    sources = {}
    doc_lookup = {}
    for row in docs.itertuples(index=False):
        parsed = urlsplit(row.source_url)
        if (parsed.scheme != 'https' or not parsed.netloc or parsed.username
                or not re.fullmatch('[0-9a-f]{64}', row.content_sha256)):
            raise ValueError('HTTPS source URL and SHA256 required')
        body = source_bodies.get(row.content_sha256)
        if not isinstance(body, bytes) or hashlib.sha256(body).hexdigest() != row.content_sha256:
            raise ValueError('Missing or changed source bytes')
        if row.content_sha256 not in sources:
            sources[row.content_sha256] = _text(body)
        doc_lookup[row.event_id, row.version_id] = row
    for row in links.itertuples(index=False):
        document = doc_lookup.get((row.event_id, row.version_id))
        if document is None:
            raise ValueError('Annotation requires its exact document version')
        if (row.symbol, row.issuer_id) != (document.symbol, document.issuer_id):
            raise ValueError('Annotation issuer identity conflicts with document')
        if row.known_at < document.available_at:
            raise ValueError('Relation availability cannot precede document')
        text = sources[document.content_sha256]
        if any(' '.join(span.split()) not in text for span in
               [row.identity_evidence, row.relation_evidence]):
            raise ValueError('Exact visible identity and relation evidence required')
    # Source revisions are selected BEFORE annotation availability and lookback.
    # Otherwise a stale old version could reappear when the latest is unreviewed.
    selected = docs[(docs.symbol == symbol) & (docs.available_at <= cutoff)]
    selected = selected.sort_values('available_at').drop_duplicates('event_id', keep='last')
    selected = selected[selected.available_at >= cutoff - pd.Timedelta(days=lookback_days)]
    rows = []
    for document in selected.to_dict('records'):
        known = links[(links.event_id == document['event_id'])
                      & (links.version_id == document['version_id'])
                      & (links.known_at <= cutoff)].sort_values('known_at')
        row = {**document, 'link_id': None, 'relation': None,
               'identity_evidence': None, 'relation_evidence': None,
               'review_method': None, 'relation_available_at': pd.NaT,
               'association_admitted': False, 'reason': 'unreviewed_current_version'}
        if len(known):
            relation = known.iloc[-1]
            for field in ['link_id', 'relation', 'identity_evidence',
                          'relation_evidence', 'review_method']:
                row[field] = relation[field]
            row['relation_available_at'] = relation.known_at
            row['association_admitted'] = relation.relation in {
                'direct_policy_subject', 'named_affected_product'}
            row['reason'] = 'source_explicit_review' if row['association_admitted'] else 'relationship_unresolved'
        rows.append(row)
    result = pd.DataFrame(rows, columns=OUTPUT_FIELDS)
    result.attrs.update(coverage_complete=False, sentiment_assigned=False,
                        historical_first_seen_certified=False,
                        semantic_inference_certified=False, as_of=cutoff.isoformat())
    return result
