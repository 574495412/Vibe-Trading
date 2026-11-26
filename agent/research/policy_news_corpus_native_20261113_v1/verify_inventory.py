"""Independent raw-array and actual recorded-bench readback; no new accounts."""
from collections import Counter
from datetime import datetime, timedelta, timezone
import gzip
import hashlib
import json
from pathlib import Path
import sqlite3
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    assert not (HERE / 'evidence_manifest.json').exists(), 'Preserve sealed evidence'
    dependencies = read(HERE / 'input_dependencies.json')
    for path, expected in dependencies.items():
        assert sha(path) == expected, path
    inventories = json.loads(gzip.decompress((HERE / 'inventory.json.gz').read_bytes()))
    files_by_cik = {}
    receipts = read(HERE / 'source_receipts.json')
    source_rows = 0
    for receipt in receipts:
        path = Path(receipt['path'])
        table = read(path)
        if path.name == 'submissions.json':
            table = table['filings']['recent']
        size = len(table['form']); source_rows += size
        files_by_cik.setdefault(path.parent.name, []).append(table)

    matched_rows = ready_rows = coearnings_rows = 0
    clock_errors = amendments = 0
    for corpus in inventories:
        raw_rows = set()
        for table in files_by_cik[corpus['cik']]:
            for i, form in enumerate(table['form']):
                if form not in {'8-K', '8-K/A'}:
                    continue
                filed, items = table['filingDate'][i], table['items'][i]
                if not '2022-01-01' <= filed <= '2026-09-30':
                    continue
                # This actual cache has no malformed candidate item strings.
                assert isinstance(items, str) and items
                if '8.01' not in items.split(','):
                    continue
                raw_rows.add((table['accessionNumber'][i], form, filed,
                              table['acceptanceDateTime'][i], table['primaryDocument'][i], items))
        native_rows = {(r['accession'], r['form'], r['filing_date'], r['accepted_source'],
                        r['primary_document'], r['items']) for r in corpus['candidates']}
        assert native_rows == raw_rows
        matched_rows += len(raw_rows)
        for r in corpus['candidates']:
            assert r['policy_association_admitted'] is False
            clock = datetime.fromisoformat(r['accepted_source'].replace('Z', '+00:00'))
            assert clock.tzinfo is not None
            coherent = clock.astimezone(ZoneInfo('America/New_York')).date().isoformat() == r['filing_date']
            clock_errors += not coherent
            amendments += r['form'] == '8-K/A'
            expected_ready = coherent and r['form'] == '8-K'
            assert r['ready_for_source_review'] == expected_ready
            assert r['co_earnings'] == ('2.02' in r['items'].split(','))
            if coherent:
                assert datetime.fromisoformat(r['published_at']) == clock
                assert datetime.fromisoformat(r['modeled_available_at']) == clock + timedelta(hours=1)
            else:
                assert r['published_at'] is None and r['modeled_available_at'] is None
            ready_rows += expected_ready
            coearnings_rows += expected_ready and r['co_earnings']
    manifest = [json.loads(line) for line in gzip.decompress(
        (HERE / 'source_review_manifest.jsonl.gz').read_bytes()).decode().splitlines()]
    assert len(manifest) == ready_rows
    expected_manifest = {(r['cik'], r['accession']) for i in inventories
                         for r in i['candidates'] if r['ready_for_source_review']}
    assert len(expected_manifest) == len(manifest)
    assert {(r['cik'], r['accession']) for r in manifest} == expected_manifest
    result = read(HERE / 'results.json')
    assert matched_rows == result['candidate_rows'] == result['unique_candidate_accessions']
    assert source_rows == result['source_rows']
    assert ready_rows == result['ready_original_metadata_rows']
    assert coearnings_rows == result['coearnings_ready_rows']
    assert clock_errors == result['metadata_uncertainty_reasons']['acceptance_date_conflict']
    assert amendments == result['metadata_uncertainty_reasons']['amendment_requires_version_link']

    # Existing completed/failing economics are read-only. Read real SQLite rows;
    # registered links alone cannot stand in for an actual engine run.
    checkpoint = HERE.parent / 'macro_news_participation_native_20261113_v3/verification.json'
    prior = read(checkpoint)
    for path, expected in prior['source_file_hashes'].items():
        assert sha(path) == expected, path
    actual_benches = 0
    chosen = []
    for account in prior['accounts']:
        run = Path(account['run_dir'])
        assert read(run / 'state.json')['status'] == 'success'
        assert read(run / 'backtest_tool_receipt.json')['bench_record']['status'] == 'recorded'
        with sqlite3.connect((run.parents[1] / 'strategy_store.db').as_uri() + '?mode=ro', uri=True) as db:
            db.row_factory = sqlite3.Row
            rows = [dict(r) for r in db.execute('SELECT * FROM bench_history WHERE artifact_id=?',
                                               (account['artifact_id'],))]
            assert tuple(db.execute('SELECT status FROM artifacts WHERE id=?',
                                    (account['artifact_id'],)).fetchone()) == ('disabled',)
        assert rows == [account['actual_initial_bench']]
        actual_benches += 1
        if account['study'] == 'macro_news_native_20261112_v1':
            chosen.append(account)
    for account in prior['unknown_accounts']:
        run = Path(account['run_dir'])
        assert read(run / 'state.json')['status'] in {'failed', 'failure'}
        assert read(run / 'backtest_tool_receipt.json')['bench_record']['status'] == 'skipped'
        with sqlite3.connect((run.parents[1] / 'strategy_store.db').as_uri() + '?mode=ro', uri=True) as db:
            assert db.execute('SELECT COUNT(*) FROM bench_history WHERE artifact_id=?',
                              (account['artifact_id'],)).fetchone()[0] == 0
    assert len(chosen) == 4 and actual_benches == 74
    verification = dict(
        checked_at=datetime.now(timezone.utc).isoformat(),
        verified_input_dependencies=len(dependencies), independently_read_source_files=len(receipts),
        independently_read_metadata_rows=source_rows, exact_candidate_rows=matched_rows,
        exact_ready_rows=ready_rows, exact_coearnings_ready_rows=coearnings_rows,
        acceptance_date_conflicts=clock_errors, amendments_not_new_events=amendments,
        source_review_manifest_exact=True,
        previous_macro_verification=str(checkpoint), previous_macro_verification_sha256=sha(checkpoint),
        previous_source_hashes_verified=len(prior['source_file_hashes']),
        previous_actual_initial_benches_readback=actual_benches,
        previous_unknown_accounts_preserved=len(prior['unknown_accounts']),
        selected_existing_accounts=chosen, new_accounts=0, new_benches=0,
        no_claim_of_semantic_corpus_or_full_news_coverage=True,
    )
    (HERE / 'independent_verification.json').write_text(json.dumps(verification, indent=2, allow_nan=False) + '\n')
    print(f'VERIFIED:{len(receipts)}sourcefiles/{source_rows}rows/{matched_rows}candidates/{ready_rows}ready;'
          f'74existingSQLitebenches/4UNKNOWN;0newaccounts', flush=True)


if __name__ == '__main__':
    main()
