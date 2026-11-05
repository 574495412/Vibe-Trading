"""Record the sealed price-structure family without rewriting old evidence."""
from datetime import datetime, timezone
from pathlib import Path
from .record_execution_and_components import read, save, sha

HERE = Path(__file__).resolve().parent


def run():
    base = HERE.parent / 'trend_structure_combinations_20261105_v1'
    receipt_path = base / 'screen_completion.json'
    assert sha(receipt_path) == '6c80e5ea33584ed05b8ab88cd218d5b01df89b96962a5f0d214ada2d4897d0c4'
    receipt = read(receipt_path)
    assert all(sha(p) == h for p, h in receipt['files'].items())
    path = HERE / 'status.json'; state = read(path)
    assert state['candidate_combinations'] == 18
    assert state['pending_registered_combinations'] == 3
    assert 'price_structure_screen' not in state
    save(HERE / 'before_price_structure_screen_status.json', state)
    state.update(
        checked_at_utc=datetime.now(timezone.utc).isoformat(),
        goal_status='ECONOMIC_TARGET_NOT_YET_MET',
        goal_service_status_at_last_check='usageLimited',
        candidate_combinations=state['candidate_combinations'] + 3,
        pending_registered_combinations=0,
        completed_costed_screen_families=state['completed_costed_screen_families'] + 1,
        unit_tests_passed=state['unit_tests_passed'] + 1,
        additional_complete_screen_scenarios=state['additional_complete_screen_scenarios'] + receipt['completed_model_scenarios'],
        additional_incomplete_screen_attempts=state['additional_incomplete_screen_attempts'] + receipt['preserved_incomplete_attempts'],
        additional_screen_daily_states_verified=state['additional_screen_daily_states_verified'] + receipt['daily_states_independently_checked_including_prefixes'],
        additional_screen_fills_verified=state['additional_screen_fills_verified'] + receipt['ordinary_model_fills_independently_checked_including_prefixes'],
        old_paper_status=read(base / 'paper_state_at_screen_completion.json'),
        price_structure_screen={'path': str(receipt_path), 'sha256': sha(receipt_path),
            'candidates_rejected': 3, 'new_price_characteristics': 2,
            'price_factor_states_verified': 67230, 'target_vectors_verified': 675,
            'target_weights_verified': 340875, 'new_paper_accounts': 0,
            'completed_model_scenarios': 44, 'preserved_incomplete_attempts': 16},
        next_work='The three frozen S/H/C combinations all failed both costs; preserve them without retuning. A next study should first distinguish portfolio construction and realized exposure from selection skill relative to SPY, including the fixed equal-weight cohort versus capitalization concentration. No new candidate family is yet registered. Any new mechanism needs a finite predeclared experiment and honest adaptive-history labeling. Do not expand work on immaterial data gaps for already decisively rejected portfolios.',
        recording_code=str(Path(__file__).resolve()), recording_code_sha256=sha(__file__))
    path.write_text(__import__('json').dumps(state, indent=2, ensure_ascii=False) + '\n')
    print({k: state[k] for k in ['goal_status', 'candidate_combinations', 'pending_registered_combinations',
          'completed_costed_screen_families', 'additional_complete_screen_scenarios',
          'additional_incomplete_screen_attempts', 'additional_screen_daily_states_verified',
          'additional_screen_fills_verified', 'unit_tests_passed']})


if __name__ == '__main__':
    run()
