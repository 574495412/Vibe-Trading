"""Apply research outcomes in one fresh process per isolated native store."""
import argparse
import json
import os
from pathlib import Path
import sys
from common import HERE, ROOT, read, save


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--batch', required=True)
    parser.add_argument('--market', required=True)
    args = parser.parse_args()
    batch = Path(args.batch).resolve()
    os.environ.update(VIBE_TRADING_HOME=str(batch), VIBE_TRADING_HYPOTHESES_PATH=str(batch / 'hypotheses.json'),
                      VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(batch / 'strategy_store.db'))
    sys.path.insert(0, str(ROOT / 'agent'))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.strategy_store._shared import get_store
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    assert get_store().db_path.resolve() == batch / 'strategy_store.db'
    results = read(HERE / 'results.json')
    receipts = []
    for row in read(batch / 'accounts.json'):
        if args.market != 'ALL' and row['market'] != args.market:
            continue
        reason = 'Research only: preserve failed/conditional historical evidence, no independent OOS or deployment eligibility'
        decision = results['decisions'].get(row['market'] + '_' + row['policy'])
        status = 'exploring' if decision is None or decision['historical_candidate'] else 'rejected'
        disabled = json.loads(SdmStatusTool().execute(action='disable', artifact_id=row['artifact_id'], reason=reason))
        updated = json.loads(UpdateHypothesisTool().execute(hypothesis_id=row['hypothesis_id'], status=status, invalidation_notes=reason))
        assert disabled['status'] == updated['status'] == 'ok', (disabled, updated)
        receipts.append({'key': row['key'], 'disabled': disabled, 'hypothesis': updated})
    factor = read(batch / 'factor_registration.json')
    disabled = json.loads(SdmStatusTool().execute(action='disable', artifact_id=factor['artifact_id'], reason='Unpromoted research characteristic; predictive diagnostics and all failures retained'))
    assert disabled['status'] == 'ok'
    save(batch / 'evaluation_receipts.json', {'strategies': receipts, 'factor': disabled, 'isolated_store': str(get_store().db_path)})


if __name__ == '__main__':
    main()
