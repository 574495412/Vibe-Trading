"""Local native extension for exact original 8-K Item 2.02 exhibit narratives.

This is a source input, not a news feed, stock-return model or official upstream
feature. Current capture of an original does not certify historical first-seen.
Unknown/ambiguous inputs raise rather than borrowing another document or clock.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from urllib.parse import urlsplit

from bs4 import BeautifulSoup
import pandas as pd

from backtest.loaders._http import throttled_get
from backtest.loaders.sec_edgar_client import _min_interval, _pad_cik, _user_agent
from backtest.loaders.sec_filing_headers import filing_header_url


@dataclass(frozen=True)
class TextCapture:
    url: str
    returned_url: str
    status_code: int
    content_type: str
    body: bytes
    complete: bool


def capture_text(url: str, *, maximum_bytes: int) -> TextCapture:
    """One bounded native SEC GET, no retries or identity changes.

    Caller must stop globally on 403/429. A partial body is retained as such,
    never described as a complete document or given a complete-body hash.
    """
    parsed = urlsplit(url)
    if (parsed.scheme != 'https' or parsed.netloc != 'www.sec.gov'
            or not re.fullmatch(r'/Archives/edgar/data/\d+/\d{18}/[A-Za-z0-9_.-]+', parsed.path)
            or parsed.query or parsed.fragment or maximum_bytes <= 0):
        raise ValueError('Exact ordinary SEC archive document URL required')
    response = throttled_get(
        url, host_key='sec', min_interval=max(1., _min_interval()), stream=True,
        headers={'User-Agent': _user_agent(), 'Accept': 'text/html,text/plain'}, timeout=30.)
    body = bytearray()
    complete = True
    try:
        for chunk in response.iter_content(chunk_size=65536):
            if len(body) + len(chunk) > maximum_bytes:
                body.extend(chunk[:maximum_bytes - len(body)])
                complete = False
                break
            body.extend(chunk)
        return TextCapture(url, response.url, response.status_code,
                           response.headers.get('Content-Type', ''), bytes(body), complete)
    finally:
        response.close()


def discover_exhibit(body: bytes, *, cik: str | int, accession: str, known_at: str) -> dict:
    """Validate the human-readable SEC header and one exact EX-99.1.

    ``known_at`` must equal the manifest's acceptance+1h clock. Only an exact
    expected single FILER is admitted; multi-filer attribution is unsupported.
    """
    base = filing_header_url(cik, accession).rsplit('/', 1)[0]
    if not body or len(body) > 2 * 1024 * 1024:
        raise ValueError('Complete nonempty header <=2MiB required')
    decoded = body.decode('utf-8', errors='strict')
    text = BeautifulSoup(decoded, 'html.parser').get_text('\n')
    headers = re.findall(r'<SEC-HEADER>(.*?)</SEC-HEADER>', text, re.S)
    if len(headers) != 1:
        raise ValueError('One complete visible SEC header required')
    header = headers[0]

    def one(pattern: str, source: str = header) -> str:
        found = re.findall(pattern, source, re.M)
        if len(found) != 1:
            raise ValueError('Missing or ambiguous filing field')
        return found[0].strip()

    if (one(r'^\s*ACCESSION NUMBER:\s*([^\r\n]+)') != accession
            or one(r'^\s*CONFORMED SUBMISSION TYPE:\s*([^\r\n]+)') != '8-K'):
        raise ValueError('Original 8-K accession/form mismatch')
    if '2.02' not in re.findall(r'^\s*ITEM INFORMATION:\s*([^\r\n]+)', header, re.M):
        # Human readable headers usually spell out the item title, while the
        # metadata comment uses machine-readable <ITEMS>2.02. Require that
        # exact tag in the sole SEC metadata comment, not arbitrary prose.
        comments = re.findall(r'<!--(.*?)-->', decoded, re.S)
        metadata = [x for x in comments if '<SEC-HEADER>' in x]
        if len(metadata) != 1 or not re.search(r'^<ITEMS>2\.02\s*$', metadata[0], re.M):
            raise ValueError('Exact Item 2.02 metadata required')
    accepted = one(r'<ACCEPTANCE-DATETIME>(\d{14})')
    utc = pd.to_datetime(accepted, format='%Y%m%d%H%M%S').tz_localize(
        'America/New_York', ambiguous='raise', nonexistent='raise').tz_convert('UTC')
    expected = pd.Timestamp(known_at)
    if expected.tzinfo is None or expected != utc + pd.Timedelta(hours=1):
        raise ValueError('Manifest acceptance+1h mismatch')
    parts = re.split(r'^\s*(FILER|FILED BY|SUBJECT COMPANY|REPORTING-OWNER):\s*$', header, flags=re.M)
    filers = [section for label, section in zip(parts[1::2], parts[2::2], strict=True) if label == 'FILER']
    if len(filers) != 1:
        raise ValueError('One unambiguous FILER required')
    identity = one(r'^\s*CENTRAL INDEX KEY:\s*(\d+)\s*$', filers[0])
    if _pad_cik(identity) != _pad_cik(cik):
        raise ValueError('Filer CIK mismatch')
    documents = re.findall(r'<DOCUMENT>(.*?)</DOCUMENT>', text, re.S)
    matches = []
    for document in documents:
        types = re.findall(r'^\s*<TYPE>([^\r\n]+)', document, re.M)
        if types == ['EX-99.1']:
            matches.append(one(r'^\s*<FILENAME>([^\r\n]+)', document))
    if len(matches) != 1 or not re.fullmatch(r'[A-Za-z0-9_.-]+\.(?:html?|txt)', matches[0], re.I):
        raise ValueError('One supported exact EX-99.1 required')
    return dict(cik=_pad_cik(cik), accession=accession, acceptance_utc=utc.isoformat(),
                known_at=expected.isoformat(), exhibit_url=f'{base}/{matches[0]}',
                historical_first_seen_certified=False)


_LEAF = ['p', 'div', 'li', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6']
_NUMERIC = re.compile(r'^[\s$€£¥()\[\]+\-−–—.,:%\d]+$')
_END = re.compile(
    r'^(?:forward[ -]looking statements?|safe[ -]harbor|cautionary\b|about\b|contacts?\b'
    r'|this (?:press |news )?release contains forward[ -]looking statements?)', re.I)


def extract_narrative(body: bytes, *, plain_text: bool = False) -> dict:
    """Frozen English narrative cleaning; never inspect sentiment to select text."""
    if not body or len(body) > 10 * 1024 * 1024:
        raise ValueError('Complete nonempty exhibit <=10MiB required')
    decoded = body.decode('utf-8', errors='strict')
    removed_tables = 0
    if plain_text:
        paragraphs = re.split(r'\n\s*\n', decoded)
    else:
        soup = BeautifulSoup(decoded, 'html.parser')
        for tag in soup(['script', 'style', 'noscript']):
            tag.decompose()
        # Work innermost first: nested presentation tables must not delete
        # narrative just because an inner financial table contains numbers.
        for table in reversed(list(soup.find_all('table'))):
            rows = table.find_all('tr')
            cells = [c.get_text(' ', strip=True) for c in table.find_all(['td', 'th'])]
            nonempty = [x for x in cells if x]
            columns = max((len(r.find_all(['td', 'th'], recursive=False)) for r in rows), default=0)
            if (len(rows) >= 3 and columns >= 2 and nonempty
                    and sum(bool(_NUMERIC.fullmatch(x)) for x in nonempty) / len(nonempty) >= .35):
                table.decompose()
                removed_tables += 1
        paragraphs = [tag.get_text(' ', strip=True) for tag in soup.find_all(_LEAF)
                      if tag.find(_LEAF) is None]
    selected = []
    seen = set()
    ended_at = None
    for paragraph in paragraphs:
        paragraph = re.sub(r'\s+', ' ', paragraph).strip()
        if not paragraph or paragraph in seen:
            continue
        seen.add(paragraph)
        if _END.search(paragraph):
            ended_at = paragraph[:200]
            break
        selected.append(paragraph)
    sentences = []
    for paragraph in selected:
        for sentence in re.split(r'(?<=[.!?])\s+(?=[A-Z])', paragraph):
            if len(re.findall(r'[A-Za-z]+', sentence)) >= 5:
                sentences.append(sentence)
    return dict(sentences=sentences[:64], total_eligible_sentences=len(sentences),
                removed_financial_tables=removed_tables, ended_at=ended_at,
                unknown_reason=None if sentences else 'no_eligible_narrative')
