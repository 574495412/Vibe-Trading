"""Freeze the ten clock-selected source cases before semantic review."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json

from backtest.loaders.source_archive import read_capture_bytes
from backtest.loaders.issuer_policy_news import _text

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PARENT = HERE.with_name('repurchase_calendar_native_20261114_v2')
CORPUS = HERE.with_name('policy_full_corpus_native_20261113_v1')


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(name, value):
    (HERE / name).write_text(json.dumps(value, indent=2, allow_nan=False)+'\n')


def main():
    assert not (HERE / 'protocol.json').exists()
    frontier = read(PARENT / 'potential_source_review_frontier.json')
    assert frontier['queued_sources'] == 10
    for path, digest in read(PARENT / 'evidence_manifest.json')['files'].items():
        assert sha(path) == digest, path
    metadata = {e['cik']+'__'+e['accession']: e for e in read(CORPUS / 'manifest.json')['events']}
    cases = []
    hashes = {str(PARENT / n): sha(PARENT / n) for n in
              ['evidence_manifest.json', 'potential_source_review_frontier.json', 'context.json']}
    for item in frontier['queue']:
        directory = CORPUS / 'runtime/corpus' / item['source_id']
        result = read(directory / 'result.json')
        event = metadata[item['source_id']]
        cases.append(dict(**item, event=event, original_result_status=result['status'],
                          original_reason=result.get('reason'), source_directory=str(directory)))
        for name in ['result.json', 'primary.receipt.json', 'header.receipt.json']:
            assert (directory / name).exists()
            hashes[str(directory / name)] = sha(directory / name)
    owners = [Path(__file__).resolve(), ROOT / 'agent/backtest/loaders/issuer_policy_news.py',
              ROOT / 'agent/backtest/loaders/sec_policy_documents.py',
              ROOT / 'agent/backtest/loaders/repurchase_calendar.py']
    hashes.update({str(p): sha(p) for p in owners})
    save('protocol.json', dict(frozen_at=datetime.now(timezone.utc).isoformat(),
         stage='Before new semantic review,classification,clock projection or account economics',
         queue_selection='Exactly the ten frozen parent potential conflicts;all250 notices, no price/fill/return selection.',
         scope='Read full native visible primary text for all ten;linked exhibits not read or implied. One prior rejected document remains unadmitted until native format validation succeeds.',
         semantic_contract='Issuer-equity authorization notice stream only. Distinguish current authorization,existing-plan execution,debt/other instrument transactions,and unrelated disclosures. Unknowns retained. Negative review is scoped to these bytes,not absence of company news.',
         clocks='Actual 2026 source-review clocks immutable;source+1h copies only in explicit counterfactual projections.',
         method='Source semantic completion;no allocation,entry/exit,sizing,cost,pool,window or unknown-stop changes. Preserve both old native failures.',
         no_rescue='No symbol/window/weight/sign/threshold edits or suppressing contradictions. New current-authorizations if found must be explicitly versioned and not silently called exclusions.',
         cases=cases, hashes=hashes, new_HTTP=0, new_market_data=0,
         new_dividend_data=0, new_corporate_action_data=0, new_accounts=0,
         new_factor_analysis_calls=0, orders=0, goal_complete=False))
    texts = []
    for case in cases:
        directory = Path(case['source_directory'])
        receipt = read(directory / 'primary.receipt.json')
        assert receipt['status_code'] == 200 and receipt['complete']
        assert receipt['url'] == receipt['returned_url'] == case['event']['source_url']
        raw = read_capture_bytes(receipt)
        text = _text(raw)
        admission = directory / 'admission.json'
        if admission.exists():
            proof = read(admission)
            assert proof['visible_text'] == text
            assert proof['document_sha256'] == hashlib.sha256(raw).hexdigest()
        texts.append(dict(source_id=case['source_id'], symbol=case['symbol'],
                          content_sha256=hashlib.sha256(raw).hexdigest(),
                          visible_text=text, full_visible_characters=len(text),
                          native_primary_admitted=admission.exists()))
    save('source_texts.json', texts)
    for path, digest in hashes.items():
        assert sha(path) == digest, path
    print('FROZEN10 source cases;',sum(r['full_visible_characters'] for r in texts),'visible characters;0HTTP')


if __name__ == '__main__':
    main()
