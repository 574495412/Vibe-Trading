"""Use native lifecycle APIs to retain this failed allocation hypothesis."""
import json, os
from common import HERE, read, save


def main():
    result = read(HERE / 'native_results.json')
    assert result['completed_accounts'] == result['actual_initial_benches'] == 4
    assert not any(r['meets_50_25'] for r in result['accounts']), 'Candidate meets historical goal;requires separate acceptance review'
    out = HERE / 'runtime/accounts'
    os.environ.update(VIBE_TRADING_HOME=str(out),
        VIBE_TRADING_HYPOTHESES_PATH=str(out/'hypotheses.json'),
        VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out/'strategy_store.db'))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    receipts = []
    for row in result['accounts']:
        note = ('Current50%calendarCAGR/25%DD goal failed;original baseline remains retained reference. '
                if row['policy'] == 'baseline' else
                'Frozen source single-expert ANTICOR monthly selected-stock adaptation economically rejected. '
                'This does not reject all ANTICOR,source dailyfixeduniverse or paper Anticor or ensemble results. ')
        note += (f"Actual native run={row['run_dir']}, calendar_CAGR={row['calendar_cagr']}, "
                 f"max_drawdown={row['max_drawdown']}. No sourceparameter/history/weight/budget/fee rescue;"
                 'retain source/current-vintage/OOS limits;research only,not deployment.')
        receipt = json.loads(UpdateHypothesisTool().execute(
            hypothesis_id=row['hypothesis_id'], status='rejected', invalidation_notes=note))
        assert receipt['status'] == 'ok'
        receipts.append(receipt)
    save(HERE / 'hypothesis_closure_receipts.json', receipts)
    print('NATIVE_ANTICOR_HYPOTHESES_REJECTED', len(receipts), flush=True)


if __name__ == '__main__':
    main()
