"""Enumerate a frozen source class through the native input owner; no prices."""
from collections import Counter
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path
import shutil

from backtest.loaders.issuer_policy_corpus import build_policy_disclosure_inventory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
RESEARCH = HERE.parent


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + '\n')


def main():
    assert not (HERE / 'evidence_manifest.json').exists(), 'Preserve sealed checkpoint'
    assert not (HERE / 'inventory.json.gz').exists(), 'No implicit overwrite/retry'
    protocol = read(HERE / 'protocol.json')
    assert shutil.disk_usage(HERE).free >= protocol['storage']['minimum_free_bytes']
    parent = ROOT / protocol['parent_universe']
    cohorts = read(parent)
    symbols = [symbol for issuer in cohorts for symbol in issuer['symbols']]
    assert len(cohorts) == len(symbols) == len(set(symbols)) == 495
    dependencies = {str(parent): sha(parent), str(HERE / 'protocol.json'): sha(HERE / 'protocol.json')}
    receipts = []

    def source_file(path, cik):
        receipt_path = Path(str(path) + '.receipt.json')
        receipt = read(receipt_path)
        expected_url = 'https://data.sec.gov/submissions/' + (
            'CIK' + cik + '.json' if path.name == 'submissions.json' else path.name)
        assert receipt['status'] == 'CAPTURED' and receipt['http_status'] == 200
        assert receipt['url'] == expected_url and sha(path) == receipt['sha256']
        assert path.stat().st_size == receipt['bytes']
        dependencies[str(path)] = receipt['sha256']
        dependencies[str(receipt_path)] = sha(receipt_path)
        receipts.append(dict(path=str(path), sha256=receipt['sha256'], receipt=str(receipt_path),
                             receipt_sha256=sha(receipt_path), url=expected_url))
        return read(path)

    # Freeze implementation and complete source class BEFORE observing inventory.
    owners = ['agent/backtest/loaders/issuer_policy_corpus.py',
              'agent/backtest/loaders/issuer_policy_news.py',
              'agent/backtest/loaders/sec_nt_filings.py',
              'agent/backtest/loaders/sec_material_agreements.py',
              'agent/backtest/loaders/historical_events.py',
              'agent/tests/test_issuer_policy_corpus.py']
    dependencies.update({str(ROOT / p): sha(ROOT / p) for p in owners})
    dependencies[str(Path(__file__))] = sha(__file__)
    save(HERE / 'implementation_freeze.json', dict(
        frozen_at=datetime.now(timezone.utc).isoformat(), dependencies=dict(dependencies),
        stock_prices_read=False, financial_diagnostics_run=False))

    inventory, archive_counts, reasons = [], Counter(), Counter()
    begin, end = protocol['source_bounds']
    for cohort in cohorts:
        cik = cohort['cik']; path = Path(cohort['source'])
        submissions = source_file(path, cik)
        assert sha(path) == cohort['source_sha256']
        archives = {}
        for meta in submissions['filings'].get('files', []):
            if meta['filingTo'] < begin or meta['filingFrom'] > end:
                continue
            archive = path.parent / meta['name']
            # The native owner retains a missing declared chunk as UNKNOWN.
            if archive.exists():
                archives[meta['name']] = source_file(archive, cik)
        corpus = build_policy_disclosure_inventory(submissions, archives, cik=cik,
                                                   coverage_start=begin, coverage_end=end)
        corpus['symbols'] = cohort['symbols']
        inventory.append(corpus)
        archive_counts.update(chunk['status'] for chunk in corpus['chunks'])
        reasons.update(reason for event in corpus['candidates'] for reason in event['reasons'])

    # Report source-class overlap with the frozen earnings corpus, never read
    # its model scores, price panels, or funded outcomes to select candidates.
    earnings_path = RESEARCH / 'company_finbert_text_native_20261112_v1/capture_manifest.json'
    earnings = read(earnings_path)
    earnings_keys = {(e['cik'], e['accession']) for e in earnings['events']}
    dependencies[str(earnings_path)] = sha(earnings_path)
    earlier_path = RESEARCH / 'policy_news_links_native_20261113_v1/documents.json'
    earlier = read(earlier_path)
    dependencies[str(earlier_path)] = sha(earlier_path)
    earlier_keys = {(e['issuer_id'].removeprefix('cik:'), e['event_id']) for e in earlier}

    flat = [{**event, 'symbols': issuer['symbols']} for issuer in inventory for event in issuer['candidates']]
    keys = {(e['cik'], e['accession']) for e in flat}
    ready = [e for e in flat if e['ready_for_source_review']]
    assert earlier_keys <= keys
    for key in earlier_keys:
        matches = [e for e in ready if (e['cik'], e['accession']) == key]
        assert len(matches) == 1 and not matches[0]['co_earnings']
        original = next(e for e in earlier if (e['issuer_id'].removeprefix('cik:'), e['event_id']) == key)
        assert matches[0]['source_url'] == original['source_url']
        assert matches[0]['published_at'] == original['published_at']
        assert matches[0]['modeled_available_at'] == original['available_at']

    payload = (json.dumps(inventory, ensure_ascii=False, separators=(',', ':'), allow_nan=False) + '\n').encode()
    (HERE / 'inventory.json.gz').write_bytes(gzip.compress(payload, mtime=0))
    ready_payload = ''.join(json.dumps(event, ensure_ascii=False, sort_keys=True) + '\n' for event in ready).encode()
    (HERE / 'source_review_manifest.jsonl.gz').write_bytes(gzip.compress(ready_payload, mtime=0))
    save(HERE / 'source_receipts.json', receipts)
    save(HERE / 'input_dependencies.json', dependencies)
    result = dict(
        status='complete_source_class_inventory_not_semantic_corpus_or_strategy_evidence',
        issuers=len(inventory), symbols=len(symbols), source_files=len(receipts),
        source_rows=sum(i['source_rows'] for i in inventory), archive_status_counts=dict(archive_counts),
        candidate_rows=len(flat), unique_candidate_accessions=len(keys),
        ready_original_metadata_rows=len(ready),
        original_noncoearnings_ready_rows=sum(not e['co_earnings'] for e in ready),
        coearnings_ready_rows=sum(e['co_earnings'] for e in ready),
        selected_earnings_corpus_accession_overlap=len(keys & earnings_keys),
        metadata_uncertainty_reasons=dict(reasons),
        prior_source_cases_reconciled=len(earlier_keys),
        new_original_documents_captured=0, new_policy_associations=0,
        new_registry_definitions=0, new_factor_analysis_calls=0, new_accounts=0, new_benches=0,
        cagr=None, max_drawdown=None, semantic_corpus_complete=False,
        continuous_news_coverage=False, historical_first_seen_certified=False,
        stock_prices_read=False, new_SEC_requests=0, new_market_requests=0,
        new_dividend_requests=0, new_corporate_action_requests=0,
    )
    assert sum(p.stat().st_size for p in HERE.rglob('*') if p.is_file()) < protocol['storage']['maximum_new_bytes']
    save(HERE / 'results.json', result)
    print(json.dumps(result), flush=True)


if __name__ == '__main__':
    main()
