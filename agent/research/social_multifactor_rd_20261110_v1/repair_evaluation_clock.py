"""Restore the prespecified HK evaluation window; retain original runs."""
from copy import deepcopy
import json
import os
import sys
from pathlib import Path
from common import HERE, ROOT, read, save, sha


def main():
    prior = HERE / 'runtime/inputs_v3'
    target = HERE / 'runtime/inputs_v4'
    target.mkdir(parents=True, exist_ok=False)
    prep = deepcopy(read(prior / 'prepared.json'))
    protocol = read(HERE / 'protocol.json')
    changes = []
    for market, inputs in prep['markets'].items():
        cfg = read(inputs['base_config'])
        previous = cfg.get('evaluation_start_date')
        cfg['evaluation_start_date'] = protocol['markets'][market]['start']
        assert cfg['start_date'] == cfg['evaluation_start_date']
        path = target / market / 'base_config.json'
        save(path, cfg)
        inputs.update(base_config=str(path), base_config_sha256=sha(path))
        changes.append({'market': market, 'previous_evaluation_start_date': previous,
                        'corrected_evaluation_start_date': cfg['evaluation_start_date']})
    save(target / 'protocol.json', protocol)
    prep['source_and_input_hashes'][str(Path(__file__))] = sha(Path(__file__))
    prep['source_and_input_hashes'][str(prior / 'prepared.json')] = sha(prior / 'prepared.json')
    save(target / 'prepared.json', prep)
    # Invalidate the truncated-window HK accounts through the native lifecycle.
    old = HERE / 'runtime/accounts_v1'
    os.environ.update(VIBE_TRADING_HOME=str(old), VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(old / 'strategy_store.db'),
                      VIBE_TRADING_HYPOTHESES_PATH=str(old / 'hypotheses.json'))
    sys.path.insert(0, str(ROOT / 'agent'))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    receipts = []
    for row in read(old / 'accounts.json'):
        if row['market'] != 'HK':
            continue
        reason = 'PROTOCOL_WINDOW_MISMATCH: inherited evaluation_start_date=2025-08-01; cannot represent frozen 2021-2026 account. Preserve original bench; exclude from primary comparison.'
        disabled = json.loads(SdmStatusTool().execute(action='disable', artifact_id=row['artifact_id'], reason=reason))
        updated = json.loads(UpdateHypothesisTool().execute(hypothesis_id=row['hypothesis_id'], status='rejected', invalidation_notes=reason))
        assert disabled['status'] == updated['status'] == 'ok'
        receipts.append({'key': row['key'], 'run_dir': row['run_dir'], 'disabled': disabled, 'hypothesis': updated})
    save(old / 'excluded_window_receipts.json', receipts)
    save(HERE / 'evaluation_clock_repair.json', {'changes': changes, 'excluded_original_hk_accounts': len(receipts),
         'primary_accounts': {'HK': 'accounts_v2 with inputs_v4', 'US': 'accounts_v1 with inputs_v3'},
         'economic_rules_changed': False, 'US_rerun_required': False, 'original_benches_preserved': True})
    print('REPAIRED', changes, flush=True)


if __name__ == '__main__':
    main()
