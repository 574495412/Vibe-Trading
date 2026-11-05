"""Add the sealed trend screen without conflating it with native account work."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json

HERE = Path(__file__).resolve().parent


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run():
    path = HERE.parent / 'broad_trend_combinations_20261105_v1/screen_completion.json'
    assert digest(path) == '0b25345fbd7dc5be2124655b8c3d62012e4fd3a0d5b5efa5d5adb27c684fa848'
    receipt = json.loads(path.read_text())
    state_path = HERE / 'status.json'
    state = json.loads(state_path.read_text())
    assert 'broad_trend_screen' not in state
    with (HERE / 'before_broad_trend_screen_status.json').open('x') as out:
        out.write(state_path.read_text())
    state.update(checked_at_utc=datetime.now(timezone.utc).isoformat(),
        candidate_combinations=state['candidate_combinations'] + 3,
        unit_tests_passed=state['unit_tests_passed'] + 5,
        completed_costed_screen_families=state['completed_costed_screen_families'] + 1,
        additional_complete_screen_scenarios=state['additional_complete_screen_scenarios'] + receipt['completed_model_scenarios'],
        additional_incomplete_screen_attempts=state['additional_incomplete_screen_attempts'] + receipt['preserved_incomplete_attempts'],
        additional_screen_daily_states_verified=state['additional_screen_daily_states_verified'] + receipt['daily_states_independently_checked_including_prefixes'],
        additional_screen_fills_verified=state['additional_screen_fills_verified'] + receipt['ordinary_model_fills_independently_checked_including_prefixes'],
        old_paper_status=json.loads((path.parent / 'paper_state_check.json').read_text()),
        broad_trend_screen={'path': str(path), 'sha256': digest(path), 'candidates_rejected': 3,
            'new_price_features': 3, 'price_feature_states_verified': 67230, 'target_vectors_verified': 585,
            'new_paper_accounts': 0, 'minor_WRB_fraction_effect_normal_return_percentage_points': 0.014345481687225402},
        next_work='Preserve all failed rules. Investigate economically material turnover and cash-underinvestment under the fixed account contract before another finite family: compare the research cost assumptions with sourced broker terms and separate execution drag from factor selection. Any new lower-turnover or market-core combination requires its own prospective protocol and controls; do not relabel a cheaper rerun of a failed strategy as independent alpha evidence. Minor rounding/payment details remain approximated with sensitivity.')
    state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + '\n')
    print({k: state[k] for k in ['candidate_combinations', 'account_scenarios_verified', 'completed_costed_screen_families',
        'additional_complete_screen_scenarios', 'additional_incomplete_screen_attempts', 'additional_screen_daily_states_verified',
        'additional_screen_fills_verified', 'unit_tests_passed', 'goal_status']})


if __name__ == '__main__':
    run()
