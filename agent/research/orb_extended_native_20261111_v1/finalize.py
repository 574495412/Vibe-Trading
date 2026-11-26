"""Read-only final source, derived-input, lifecycle and artifact seal audit."""
from pathlib import Path
import sqlite3
import numpy as np
import pandas as pd
import yaml
from common import HERE, PRIOR, read, sha

def main():
    complete = read(HERE / 'completion.json')
    for name, digest in complete['files'].items():
        assert sha(HERE / name) == digest, name
    acquired = read(HERE / 'acquisition.json')
    sources = {r['symbol']: r for r in acquired['receipts']}
    frames = {}
    for symbol, row in sources.items():
        assert sha(row['path']) == row['sha256']
        frames[symbol] = pd.read_csv(row['path'], index_col=0, parse_dates=True)
        assert len(frames[symbol]) == row['rows']
    assert sha(PRIOR / 'orb_signal.py') == read(HERE / 'protocol.json')['signal_sha256']
    checked_inputs = 0
    for account in read(HERE / 'results.json')['accounts']:
        run = Path(account['run_dir'])
        assert sha(run / 'code/signal_engine.py') == read(HERE / 'protocol.json')['signal_sha256']
        if account['period'] == 'control':
            continue
        cfg = read(run / 'config.json')
        for row in yaml.safe_load((run / 'data_bridge.yaml').read_text())['sources']:
            actual = pd.read_csv(row['path'], index_col=0, parse_dates=True)
            expected = frames[row['symbol']].loc[cfg['start_date']:cfg['end_date']]
            assert actual.index.equals(expected.index)
            assert list(actual.columns) == list(expected.columns)
            np.testing.assert_allclose(actual.to_numpy(), expected.to_numpy(), rtol=0, atol=1e-12, equal_nan=True)
            checked_inputs += 1
    db = sqlite3.connect((HERE / 'runtime/monthly_accounts_v1/strategy_store.db').as_uri() + '?mode=ro', uri=True)
    summary = read(HERE / 'summary.json')
    assert db.execute('select count(*) from bench_history').fetchone()[0] == summary['actual_SQLite_benches']
    assert db.execute("select count(*) from artifacts where status != 'disabled'").fetchone()[0] == 0
    assert len(read(HERE / 'verification.json')['accounts']) + len(read(HERE / 'verification.json')['failed_accounts']) == summary['attempted_native_accounts']
    print('FINAL_SEAL_OK', len(complete['files']), 'metadata/source files;', len(sources), 'raw source hashes;', checked_inputs, 'derived monthly inputs; actual bench and disabled lifecycle', flush=True)

if __name__ == '__main__':
    main()
