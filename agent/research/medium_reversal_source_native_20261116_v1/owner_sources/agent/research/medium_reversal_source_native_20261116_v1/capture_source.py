"""Capture and natively ingest pinned medium/long reversal source definitions."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib, urllib.request, os, json
import pandas as pd
from common import HERE, read, save, sha

COMMIT = '9f053398c4995651d822e90d81526d0644c6f3e5'


def blob(body):
    return hashlib.sha1(b'blob ' + str(len(body)).encode() + b'\0' + body).hexdigest()


def main():
    assert not (HERE / 'source_receipts.json').exists()
    old = HERE.parent / 'size_price_source_native_20261116_v1/references'
    tree = read(old / 'github_tree.json')
    assert not tree.get('truncated')
    known = {row['path']: row['sha'] for row in tree['tree']}
    paths = [f'Signals/{folder}/Predictors/{name}.{ext}' for folder, ext in
             [('pyCode', 'py'), ('LegacyStataCode', 'do')] for name in ['MRreversal', 'LRreversal']]
    save(HERE / 'source_capture_plan.json', dict(frozen_at=datetime.now(timezone.utc).isoformat(),
         commit=COMMIT, requests=paths, retries=0, before_new_features_or_outcomes=True))
    out = HERE / 'references'
    out.mkdir()
    receipts = []
    for relative in paths:
        url = f'https://raw.githubusercontent.com/OpenSourceAP/CrossSection/{COMMIT}/{relative}'
        try:
            with urllib.request.urlopen(url, timeout=40) as response:
                body, status = response.read(), response.status
            assert blob(body) == known[relative]
            target = out / Path(relative).name
            target.write_bytes(body)
            receipts.append(dict(url=url, status=status, path=str(target), sha256=sha(target),
                                 git_blob_sha=blob(body), expected_git_blob_sha=known[relative], retries=0))
        except Exception as exc:
            receipts.append(dict(url=url, error=repr(exc), retries=0))
            save(HERE / 'source_receipts.json', receipts)
            raise
    for name in ['SignalDoc.csv', 'LICENSE', 'github_tree.json']:
        target = out / name
        target.write_bytes((old / name).read_bytes())
        receipts.append(dict(path=str(target), sha256=sha(target), reused_from=str(old / name), new_HTTP=False))
    save(HERE / 'source_receipts.json', receipts)
    doc = pd.read_csv(out / 'SignalDoc.csv')
    texts = [(Path(path).name, (out / Path(path).name).read_text()) for path in paths]
    for name in ['MRreversal', 'LRreversal']:
        row = doc.loc[doc.Acronym.eq(name)]
        assert len(row) == 1 and row.iloc[0]['Sign'] == -1 and row.iloc[0]['Cat.Signal'] == 'Predictor'
        texts.append(('SignalDoc_' + name, row.to_csv(index=False)))
    texts.append(('LICENSE', (out / 'LICENSE').read_text()))
    os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS'] = str(HERE)
    from src.config.accessor import reset_env_config
    from src.tools.doc_reader_tool import DocReaderTool
    reset_env_config()
    docs = []
    for name, text in texts:
        for start in range(0, len(text), 12000):
            target = out / f'{name}_{start // 12000}.txt'
            target.write_text(text[start:start + 12000])
            result = json.loads(DocReaderTool().execute(file_path=str(target)))
            assert result['status'] == 'ok' and not result['truncated']
            docs.append(result)
    save(HERE / 'native_source_readback.json', docs)
    save(HERE / 'source_admission.json', dict(commit=COMMIT, new_HTTP200=4, reused_sources=3,
         full_paper_read=False, source='DeBondtThaler1985viaPinnedOpenSourceAP',
         MR=dict(formula='negativecompoundedreturnsatexactmonthlags13..18', source_quality='2_likely/3_distant',
                 source_period='June12month', local_change='strict6knownreturns;noobserved-missing-as-zero'),
         LR=dict(formula='negativecompoundedreturnsatexactmonthlags13..36',
                 proposed_disposition='Verify exact existingMomRev continuous component;no second Registry definition or FA'),
         native_DocReader_calls=len(docs), source_code_imported_or_executed=False,
         license='GPL2readonlyreference;independentmathematics'))
    print('CAPTURED_MEDIUM_REVERSAL', len(receipts), len(docs), flush=True)


if __name__ == '__main__':
    main()
