"""Record the sealed valuation inputs and return-first family, preserving history."""
from datetime import datetime, timezone
from pathlib import Path
from .record_execution_and_components import read, save, sha

HERE = Path(__file__).resolve().parent


def run():
    base = HERE.parent / 'cash_yield_combinations_20261105_v1'
    receipt_path = base / 'screen_completion.json'
    assert sha(receipt_path) == 'ddf818bd5a471631feed20f1127f1b583508a8b6b7a2c99b290a5bd56b18b182'
    receipt = read(receipt_path)
    assert all(sha(p) == h for p, h in receipt['files'].items())
    inputs = HERE.parent / 'reported_shares_inputs_20261105_v1/input_completion.json'
    assert sha(inputs) == 'c11480081dad16abbe4bfeb93a19f4f3354618e9c43dd85636c61eb812604a0d'
    state = read(HERE / 'status.json')
    assert state['candidate_combinations'] == 21 and 'cash_yield_screen' not in state
    save(HERE / 'before_cash_yield_screen_status.json', state)
    state.update(checked_at_utc=datetime.now(timezone.utc).isoformat(),
        goal_status='ACTIVE_ECONOMIC_TARGET_NOT_YET_MET', goal_service_status_at_last_check='active',
        candidate_combinations=state['candidate_combinations'] + 2,
        pending_registered_combinations=0,
        completed_costed_screen_families=state['completed_costed_screen_families'] + 1,
        unit_tests_passed=state['unit_tests_passed'] + 17,
        additional_complete_screen_scenarios=state['additional_complete_screen_scenarios'] + receipt['completed_model_scenarios'],
        additional_incomplete_screen_attempts=state['additional_incomplete_screen_attempts'] + receipt['preserved_incomplete_attempts'],
        additional_screen_daily_states_verified=state['additional_screen_daily_states_verified'] + receipt['daily_states_independently_checked_including_prefixes'],
        additional_screen_fills_verified=state['additional_screen_fills_verified'] + receipt['ordinary_model_fills_independently_checked_including_prefixes'],
        old_paper_status=read(base / 'paper_state_at_screen_completion.json'),
        reported_share_valuation_inputs={'path': str(inputs), 'sha256': sha(inputs),
            'new_valuation_inputs': 2, 'share_states_verified': 22410,
            'market_proxies_verified': 20494, 'yield_values_or_unknowns_verified': 44820,
            'OCFY_coverage_of22500': 19379, 'FCFY_coverage_of22500': 12842, 'new_combinations': 0},
        cash_yield_screen={'path': str(receipt_path), 'sha256': sha(receipt_path),
            'candidates_rejected': 2, 'target_vectors_verified': 720, 'target_weights_verified': 363600,
            'completed_model_scenarios': 56, 'preserved_incomplete_attempts': 32,
            'new_paper_accounts': 0, 'prospective_return_first_gate': True,
            'older_failure_contracts_rewritten': False},
        next_work='Both new cash-yield combinations failed SPY under prospectively relaxed return-first gates. Preserve all23candidate results without retuning. Investigate quarterly earnings-change information with original disclosure clocks and explicit missing quarters before registering a finite new combination family; no new quarterly candidate is yet registered. Optional equal-weight/capitalization attribution remains incomplete and cannot be claimed. Native validation and separate paper observation follow only a competitive economic candidate.',
        recording_code=str(Path(__file__).resolve()), recording_code_sha256=sha(__file__))
    (HERE / 'status.json').write_text(__import__('json').dumps(state, indent=2, ensure_ascii=False) + '\n')
    print({k: state[k] for k in ['goal_status', 'candidate_combinations', 'pending_registered_combinations',
        'completed_costed_screen_families', 'additional_complete_screen_scenarios',
        'additional_incomplete_screen_attempts', 'additional_screen_daily_states_verified',
        'additional_screen_fills_verified', 'unit_tests_passed']})


if __name__ == '__main__':
    run()
