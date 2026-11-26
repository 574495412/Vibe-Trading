"""Pin EG and reuse exact mature support source;never execute upstream code."""
from datetime import datetime, timezone
import urllib.request, os, json, ast
from common import HERE, read, save, sha

COMMIT = '00af0d4ce30c184a212203c3dcb2cb76a820f925'


def main():
    assert not (HERE / 'source_receipts.json').exists()
    old = HERE.parent / 'pamr_allocation_native_20261116_v1'
    receipts = {row['url'].split(COMMIT + '/')[1]: row for row in read(old / 'source_receipts.json')}
    save(HERE / 'source_capture_plan.json', dict(frozen_at=datetime.now(timezone.utc).isoformat(),
         commit=COMMIT, new_file='universal/algos/eg.py', retries=0,
         reused=['universal/algo.py', 'LICENSE', 'README.md', 'pyproject.toml'],
         before_new_allocation_or_account_outcomes=True))
    out = HERE / 'references'
    out.mkdir()
    rows = []
    relative = 'universal/algos/eg.py'
    url = f'https://raw.githubusercontent.com/Marigold/universal-portfolios/{COMMIT}/{relative}'
    try:
        with urllib.request.urlopen(url, timeout=40) as response:
            body, status = response.read(), response.status
        target = out / 'eg.py'
        target.write_bytes(body)
        rows.append(dict(url=url, path=str(target), sha256=sha(target), status=status,
                         bytes=len(body), retries=0, captured_at=datetime.now(timezone.utc).isoformat(), new_HTTP=True))
    except Exception as exc:
        rows.append(dict(url=url, error=repr(exc), retries=0))
        save(HERE / 'source_receipts.json', rows)
        raise
    for relative in ['universal/algo.py', 'LICENSE', 'README.md', 'pyproject.toml']:
        prior = receipts[relative]
        assert sha(prior['path']) == prior['sha256']
        target = out / relative.split('/')[-1]
        from pathlib import Path
        target.write_bytes(Path(prior['path']).read_bytes())
        rows.append(dict(url=prior['url'], path=str(target), sha256=sha(target),
                         reused_from=prior['path'], new_HTTP=False))
    save(HERE / 'source_receipts.json', rows)
    os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS'] = str(HERE)
    from src.config.accessor import reset_env_config
    from src.tools.doc_reader_tool import DocReaderTool
    reset_env_config()
    texts = [(name, (out / filename).read_text()) for name, filename in
             [('eg_full', 'eg.py'), ('LICENSE', 'LICENSE'), ('README', 'README.md'), ('pyproject', 'pyproject.toml')]]
    texts.append(('Algo_header', (out/'algo.py').read_text().split('    def weights(')[0]))
    for filename, names in [('algo.py', {'_step_through', '_convert_prices', 'weights'})]:
        source = (out / filename).read_text()
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.FunctionDef) and node.name in names:
                texts.append((filename + '_' + node.name, ast.get_source_segment(source, node)))
    docs = []
    for name, text in texts:
        for start in range(0, len(text), 12000):
            target = out / f'{name}_{start // 12000}.txt'
            target.write_text(text[start:start + 12000])
            result = json.loads(DocReaderTool().execute(file_path=str(target)))
            assert result['status'] == 'ok' and not result['truncated']
            docs.append(result)
    save(HERE / 'native_document_readback.json', docs)
    save(HERE / 'source_metadata.json', dict(commit=COMMIT, version='0.4.17',
         license='FMIT FeedbackMIT,read-only mathematical reference', full_paper_read=False,
         formula='normalize(b_i*exp(eta*x_i/(b*x)));exactzero_reference_mass_remainszero',
         eta=.05, inherited_PRICE_TYPE='ratio', inherited_REPLACE_MISSING=False,
         native_DocReader_calls=len(docs), new_HTTP200=1, reused_sources=4,
         source_code_imported_or_executed=False))
    print('CAPTURED_EG', len(rows), len(docs), flush=True)


if __name__ == '__main__':
    main()
