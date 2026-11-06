"""Record this adaptation's historical rejection without deleting evidence."""
import json
import os
import sys

from common import HERE, ROOT, read, save


def main():
    out = HERE / 'runtime' / 'main_v1'
    os.environ.update(
        VIBE_TRADING_HOME=str(out),
        VIBE_TRADING_HYPOTHESES_PATH=str(out / 'hypotheses.json'),
        VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out / 'strategy_store.db'),
    )
    sys.path.insert(0, str(ROOT / 'agent'))
    from src.strategy_store._shared import get_store
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    from src.tools.sdm_status_tool import SdmStatusTool

    store = get_store()
    receipts = []

    def call(tool, **kwargs):
        result = json.loads(tool.execute(**kwargs))
        assert result['status'] == 'ok', result
        receipts.append({'tool': tool.name, 'arguments': kwargs, 'result': result})

    rows = read(HERE / 'verification.json')['accounts']
    for row in rows:
        if row['name'] == 'SUE':
            status = 'rejected'
            reason = (
                'REJECT_AS_INCUMBENT_REPLACEMENT: frozen SEC/fixed-universe SUE '
                'adaptation has lower calendar CAGR than INCUMBENT, SPY, MTUM and '
                'QQQ under both frozen costs and receivable scenarios, despite '
                'passing the user 35% drawdown constraint. It beats matched-pool '
                'M12; this does not reject the original source or all SUE uses. '
                'No forward/OOS gate applied; retain all benches and factor code.'
            )
            call(SdmStatusTool(), action='disable', artifact_id=row['artifact_id'], reason=reason)
        elif not row['complete']:
            status = 'exploring'
            reason = 'UNKNOWN: ' + row['failure_reason'] + '. No complete return inferred.'
        else:
            status = 'exploring'
            reason = (
                'Completed historical control; native NAV, cash, fills and targets '
                'reconciled. Historical ranking only, no service or order change.'
            )
        call(UpdateHypothesisTool(), hypothesis_id=row['hypothesis_id'],
             status=status, invalidation_notes=reason)
        call(SdmStatusTool(), action='detail', artifact_id=row['artifact_id'])
        assert len(store.get_bench_history(row['artifact_id'])) == row['bench_rows']
        assert store.get_artifact(row['artifact_id']).approver is None

    save(out / 'final_lifecycle_receipts.json', receipts)
    summary = {
        'native_lifecycle_calls': len(receipts),
        'sue_replacement_hypotheses_rejected': 4,
        'unknown_control_accounts_retained': 4,
        'bench_history_preserved': True,
        'factor_stage': 'research',
        'factor_ic_gate_used_for_rejection': False,
        'forward_gate_used_for_rejection': False,
        'orders_submitted': 0,
    }
    save(HERE / 'lifecycle_summary.json', summary)
    print(json.dumps(summary))


if __name__ == '__main__':
    main()
