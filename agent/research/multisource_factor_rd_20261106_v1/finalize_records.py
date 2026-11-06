"""Retain native benches and reject failed frozen research through native APIs."""
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / 'agent'))


def main():
    out = HERE / 'runtime/main_v1'
    os.environ.update(VIBE_TRADING_HOME=str(out), VIBE_TRADING_HYPOTHESES_PATH=str(out / 'hypotheses.json'), VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out / 'strategy_store.db'))
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.strategy_store._shared import get_store

    store = get_store()
    receipts = []

    def call(tool, **kwargs):
        result = json.loads(tool.execute(**kwargs))
        assert result['status'] == 'ok', result
        receipts.append({'tool': tool.name, 'arguments': kwargs, 'result': result})

    factors = json.loads((HERE / 'factor_results.json').read_text())
    rows = json.loads((HERE / 'verification_main_v1.json').read_text())['accounts']
    assert len(rows) == 36
    for name, factor in factors.items():
        stats = factor['result']
        passed = stats['ic_mean'] > .03 and stats['ir'] > .5 and stats['ic_positive_ratio'] > .55
        assert not passed, 'Reassess lifecycle if a factor meets its frozen gate'
        reason = f"Frozen factor gate failed: IC={stats['ic_mean']}, IR={stats['ir']}, positive={stats['ic_positive_ratio']}. Signed hypothesis retained."
        if factor['duplicate']:
            reason += ' Duplicate of matched component at frozen abs rank correlation >.99; diagnostic only.'
        call(SdmStatusTool(), action='disable', artifact_id=factor['artifact_id'], reason=reason)
    for row in rows:
        if row['name'] in ('HQM', 'CLENOW90', 'DBETA80'):
            status = 'rejected'
            reason = 'REJECT: frozen factor stability gate failed; no sign/window/weight rescue. '
            if row['name'] == 'CLENOW90':
                reason += 'Pre-result component duplicate; not independent new alpha. '
            reason += 'Account: ' + ('complete reconciled historical diagnostic.' if row['complete'] else 'UNKNOWN: ' + row['failure_reason'])
            call(SdmStatusTool(), action='disable', artifact_id=row['artifact_id'], reason=reason)
        else:
            status = 'exploring'
            reason = ('Historical matched/benchmark control, not new alpha or independent OOS.' if row['complete'] else 'UNKNOWN: ' + row['failure_reason'])
        call(UpdateHypothesisTool(), hypothesis_id=row['hypothesis_id'], status=status, invalidation_notes=reason)
        call(SdmStatusTool(), action='detail', artifact_id=row['artifact_id'])
        assert store.get_artifact(row['artifact_id']).approver is None
        assert len(store.get_bench_history(row['artifact_id'])) == row['bench_rows']
    (out / 'factor_results.json').write_text(json.dumps(factors, indent=2) + '\n')
    (out / 'final_lifecycle_receipts.json').write_text(json.dumps(receipts, indent=2, ensure_ascii=False) + '\n')
    print(json.dumps({'native_lifecycle_calls': len(receipts), 'bench_history_preserved': True}))


if __name__ == '__main__':
    main()
