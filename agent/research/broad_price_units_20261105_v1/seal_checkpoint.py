"""Seal price-unit work while retaining all economic and paper boundaries."""
from datetime import datetime, timezone
from pathlib import Path
import json
import subprocess
from ..factor_research_campaign_20261105.freeze_broad_inputs import read, save, sha, snapshot

HERE = Path(__file__).resolve().parent
CAMPAIGN = HERE.parent / 'factor_research_campaign_20261105'


def run():
    state_path = CAMPAIGN / 'status.json'
    state = read(state_path)
    tests = read(HERE / 'test_receipt.json')
    verification = read(HERE / 'normalization_verification.json')
    inventory = read(HERE / 'inventory_verification.json')
    if tests['exit_code'] != 0 or '8 passed' not in tests['stdout'] or verification['errors'] or inventory['errors']:
        raise ValueError('Price unit checks did not pass')
    for p, expected in tests['sources'].items():
        if sha(p) != expected:
            raise ValueError('Tested code changed')
    bindings = 0
    for case in read(HERE / 'critical_cases.json')['cases']:
        for source in case['evidence']:
            if sha(source['file']) != source['sha256'] or sha(source['text_file']) != source['text_sha256']:
                raise ValueError('Critical-case evidence changed')
            text = Path(source['text_file']).read_text()
            for span in source['passages']:
                if text[span['start']:span['end']] != span['needle']:
                    raise ValueError('Critical-case passage changed')
                bindings += 1
    protected = read(HERE.parent / 'factor_combinations_20261105_v1/protected_before.json')['files']
    changed = [p for p, expected in protected.items() if sha(p) != expected]
    economic = {p: sha(p) == expected for p, expected in state['completion_receipts'].items()}
    earlier = {name: sha(state[name]['path']) == state[name]['sha256'] for name in [
        'broad_universe_source_checkpoint', 'broad_factor_input_completion', 'security_lifecycle_checkpoint']}
    if changed or not all(economic.values()) or not all(earlier.values()):
        raise ValueError('Protected or previously sealed research changed')
    command = ['/tmp/vibe-factor-repro-20261103/bin/python', str(HERE.parent / 'cross_market_promotion_20261104/status.py')]
    paper_state = json.loads(subprocess.run(command, capture_output=True, text=True, check=True).stdout)
    paper = {'alive': paper_state.get('matching_watch_process_alive', False),
        'pid': paper_state.get('pid'), 'process_command': paper_state.get('process_command'),
        'promotion': paper_state['promotion'], 'orders_enabled': paper_state['orders_enabled'],
        'validation_errors': paper_state['economic_admission'].get('validation_errors', []),
        'checked_at_utc': paper_state.get('checked_utc')}
    if paper['orders_enabled'] or paper['validation_errors']:
        raise ValueError('Existing paper state requires investigation')
    save(HERE / 'safety_check.json', {'checked_at_utc': datetime.now(timezone.utc).isoformat(),
        'protected_file_count': len(protected), 'changed_protected_files': changed,
        'prior_economic_completion_receipts_unchanged': economic, 'prior_source_checkpoints_unchanged': earlier,
        'critical_case_passages_rechecked': bindings, 'paper_status': paper,
        'new_paper_accounts_created': 0, 'orders_enabled': False})
    checkpoint = snapshot(HERE, HERE / 'checkpoint.json',
        'PRICE_UNIT_RECONSTRUCTION_VERIFIED_UNDER_SUPPLIED_HISTORY_NATIVE_ACTION_ADAPTER_PENDING')
    save(CAMPAIGN / 'status_before_price_unit_audit.json', state)
    state.update({'checked_at_utc': datetime.now(timezone.utc).isoformat(),
        'goal_status': 'ACTIVE_ECONOMIC_TARGET_NOT_YET_MET', 'old_paper_status': paper,
        'unit_tests_passed': state['unit_tests_passed'] + 8,
        'price_unit_checkpoint': checkpoint,
        'price_unit_progress': {'historical_security_labels': inventory['historical_security_labels'],
            'provider_rows_independently_verified': inventory['source_rows_verified'],
            'restored_ohlc_values_independently_recomputed': verification['counts']['price_values_recomputed'],
            'rows_with_nontrivial_price_unit_factor': verification['counts']['factor_not_one'],
            'action_candidates': 94, 'primary_original_filings': 665, 'successful_primary_exhibits': 506,
            'unavailable_optional_exhibits_retained': 1, 'manually_bound_critical_cases': 3,
            'price_unit_behavior_tests_passed': 8, 'new_economic_batches': 0,
            'source_price_units_and_full_account_admission_not_proven_by_arithmetic': True,
            'native_general_corporate_action_adapter_required': True},
        'next_work': 'Preregister a small economically complementary broad-cohort family and the common missing-data rule before observing returns. Generate historical holdings and strong-control action requirements while retaining all503 historical members in selection/missingness records. Build an isolated native adapter for required corporate actions with explicit legal facts, receivables and modeled payment clocks; preserve existing paper engines. Then perform complete costed accounts, SPY and single-factor controls, blocks and robustness. Do not use the publisher adjusted-close path with the confirmed LEN future-mark counterexample.',
    })
    state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + '\n')
    print({'checkpoint': checkpoint, 'protected_files_unchanged': len(protected),
        'old_paper_alive': paper['alive'], 'orders_enabled': paper['orders_enabled'],
        'economic_batches_unchanged': state['completed_batches'], 'candidate_combinations_unchanged': state['candidate_combinations']})


if __name__ == '__main__':
    run()
