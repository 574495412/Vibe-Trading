"""Audit two frozen SEC policy-news cases through the native input owner.

No source downloads, price reads, factor calls, portfolio simulation or bench.
"""
from pathlib import Path
import hashlib
import json
import re

from bs4 import BeautifulSoup
import exchange_calendars as xcals
import pandas as pd

from backtest.loaders.issuer_policy_news import (
    DOCUMENT_FIELDS, RELATION_FIELDS, _text, issuer_policy_news_at,
)

HERE = Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(name, value):
    (HERE / name).write_text(json.dumps(value, indent=2, ensure_ascii=False,
                                      allow_nan=False, default=str) + '\n')


def main():
    assert not (HERE / 'evidence_manifest.json').exists(), 'Preserve completed evidence'
    cached = json.loads((HERE / 'cached_metadata.json').read_text())
    assert sha(cached['source']) == cached['source_sha256']
    receipts = json.loads((HERE / 'capture_receipts.json').read_text())
    assert len(receipts) == 4
    for receipt in receipts:
        assert receipt['status'] == 200 and receipt['complete']
        assert sha(receipt['path']) == receipt['sha256']
        assert receipt['url'] == receipt['returned_url']
    documents, relations, checks, bodies = [], [], [], {}
    for item in cached['rows']:
        accession = item['accessionNumber']
        doc = HERE / 'references' / item['primaryDocument']
        index = HERE / 'references' / (accession + '-index.html')
        header = BeautifulSoup(index.read_bytes(), 'html.parser')
        accepted = re.findall(r'Accepted (\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})',
                              header.get_text(' ', strip=True))
        assert len(accepted) == 1
        published = pd.Timestamp(accepted[0]).tz_localize('America/New_York').tz_convert('UTC')
        assert published == pd.Timestamp(item['acceptanceDateTime'])
        soup = BeautifulSoup(doc.read_bytes(), 'html.parser')

        def fact(name):
            found = soup.find_all('ix:nonnumeric', attrs={'name': 'dei:' + name})
            values = {node.get_text(' ', strip=True) for node in found}
            assert len(values) == 1
            return values.pop()

        assert fact('EntityCentralIndexKey') == '0001045810'
        assert fact('TradingSymbol') == 'NVDA'
        assert fact('DocumentType') == '8-K'
        assert pd.Timestamp(fact('DocumentPeriodEndDate')).date().isoformat() == item['reportDate']
        assert item['items'] == '8.01'
        original_link = next(row['url'] for row in receipts if Path(row['path']).name == doc.name)
        assert header.find('a', href=lambda href: isinstance(href, str)
                           and href.endswith('/' + item['primaryDocument'])) is not None
        text = _text(doc.read_bytes())
        start = text.index('Item 8.01 Other Events')
        end = text.index('Certain statements in this Current Report', start)
        narrative = text[start:end]
        if accession.endswith('217'):
            a = narrative.index('The Interim Final Rule amends')
            b = narrative.index(' Any system', a)
        else:
            a = narrative.index('On October 23, 2023')
            b = narrative.index(' These licensing requirements', a)
        evidence = narrative[a:b]
        assert all(product in evidence for product in ['A100', 'A800', 'H100', 'H800', 'L40S'])
        # Preserve the issuer's qualification alongside the restrictions. No
        # bullish/bearish label is assigned to either sentence or the document.
        assert 'near-term meaningful impact' in narrative
        digest = sha(doc)
        bodies[digest] = doc.read_bytes()
        available = published + pd.Timedelta(hours=1)
        documents.append(dict(event_id=accession, version_id=digest[:16],
                              symbol='NVDA.US', issuer_id='cik:0001045810',
                              published_at=published.isoformat(), available_at=available.isoformat(),
                              source_url=original_link, content_sha256=digest))
        relations.append(dict(link_id=accession + ':NVDA:review1', event_id=accession,
                              version_id=digest[:16], symbol='NVDA.US', issuer_id='cik:0001045810',
                              known_at=available.isoformat(), relation='named_affected_product',
                              identity_evidence='NVIDIA Corporation', relation_evidence=evidence,
                              review_method='source-explicit current review v1; modeled acceptance+1h; no return/sentiment input'))
        checks.append(dict(accession=accession, issuer_id='cik:0001045810',
                           source_sha256=digest, index_sha256=sha(index),
                           report_date=item['reportDate'], filing_date=item['filingDate'],
                           index_acceptance_utc=published.isoformat(), modeled_available_at=available.isoformat(),
                           primary_document_link_verified=True, inline_identity_verified=True,
                           qualification_preserved=True, historical_first_seen_certified=False))
    docs = pd.DataFrame(documents, columns=DOCUMENT_FIELDS)
    links = pd.DataFrame(relations, columns=RELATION_FIELDS)
    calendar = xcals.get_calendar('XNYS', start='2023-10-01', end='2023-11-01')
    results = []
    for day in ['2023-10-17', '2023-10-18', '2023-10-23', '2023-10-24']:
        at = calendar.session_close(pd.Timestamp(day))
        result = issuer_policy_news_at(docs, links, bodies, symbol='NVDA.US', as_of=at)
        expected = 0 if day == '2023-10-17' else 2 if day == '2023-10-24' else 1
        assert len(result) == expected
        assert result.association_admitted.all()
        assert not result.attrs['coverage_complete'] and not result.attrs['sentiment_assigned']
        # Real future-source truncation, not a renamed copy of the full frame.
        mask = pd.to_datetime(docs.available_at, utc=True) <= at
        prefix_docs = docs[mask]
        prefix_links = links[links.event_id.isin(prefix_docs.event_id)]
        prefix = issuer_policy_news_at(prefix_docs, prefix_links, bodies, symbol='NVDA.US', as_of=at)
        pd.testing.assert_frame_equal(result, prefix, check_exact=True)
        other = issuer_policy_news_at(docs, links, bodies, symbol='AMD.US', as_of=at)
        assert other.empty and not other.attrs['coverage_complete']
        results.append(dict(decision=day, actual_close=at.isoformat(), admitted_associations=expected,
                            selected_events=result.event_id.tolist(), future_prefix_exact=True,
                            other_issuer_unchanged=True, no_corpus_coverage_inferred=True))
    save('documents.json', documents)
    save('relations.json', relations)
    save('results.json', dict(status='complete_native_input_checkpoint_not_strategy_evidence',
                              source_checks=checks, actual_decision_checks=results,
                              source_documents=2, index_documents=2, native_input_cases=2,
                              new_registry_definitions=0, new_factor_analysis_calls=0,
                              new_accounts=0, new_benches=0, cagr=None, max_drawdown=None,
                              historical_first_seen_certified=False,
                              retrospective_case_review=True,
                              relation_clock='conditional acceptance+1h processing; not historical annotation receipt',
                              semantic_inference_certified=False,
                              continuous_news_coverage=False))
    print('2 source/index/identity checks; 4 actual venue closes and future-prefix checks passed; 0 economic runs')


if __name__ == '__main__':
    main()
