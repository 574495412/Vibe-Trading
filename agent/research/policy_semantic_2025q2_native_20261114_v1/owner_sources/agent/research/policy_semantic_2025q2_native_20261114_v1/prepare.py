"""Freeze the next consecutive calendar quarter before semantic review.

Only source preparation. No market data, factor, scores or account returns.
"""
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import re

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PARENT = HERE.parent / 'policy_full_corpus_native_20261113_v1'


def read(p): return json.loads(Path(p).read_text())
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(name, value):
    (HERE / name).write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n')


def main():
    assert not (HERE / 'protocol.json').exists(), 'No overwrite of frozen preparation'
    for p, h in read(PARENT / 'implementation_freeze.json')['owner_hashes'].items():
        assert sha(p) == h, p
    terminal_manifest=read(PARENT/'terminal_evidence_manifest.json')
    terminal=read(PARENT/'runtime/terminal.json')
    assert terminal['status']=='complete' and terminal['unattempted']==0
    assert terminal_manifest['all_planned_source_attempts_audited'] and terminal_manifest['source_ready_records']==5861
    manifest = read(PARENT / 'manifest.json')
    events = [e for e in manifest['events'] if '2025-04-01' <= e['filing_date'] <= '2025-06-30']
    assert len(events) == 344
    dependencies = {str(PARENT / 'manifest.json'): sha(PARENT / 'manifest.json')}
    for path in [PARENT/'terminal_evidence_manifest.json',PARENT/'terminal_audit.json',PARENT/'runtime/terminal.json']:
        dependencies[str(path)]=sha(path)
    docs, queue, packets, unknown, bodies = [], [], [], [], {}
    counts = Counter()
    for event in events:
        directory = PARENT / 'runtime/corpus' / (event['cik'] + '__' + event['accession'])
        result = read(directory / 'result.json')
        assert result['event'] == event and result.get('completed_at')
        for p in directory.iterdir():
            if p.is_file():
                digest=sha(p);assert terminal_manifest['files'].get(str(p))==digest,p
                dependencies[str(p)] = digest
        counts[result['status']] += 1
        if result['status'] != 'primary_source_ready_for_semantic_review':
            unknown.append(result)
            continue
        admission = read(directory / 'admission.json')
        digest = admission['document_sha256']
        assert digest == result['source_sha256']
        bodies[digest] = str(directory / 'primary.receipt.json')
        assert len(event['symbols']) == 1, 'Explicit multi-symbol reconciliation required'
        symbol = event['symbols'][0]
        key = event['cik'] + '__' + event['accession'] + '__' + symbol
        docs.append(dict(event_id=key, accession=event['accession'], version_id=digest[:16],
            symbol=symbol, issuer_id='cik:' + event['cik'], published_at=event['published_at'],
            available_at=event['modeled_available_at'], source_url=event['source_url'], content_sha256=digest))
        hits = read(directory / 'review_hits.json')['hits']
        if not hits: continue
        queue.append(dict(cik=event['cik'], accession=event['accession'], symbols=event['symbols'],
            directory=str(directory), hits=hits))
        text = admission['visible_text']
        # A full heading, never a bare Item-number crossreference. Retain the
        # entire remainder separately and disclose all hits outside the excerpt.
        start_match = re.search(r'Item\.?\s*8\.01\s*\.?\s*Other Events\.?', text, re.I)
        start = start_match.start() if start_match else 0
        end_match = re.search(r'Item\.?\s*9\.01\s*\.?\s*Financial Statements', text[start:], re.I)
        end = start + end_match.start() if end_match else len(text)
        excerpt = text[start:end]
        packets.append(dict(accession=event['accession'], symbols=event['symbols'],
            source_sha256=digest, full_document_fallback=start_match is None,
            review_start=start, review_end=end, review_Item8_text=excerpt,
            full_remaining_text=text[start:],
            hit_contexts_not_contained_in_review_text=[h['context'] for h in hits if h['context'] not in excerpt]))
    assert counts == {'primary_source_ready_for_semantic_review': 332, 'unknown': 12}
    assert len(queue) == len(packets) == 19 and len(docs) == 332
    save('events.json', events); save('documents.json', docs)
    save('source_receipt_paths.json', bodies); save('unknown_sources.json', unknown)
    save('review_queue.json', queue); save('reading_packets.json', packets)
    save('input_dependencies.json', dependencies)
    save('protocol.json', dict(study=HERE.name, frozen_at=datetime.now(timezone.utc).isoformat(),
        stage='Before manual semantic classification; no prices or return labels',
        scope='All2025Apr1-Jun30 calendar records; all19literal-hit documents must be reviewed',
        source_event_records=344, source_ready_records=332, source_unknown_records=12,
        review_source_documents=19, nonhit_source_records_unreviewed=313,
        review_policy='Complete visible Item8.01 plus all hit contexts; full remaining text retained; exact CIK/company relationship and qualifications',
        clock_policy='Actual review timestamp; acceptance+1h processing separately counterfactual only',
        native_owner_hashes={str(ROOT / p): sha(ROOT / p) for p in [
            'agent/backtest/loaders/issuer_event_news.py',
            'agent/backtest/loaders/issuer_policy_news.py',
            'agent/backtest/loaders/issuer_event_episodes.py']},
        new_source_requests=0, new_market_requests=0, new_factor_analysis_calls=0,
        new_accounts=0, new_benches=0, calendar_cagr=None, max_drawdown=None, goal_complete=False))
    files = sorted(p for p in HERE.iterdir() if p.is_file())
    save('preparation_manifest.json', dict(files={str(p): sha(p) for p in files}))
    print('FROZEN', dict(counts), 'review', len(queue), 'source_files', len(dependencies), flush=True)


if __name__ == '__main__': main()
