"""Retain all native evidence and record historical replacement rejection."""
import json
import os
import sys

from common import HERE, ROOT, read, save


def main():
    out = HERE / 'runtime/main_v1'
    os.environ.update(VIBE_TRADING_HOME=str(out),
                      VIBE_TRADING_HYPOTHESES_PATH=str(out / 'hypotheses.json'),
                      VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out / 'strategy_store.db'))
    sys.path.insert(0, str(ROOT / 'agent'))
    from src.strategy_store._shared import get_store
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    from src.tools.sdm_status_tool import SdmStatusTool
    store = get_store()
    final = read(HERE / 'final_verification.json')
    final_by_key = {r['key']: r for r in final['accounts']}
    receipts = []

    def call(tool, **kwargs):
        r = json.loads(tool.execute(**kwargs))
        assert r['status'] == 'ok', r
        receipts.append({'tool': tool.name, 'arguments': kwargs, 'result': r})

    for r in read(HERE / 'verification.json')['accounts']:
        if r['name'] in {'CF100', 'CF10P'}:
            assert r['complete'] and all(v < 0 for v in r['cagr_differences'].values())
            status = 'rejected'
            reason = ('REJECT_AS_INCUMBENT_REPLACEMENT: local frozen Conservative Formula '
                      'adaptation underperforms incumbent and SPY/MTUM/QQQ at both costs. '
                      '35% maximum drawdown condition passes; no forward/OOS or IC gate used. '
                      '100-share portfolio underinvestment at10000capital is retained; '
                      'not a universal rejection of source method. No parameter rescue.')
            call(SdmStatusTool(), action='disable', artifact_id=r['artifact_id'], reason=reason)
        elif not r['complete']:
            status = 'exploring'
            if final_by_key[r['key']]['complete']:
                reason = 'SUPERSEDED_UNKNOWN: initial unsupported merger retained; repaired native run=' + final_by_key[r['key']]['run_dir']
                call(SdmStatusTool(), action='disable', artifact_id=r['artifact_id'], reason=reason)
            else:
                reason = 'UNKNOWN: ' + r['failure_reason'] + '. No full-window result inferred.'
        else:
            status = 'exploring'
            reason = 'Completed matched historical control, reconciled native account; no deployment.'
        call(UpdateHypothesisTool(), hypothesis_id=r['hypothesis_id'], status=status, invalidation_notes=reason)
        call(SdmStatusTool(), action='detail', artifact_id=r['artifact_id'])
        assert len(store.get_bench_history(r['artifact_id'])) == r['bench_rows']
        assert store.get_artifact(r['artifact_id']).approver is None
    save(out / 'final_lifecycle_receipts.json', receipts)
    save(HERE / 'lifecycle_summary.json', {
        'native_lifecycle_calls': len(receipts), 'replacement_hypotheses_rejected': 8,
        'superseded_initial_failed_accounts': 8, 'remaining_unknown_accounts': final['incomplete'],
        'bench_history_preserved': True, 'factor_stage': 'research',
        'forward_gate_used': False, 'factor_ic_gate_used': False, 'orders_submitted': 0,
    })
    print({'calls': len(receipts), 'replacement_rejections': 8, 'benches_preserved': True})


if __name__ == '__main__':
    main()
