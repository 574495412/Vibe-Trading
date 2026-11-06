"""Close repaired controls through the native lifecycle, preserving benches."""
import json
import os
import sys

from common import HERE, ROOT, read, save


def main():
    out = HERE / 'runtime/merger_repair_v2'
    os.environ.update(VIBE_TRADING_HOME=str(out),
                      VIBE_TRADING_HYPOTHESES_PATH=str(out / 'hypotheses.json'),
                      VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out / 'strategy_store.db'))
    sys.path.insert(0, str(ROOT / 'agent'))
    from src.strategy_store._shared import get_store
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    from src.tools.sdm_status_tool import SdmStatusTool
    store = get_store()
    receipts = []
    for row in read(HERE / 'final_verification.json')['repair_results']:
        assert row['complete']
        result = json.loads(UpdateHypothesisTool().execute(
            hypothesis_id=row['hypothesis_id'], status='exploring',
            invalidation_notes='Completed matched component control after source-defined merger repair; native NAV/cash reconciled. Historical result only, not deployment.'))
        assert result['status'] == 'ok', result
        receipts.append(result)
        detail = json.loads(SdmStatusTool().execute(action='detail', artifact_id=row['artifact_id']))
        assert detail['status'] == 'ok', detail
        receipts.append(detail)
        assert len(store.get_bench_history(row['artifact_id'])) == 1
        assert store.get_artifact(row['artifact_id']).approver is None
    save(out / 'final_lifecycle_receipts.json', receipts)
    summary = read(HERE / 'lifecycle_summary.json')
    summary['initial_batch_lifecycle_calls'] = 96
    summary['repair_batch_lifecycle_calls'] = len(receipts)
    summary['native_lifecycle_calls'] = 96 + len(receipts)
    save(HERE / 'lifecycle_summary.json', summary)
    print(summary)


if __name__ == '__main__':
    main()
