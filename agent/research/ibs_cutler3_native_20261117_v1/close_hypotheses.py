"""Close this six-account research cohort using the owning hypothesis API."""
import json, os
from common import HERE, read, save


def main():
    result = read(HERE / 'native_results.json')
    assert result['completed_accounts'] == result['actual_initial_benches'] == 6
    assert not any(row['meets_50_25'] for row in result['accounts'])
    out = HERE / 'runtime/accounts'
    os.environ.update(VIBE_TRADING_HOME=str(out),
                      VIBE_TRADING_HYPOTHESES_PATH=str(out / 'hypotheses.json'),
                      VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out / 'strategy_store.db'))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    receipts = []
    for row in result['accounts']:
        note = ('Current 50% calendar CAGR / 25% drawdown goal failed. '
                'Original baseline remains a retained reference, not invalidated globally. '
                if row['policy'] == 'baseline' else
                'Frozen US-stock/next-open Paper-A adaptation is economically rejected. '
                'This does not reject the paper ETF/same-close result. ')
        note += (f"Actual native account {row['run_dir']}; calendar_CAGR="
                 f"{row['calendar_cagr']}; max_drawdown={row['max_drawdown']}. "
                 'No post-result sign, threshold, state, market, window or cost rescue; '
                 'all account and source limits retained. Not deployment.')
        receipt = json.loads(UpdateHypothesisTool().execute(
            hypothesis_id=row['hypothesis_id'], status='rejected',
            invalidation_notes=note))
        assert receipt['status'] == 'ok', receipt
        receipts.append(receipt)
    save(HERE / 'hypothesis_closure_receipts.json', receipts)
    print('NATIVE_IBS_HYPOTHESES_CLOSED', len(receipts), flush=True)


if __name__ == '__main__':
    main()
