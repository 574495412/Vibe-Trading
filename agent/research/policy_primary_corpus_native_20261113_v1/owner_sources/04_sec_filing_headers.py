"""Local native extension: original EDGAR filing-header SIC, not current metadata.

Normal public index-headers pages use the SEC client's shared throttle and
configured contact identity. No retries, proxy/identity switching or alternate
download route is implemented. The parser accepts only complete modern SEC
headers, preserving unknown SIC and exact filer/accession identity.
"""
from __future__ import annotations

from dataclasses import dataclass
import re

from bs4 import BeautifulSoup
import pandas as pd

from backtest.loaders._http import throttled_get
from backtest.loaders.sec_edgar_client import _min_interval, _pad_cik, _user_agent


@dataclass(frozen=True)
class HeaderCapture:
    url: str
    returned_url: str
    status_code: int
    content_type: str
    body: bytes


def filing_header_url(cik: str | int, accession: str) -> str:
    padded = _pad_cik(cik)
    if not re.fullmatch(r'\d{10}-\d{2}-\d{6}', accession):
        raise ValueError('Exact dashed EDGAR accession required')
    return (f'https://www.sec.gov/Archives/edgar/data/{int(padded)}/'
            f'{accession.replace("-", "")}/{accession}-index-headers.html')


def capture_filing_header(cik: str | int, accession: str) -> HeaderCapture:
    """One ordinary SEC GET; return receipt bytes even on a denied request."""
    url = filing_header_url(cik, accession)
    response = throttled_get(url, host_key='sec', min_interval=max(1., _min_interval()),
                             headers={'User-Agent': _user_agent(), 'Accept': 'text/html'}, timeout=30.)
    return HeaderCapture(url=url, returned_url=response.url, status_code=response.status_code,
                         content_type=response.headers.get('Content-Type', ''), body=response.content)


def parse_filing_header(body: bytes, *, cik: str | int, accession: str) -> dict:
    """Validate an exact FILER's historic SIC and local acceptance clock.

    SIC from a different co-registrant is not borrowed. Header acceptance is
    Eastern time; ambiguous/nonexistent daylight-saving clocks reject. This is
    a current capture of a dated original, not dissemination-vintage proof.
    """
    expected_cik = _pad_cik(cik)
    filing_header_url(cik, accession)
    if not isinstance(body, bytes) or not body or len(body) > 2 * 1024 * 1024:
        raise ValueError('Nonempty filing-header bytes <=2MiB required')
    decoded = body.decode('utf-8', errors='strict')
    text = BeautifulSoup(decoded, 'html.parser').get_text('\n') if re.search(r'<html\b', decoded, re.I) else decoded
    headers = re.findall(r'<SEC-HEADER>(.*?)</SEC-HEADER>', text, re.S)
    if len(headers) != 1:
        raise ValueError('One complete SEC-HEADER required; never parse a partial filing')
    header = headers[0]

    def one(pattern: str) -> str:
        found = re.findall(pattern, header, re.M)
        if len(found) != 1:
            raise ValueError('Missing or ambiguous filing header field')
        return found[0].strip()

    actual_accession = one(r'^\s*ACCESSION NUMBER:\s*([^\r\n]+)')
    form = one(r'^\s*CONFORMED SUBMISSION TYPE:\s*([^\r\n]+)')
    accepted = one(r'<ACCEPTANCE-DATETIME>(\d{14})')
    if actual_accession != accession or form not in {'10-K', '10-K/A'}:
        raise ValueError('Header accession/form mismatch')
    accepted_local = pd.to_datetime(accepted, format='%Y%m%d%H%M%S').tz_localize(
        'America/New_York', ambiguous='raise', nonexistent='raise')
    accepted_utc = accepted_local.tz_convert('UTC')
    sections = re.split(r'^\s*(FILER|FILED BY|SUBJECT COMPANY|REPORTING-OWNER):\s*$', header, flags=re.M)
    filers = []
    for label, section in zip(sections[1::2], sections[2::2], strict=True):
        if label != 'FILER':
            continue
        identities = re.findall(r'^\s*CENTRAL INDEX KEY:\s*(\d+)\s*$', section, re.M)
        if len(identities) == 1 and _pad_cik(identities[0]) == expected_cik:
            filers.append(section)
    if len(filers) != 1:
        raise ValueError('Exact filer CIK missing or ambiguous among co-registrants')
    filer = filers[0]
    names = re.findall(r'^\s*COMPANY CONFORMED NAME:\s*([^\r\n]+)', filer, re.M)
    if len(names) != 1:
        raise ValueError('Exact filer name missing or ambiguous')
    sic_rows = re.findall(r'^\s*STANDARD INDUSTRIAL CLASSIFICATION:\s*([^\r\n]*)', filer, re.M)
    sic = None; reason = 'missing_or_ambiguous_sic'
    if len(sic_rows) == 1:
        match = re.search(r'\[(\d{4})\]\s*$', sic_rows[0])
        if match and match[1] not in {'0000', '8880', '9995', '9999'} and not re.search(r'UNKNOWN|UNCLASSIFIED', sic_rows[0], re.I):
            sic = match[1]; reason = None
    return dict(cik=expected_cik, accession=accession, form=form, filer_name=names[0].strip(),
                sic=sic, sic2=None if sic is None else sic[:2],
                sic_source_line=sic_rows[0].strip() if len(sic_rows)==1 else None,
                unknown_reason=reason, acceptance_local=accepted_local.isoformat(),
                acceptance_utc=accepted_utc.isoformat(),
                available_at=(accepted_utc+pd.Timedelta(hours=1)).isoformat(),
                historical_dissemination_certified=False)
