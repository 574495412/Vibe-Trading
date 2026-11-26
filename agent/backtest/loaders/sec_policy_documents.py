"""Source admission and literal review triage for original Item 8.01 documents.

Local native input extension, not a policy classifier, sentiment or trade signal.
Capture remains owned by sec_earnings_text.capture_text and its shared SEC client.
"""
from __future__ import annotations

import hashlib
import re

from bs4 import BeautifulSoup
import pandas as pd

from backtest.loaders.historical_events import _utc
from backtest.loaders.issuer_policy_news import _text
from backtest.loaders.sec_filing_headers import filing_header_url


REVIEW_PATTERNS = {
    'export_controls': r'\b(?:export controls?|export restrictions?|export licens(?:e[sd]?|ing)|Bureau of Industry and Security|Export Administration Regulations)\b',
    'tariffs': r'\b(?:tariffs?|import dut(?:y|ies))\b',
    'sanctions': r'\b(?:sanctions?|OFAC|Office of Foreign Assets Control)\b',
    'regulatory_mentions': r'\b(?:FDA|Food and Drug Administration|Federal Trade Commission|Department of Justice|antitrust|regulatory approval)\b',
    'geopolitical_mentions': r'\b(?:Russia|Ukraine|Israel|Gaza)\b',
}


def admit_policy_header(header_body: bytes, *, event: dict,
                        allow_exact_coregistrant: bool = False,
                        allow_header_verified_date_difference: bool = False) -> dict:
    """Admit the original header before acquiring its exact primary document.

    The caller verifies successful complete capture receipts and exact URLs.
    Original metadata must already be admitted by issuer_policy_corpus. Header
    identity is not an assertion that every paragraph concerns that issuer.
    Externally linked exhibits are not fetched or silently included.
    """
    if type(allow_exact_coregistrant) is not bool:
        raise ValueError('Explicit boolean co-registrant contract required')
    if type(allow_header_verified_date_difference) is not bool:
        raise ValueError('Explicit boolean independent header-date contract required')
    cik, accession = event['cik'], event['accession']
    header_url = filing_header_url(cik, accession)
    if (not re.fullmatch(r'\d{10}', cik) or event['form'] != '8-K'
            or event.get('ready_for_source_review') is not True
            or event.get('reasons') or '8.01' not in event['items'].split(',')):
        raise ValueError('Admitted original Item 8.01 metadata required')
    filename = event['primary_document']
    if not re.fullmatch(r'[A-Za-z0-9_.-]+\.(?:html?|txt)', filename, re.I):
        raise ValueError('Exact supported primary document filename required')
    expected_url = header_url.rsplit('/', 1)[0] + '/' + filename
    if event['source_url'] != expected_url:
        raise ValueError('Exact primary document source URL required')
    if not isinstance(header_body, bytes) or not header_body or len(header_body) > 2 * 1024**2:
        raise ValueError('Complete bounded header bytes required')
    decoded = header_body.decode('utf-8', errors='strict')
    visible = BeautifulSoup(decoded, 'html.parser').get_text('\n')
    headers = re.findall(r'<SEC-HEADER>(.*?)</SEC-HEADER>', visible, re.S)
    if len(headers) != 1:
        raise ValueError('One complete SEC header required')
    header = headers[0]

    def one(pattern, text=header):
        values = re.findall(pattern, text, re.M)
        if len(values) != 1:
            raise ValueError('Missing or ambiguous exact header field')
        return values[0].strip()

    if (one(r'^\s*ACCESSION NUMBER:\s*([^\r\n]+)') != accession
            or one(r'^\s*CONFORMED SUBMISSION TYPE:\s*([^\r\n]+)') != '8-K'
            or one(r'^\s*FILED AS OF DATE:\s*(\d{8})') != event['filing_date'].replace('-', '')):
        raise ValueError('Header accession/form/filing date mismatch')
    accepted = pd.to_datetime(one(r'<ACCEPTANCE-DATETIME>(\d{14})'), format='%Y%m%d%H%M%S')
    accepted = accepted.tz_localize('America/New_York', ambiguous='raise', nonexistent='raise')
    published = _utc([event['published_at']], 'publication')[0]
    available = _utc([event['modeled_available_at']], 'availability')[0]
    if (published != accepted.tz_convert('UTC') or available != published + pd.Timedelta(hours=1)
            or (not allow_header_verified_date_difference
                and str(accepted.date()) != event['filing_date'])):
        raise ValueError('Exact acceptance and modeled one-hour clock mismatch')
    if allow_header_verified_date_difference:
        # Validate the raw submissions instant independently against the original
        # header. Never infer it from the legal filing date or strip its zone.
        raw_accepted = _utc([event.get('accepted_source')], 'raw acceptance')[0]
        if raw_accepted != published:
            raise ValueError('Raw acceptance and original header instant mismatch')
    parts = re.split(r'^\s*(FILER|FILED BY|SUBJECT COMPANY|REPORTING-OWNER):\s*$', header, flags=re.M)
    filers = [section for label, section in zip(parts[1::2], parts[2::2], strict=True) if label == 'FILER']
    if not filers or (not allow_exact_coregistrant and len(filers) != 1):
        raise ValueError('One exact unambiguous filer required')
    identities = [dict(cik=one(r'^\s*CENTRAL INDEX KEY:\s*(\d+)\s*$', f).zfill(10),
                       filer_name=one(r'^\s*COMPANY CONFORMED NAME:\s*([^\r\n]+)', f)) for f in filers]
    if any(not re.fullmatch(r'\d{10}', r['cik']) or int(r['cik']) == 0 for r in identities):
        raise ValueError('Valid positive ten-digit filer CIK required')
    if len({r['cik'] for r in identities}) != len(identities):
        raise ValueError('Duplicate or conflicting co-registrant identity')
    selected = [r for r in identities if r['cik'] == cik]
    if len(selected) != 1:
        raise ValueError('One exact unambiguous filer required')
    name = selected[0]['filer_name']
    items = re.findall(r'^\s*ITEM INFORMATION:\s*([^\r\n]+)', header, re.M)
    if '8.01' not in items:
        metadata = [s for s in re.findall(r'<!--(.*?)-->', decoded, re.S) if '<SEC-HEADER>' in s]
        if len(metadata) != 1 or not re.search(r'^<ITEMS>8\.01\s*$', metadata[0], re.M):
            raise ValueError('Exact Item 8.01 header metadata required')
    documents = re.findall(r'<DOCUMENT>(.*?)</DOCUMENT>', visible, re.S)
    primary = [one(r'^\s*<FILENAME>([^\r\n]+)', d) for d in documents
               if re.findall(r'^\s*<TYPE>([^\r\n]+)', d, re.M) == ['8-K']]
    if primary != [filename]:
        raise ValueError('One exact original primary 8-K document required')
    proof = dict(cik=cik, accession=accession, filer_name=name,
                source_url=expected_url, header_url=header_url,
                header_sha256=hashlib.sha256(header_body).hexdigest(),
                published_at=published.isoformat(), modeled_available_at=available.isoformat(),
                original_header_validated=True,
                external_exhibits_included=False, policy_association_admitted=False,
                historical_first_seen_certified=False)
    if allow_exact_coregistrant:
        proof.update(coregistrant_contract='exact_target_cik_v1',
                     source_filers=identities, source_has_multiple_filers=len(identities)>1,
                     target_is_sole_document_subject_certified=False)
    if allow_header_verified_date_difference:
        proof.update(clock_contract='original_header_independent_dates_v1',
                     header_filing_date=event['filing_date'],
                     header_acceptance_local_date=str(accepted.date()),
                     filing_date_differs_from_acceptance=(str(accepted.date()) != event['filing_date']))
    return proof


def admit_policy_document(header_body: bytes, document_body: bytes, *, event: dict,
                          allow_exact_coregistrant: bool = False,
                          allow_header_verified_date_difference: bool = False) -> dict:
    """Cross-check primary bytes and visible form against their admitted header."""
    proof = admit_policy_header(header_body, event=event,
                                allow_exact_coregistrant=allow_exact_coregistrant,
                                allow_header_verified_date_difference=allow_header_verified_date_difference)
    text = _text(document_body)
    if not re.search(r'\b8\s*[-–]\s*K\b', text, re.I) or not re.search(r'\bItem\.?\s+8\s*\.\s*01\b', text, re.I):
        raise ValueError('Visible original 8-K and Item 8.01 required')
    return dict(**proof, document_sha256=hashlib.sha256(document_body).hexdigest(),
                visible_text=text, original_primary_validated=True)


def recover_policy_acceptance_clock(header_body: bytes, *, event: dict,
                                   allow_exact_coregistrant: bool = False) -> dict:
    """Return a new source-only candidate after an exact original-header check.

    Only a sole acceptance-date conflict is supported. Other errors, amendments,
    source identity changes and mismatched UTC instants remain unknown. The
    original event is never modified; acceptance+1h remains a modeled delay, not
    certified public dissemination or historical text-review availability.
    """
    if (event.get('reasons') != ['acceptance_date_conflict']
            or event.get('ready_for_source_review') is not False
            or event.get('published_at') is not None
            or event.get('modeled_available_at') is not None):
        raise ValueError('Only an unadmitted sole acceptance-date conflict is recoverable')
    accepted = _utc([event.get('accepted_source')], 'raw acceptance')[0]
    candidate = dict(event, reasons=[], ready_for_source_review=True,
                     published_at=accepted.isoformat(),
                     modeled_available_at=(accepted + pd.Timedelta(hours=1)).isoformat())
    proof = admit_policy_header(header_body, event=candidate,
                               allow_exact_coregistrant=allow_exact_coregistrant,
                               allow_header_verified_date_difference=True)
    return dict(event=candidate, header_admission=proof,
                original_event_modified=False, primary_document_admitted=False,
                historical_first_seen_certified=False, semantic_review_available=False)


def policy_source_acceptance_clock(header_body: bytes, *, event: dict,
                                   allow_exact_coregistrant: bool = False) -> dict:
    """Locate an exact 8-K or 8-K/A source update without admitting its meaning.

    This narrow clock-only contract preserves metadata rejection reasons and
    never declares an amendment a new event. It checks the original legal
    filing date and UTC acceptance instant independently. Capture success and
    byte custody must be checked by the caller before invoking this parser.
    """
    if type(allow_exact_coregistrant) is not bool:
        raise ValueError('Explicit boolean co-registrant contract required')
    cik, accession, form = event['cik'], event['accession'], event['form']
    url = filing_header_url(cik, accession)
    filename = event['primary_document']
    if (not re.fullmatch(r'\d{10}', cik) or int(cik) == 0
            or form not in {'8-K', '8-K/A'}
            or not isinstance(event.get('items'), str)
            or '8.01' not in event['items'].split(',')
            or not re.fullmatch(r'[A-Za-z0-9_.-]+\.(?:html?|txt)', filename, re.I)
            or event['source_url'] != url.rsplit('/', 1)[0] + '/' + filename):
        raise ValueError('Exact Item 8.01 source identity required for clock-only validation')
    if not isinstance(header_body, bytes) or not header_body or len(header_body) > 2 * 1024**2:
        raise ValueError('Complete bounded header bytes required')
    decoded = header_body.decode('utf-8', errors='strict')
    visible = BeautifulSoup(decoded, 'html.parser').get_text('\n')
    headers = re.findall(r'<SEC-HEADER>(.*?)</SEC-HEADER>', visible, re.S)
    if len(headers) != 1:
        raise ValueError('One complete SEC header required')
    header = headers[0]

    def one(pattern, text=header):
        values = re.findall(pattern, text, re.M)
        if len(values) != 1:
            raise ValueError('Missing or ambiguous exact clock-source field')
        return values[0].strip()

    if (one(r'^\s*ACCESSION NUMBER:\s*([^\r\n]+)') != accession
            or one(r'^\s*CONFORMED SUBMISSION TYPE:\s*([^\r\n]+)') != form
            or one(r'^\s*FILED AS OF DATE:\s*(\d{8})') != event['filing_date'].replace('-', '')):
        raise ValueError('Header accession/form/filing date mismatch')
    accepted = pd.to_datetime(one(r'<ACCEPTANCE-DATETIME>(\d{14})'), format='%Y%m%d%H%M%S')
    accepted = accepted.tz_localize('America/New_York', ambiguous='raise', nonexistent='raise')
    utc = accepted.tz_convert('UTC')
    if utc != _utc([event.get('accepted_source')], 'raw acceptance')[0]:
        raise ValueError('Raw acceptance and original header instant mismatch')
    if event.get('published_at') is not None:
        if _utc([event['published_at']], 'publication')[0] != utc:
            raise ValueError('Existing publication clock conflicts with original header')
    available = utc + pd.Timedelta(hours=1)
    if event.get('modeled_available_at') is not None:
        if _utc([event['modeled_available_at']], 'availability')[0] != available:
            raise ValueError('Existing availability clock conflicts with modeled one-hour delay')
    parts = re.split(r'^\s*(FILER|FILED BY|SUBJECT COMPANY|REPORTING-OWNER):\s*$', header, flags=re.M)
    filers = [section for label, section in zip(parts[1::2], parts[2::2], strict=True) if label == 'FILER']
    if not filers or (not allow_exact_coregistrant and len(filers) != 1):
        raise ValueError('One exact unambiguous filer required')
    identities = [dict(cik=one(r'^\s*CENTRAL INDEX KEY:\s*(\d+)\s*$', f).zfill(10),
                       filer_name=one(r'^\s*COMPANY CONFORMED NAME:\s*([^\r\n]+)', f)) for f in filers]
    if (any(not re.fullmatch(r'\d{10}', r['cik']) or int(r['cik']) == 0 for r in identities)
            or len({r['cik'] for r in identities}) != len(identities)
            or sum(r['cik'] == cik for r in identities) != 1):
        raise ValueError('Unique exact target filer and valid co-registrants required')
    items = re.findall(r'^\s*ITEM INFORMATION:\s*([^\r\n]+)', header, re.M)
    if '8.01' not in items:
        metadata = [s for s in re.findall(r'<!--(.*?)-->', decoded, re.S) if '<SEC-HEADER>' in s]
        if len(metadata) != 1 or not re.search(r'^<ITEMS>8\.01\s*$', metadata[0], re.M):
            raise ValueError('Exact Item 8.01 header metadata required')
    documents = re.findall(r'<DOCUMENT>(.*?)</DOCUMENT>', visible, re.S)
    primary = [one(r'^\s*<FILENAME>([^\r\n]+)', d) for d in documents
               if re.findall(r'^\s*<TYPE>([^\r\n]+)', d, re.M) == [form]]
    if primary != [filename]:
        raise ValueError('One exact original primary document identity required')
    return dict(cik=cik, accession=accession, form=form,
                header_url=url, source_url=event['source_url'],
                header_sha256=hashlib.sha256(header_body).hexdigest(),
                header_filing_date=event['filing_date'],
                header_acceptance_local=accepted.isoformat(),
                published_at=utc.isoformat(), modeled_available_at=available.isoformat(),
                source_filers=identities, clock_contract='exact_source_clock_only_v1',
                original_metadata_reasons=list(event.get('reasons', [])),
                source_clock_validated=True, primary_document_admitted=False,
                semantic_review_available=False, policy_association_admitted=False,
                amendment_version_link_required=(form == '8-K/A'),
                historical_first_seen_certified=False)


def policy_review_hits(visible_text: str) -> dict:
    """Literal search queue only; a hit or its absence assigns no policy label.

    Evidence offsets refer to the exact normalized visible text, including
    other filing items and boilerplate. Their location/meaning require review.
    """
    if not isinstance(visible_text, str) or not visible_text:
        raise ValueError('Nonempty admitted visible text required')
    hits = []
    for category, expression in REVIEW_PATTERNS.items():
        for match in re.finditer(expression, visible_text, re.I):
            hits.append(dict(category=category, start=match.start(), end=match.end(),
                             evidence=match.group(), context=visible_text[max(0, match.start()-180):match.end()+360]))
    hits.sort(key=lambda x: (x['start'], x['end'], x['category']))
    return dict(hits=hits, keyword_hit_count=len(hits), review_required=True,
                policy_association_admitted=False, sentiment_assigned=False,
                no_hit_is_not_no_event=True, continuous_news_coverage=False)
