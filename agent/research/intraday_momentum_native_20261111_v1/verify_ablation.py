"""Audit the eight supporting native controls without changing primary results."""
from copy import deepcopy
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import sys
from common import HERE, ROOT, read, save, sha


def main():
    child = HERE / 'ablation'; batch = child / 'runtime/accounts_v1'
    prep = read(child / 'runtime/inputs_v1/prepared.json'); protocol = read(child / 'protocol.json')
    manifest = read(batch / 'batch_manifest.json')
    assert sha(child / 'protocol.json') == prep['protocol_sha256']
    for path, digest in {**prep['source_and_input_hashes'], **manifest['source_hashes']}.items(): assert sha(path) == digest, path
    for value in prep['markets'].values():
        for path, digest in value['input_hashes'].items(): assert sha(path) == digest, path
    cases = read(batch / 'accounts.json'); assert len(cases) == 8 and all(r['status'] == 'ok' for r in cases)
    spec = importlib.util.spec_from_file_location('ablation_cash_audit', child / 'audit_cash.py')
    audit = importlib.util.module_from_spec(spec); spec.loader.exec_module(audit)
    rows = []
    with sqlite3.connect((batch / 'strategy_store.db').as_uri() + '?mode=ro', uri=True) as db:
        db.row_factory = sqlite3.Row
        for row in cases:
            rows.append(audit.audit_account(row, prep['markets'][row['market']], protocol, db))
        assert db.execute('select count(*) from bench_history').fetchone()[0] == 8
    primary = read(HERE / 'results.json')['accounts']; comparisons = []
    for row in rows:
        parent = next(r for r in primary if r['market'] == row['market'] and r['policy'] == 'day3' and r['cost'] == row['cost'] and r['claim'] == row['claim'])
        comparisons.append({'market': row['market'], 'cost': row['cost'], 'claim': row['claim'],
            'day3_minus_defensive2_cagr': parent['calendar_cagr'] - row['calendar_cagr'],
            'day3_minus_defensive2_drawdown': parent['max_drawdown'] - row['max_drawdown']})
    os.environ.update(VIBE_TRADING_HOME=str(batch), VIBE_TRADING_HYPOTHESES_PATH=str(batch / 'hypotheses.json'),
                      VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(batch / 'strategy_store.db'))
    sys.path.insert(0, str(ROOT / 'agent'))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.strategy_store._shared import get_store
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    assert get_store().db_path.resolve() == batch / 'strategy_store.db'
    receipts = []
    for row in cases:
        reason = 'Post-result supporting attribution ablation, not a new primary candidate or independent validation'
        disabled = json.loads(SdmStatusTool().execute(action='disable', artifact_id=row['artifact_id'], reason=reason))
        state = json.loads(UpdateHypothesisTool().execute(hypothesis_id=row['hypothesis_id'], status='exploring', invalidation_notes=reason))
        assert disabled['status'] == state['status'] == 'ok'
        receipts.append({'key': row['key'], 'disable': disabled, 'hypothesis': state})
    for row in read(batch / 'factor_registration.json')['factors']:
        result = json.loads(SdmStatusTool().execute(action='disable', artifact_id=row['artifact_id'], reason='Supporting diagnostic registration only'))
        assert result['status'] == 'ok'; receipts.append(result)
    save(batch / 'evaluation_receipts.json', receipts)
    with sqlite3.connect((batch / 'strategy_store.db').as_uri() + '?mode=ro', uri=True) as db:
        assert db.execute('select count(*) from artifacts where disabled_at is null').fetchone()[0] == 0
    save(child / 'results.json', {'role': 'Supporting ablation after primary outcomes seen; not independent OOS or changed primary gate',
        'accounts': rows, 'comparisons': comparisons,
        'verification': {'actual_bench': 8, 'equity_rows': sum(r['equity_rows'] for r in rows), 'fills': sum(r['fill_count'] for r in rows),
            'target_cells': sum(r['target_cells_checked'] for r in rows), 'maximum_nav_error': max(r['max_nav_error'] for r in rows),
            'maximum_cash_error': max(r['max_cash_error'] for r in rows)},
        'source_hashes': {str(p): sha(p) for p in [Path(__file__), child / 'protocol.json', HERE / 'results.json']},
        'orders_submitted': 0, 'services_changed': 0, 'independent_oos': False, 'production_eligible': False})
    print('SUPPORTING_ABLATION_AUDITED', 8, comparisons, flush=True)


if __name__ == '__main__': main()
