"""Keep research outcomes in the isolated native lifecycle, disabled for use."""
import argparse
import json
import os
from pathlib import Path
import sys
from common import HERE, ROOT, read, save


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--batch', required=True)
    batch = Path(parser.parse_args().batch).resolve()
    os.environ.update(VIBE_TRADING_HOME=str(batch), VIBE_TRADING_HYPOTHESES_PATH=str(batch / 'hypotheses.json'),
                      VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(batch / 'strategy_store.db'))
    sys.path.insert(0, str(ROOT / 'agent'))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.strategy_store._shared import get_store
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    assert get_store().db_path.resolve() == batch / 'strategy_store.db'
    results = read(HERE / 'results.json'); receipts = []
    for row in read(batch / 'accounts.json'):
        decision = results['decisions'].get(row['market'] + '_' + row['policy'])
        status = 'exploring' if decision is None or decision['historical_candidate'] else 'rejected'
        reason = 'Frozen intraday-momentum multifactor research; all failed/conditional evidence retained; no independent OOS or execution admission'
        disabled = json.loads(SdmStatusTool().execute(action='disable', artifact_id=row['artifact_id'], reason=reason))
        updated = json.loads(UpdateHypothesisTool().execute(hypothesis_id=row['hypothesis_id'], status=status, invalidation_notes=reason))
        assert disabled['status'] == updated['status'] == 'ok'
        receipts.append({'key': row['key'], 'disabled': disabled, 'hypothesis': updated})
    factors = []
    for row in read(batch / 'factor_registration.json')['factors']:
        result = json.loads(SdmStatusTool().execute(action='disable', artifact_id=row['artifact_id'], reason='Unpromoted intraday-momentum diagnostic; complete IC/group evidence retained'))
        assert result['status'] == 'ok'; factors.append(result)
    save(batch / 'evaluation_receipts.json', {'strategies': receipts, 'factors': factors, 'isolated_store': str(get_store().db_path)})


if __name__ == '__main__':
    main()
