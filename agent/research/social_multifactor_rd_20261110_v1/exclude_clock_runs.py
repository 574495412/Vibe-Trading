"""Preserve and disable native runs that fail the frozen clock contract."""
import argparse
import json
import os
from pathlib import Path
import sys
from common import HERE, ROOT, read, save


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--batch', required=True)
    args = p.parse_args()
    batch = (HERE / 'runtime' / args.batch).resolve()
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
    for row in read(batch / 'accounts.json'):
        reason = 'PROTOCOL_SIGNAL_CLOCK_MISMATCH: first prior-session decision was excluded by load start; v1 HK also inherited short evaluation window. Preserve bench, exclude primary economics, correct original frozen clock only.'
        disabled = json.loads(SdmStatusTool().execute(action='disable', artifact_id=row['artifact_id'], reason=reason))
        updated = json.loads(UpdateHypothesisTool().execute(hypothesis_id=row['hypothesis_id'], status='rejected', invalidation_notes=reason))
        assert disabled['status'] == updated['status'] == 'ok'
        receipts.append({'key': row['key'], 'run_dir': row['run_dir'], 'reason': reason, 'disabled': disabled, 'hypothesis': updated})
    factor = read(batch / 'factor_registration.json')
    disabled = json.loads(SdmStatusTool().execute(action='disable', artifact_id=factor['artifact_id'], reason='Unpromoted research factor; clock-invalid strategy accounts do not establish economics'))
    assert disabled['status'] == 'ok'
    save(batch / 'excluded_signal_clock_receipts.json', {'strategies': receipts, 'factor': disabled})


if __name__ == '__main__':
    main()
