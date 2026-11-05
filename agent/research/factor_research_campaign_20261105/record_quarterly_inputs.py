"""Record two verified inputs without counting them as tested combinations."""
from datetime import datetime, timezone
from pathlib import Path
from .record_execution_and_components import read, save, sha

HERE = Path(__file__).resolve().parent


def run():
    path = HERE.parent / 'quarterly_earnings_inputs_20261105_v1/input_completion.json'
    assert sha(path) == '5d8ddf12588fd03e8adc34c7579d5c89e6dec2680ce3c6d42ef0dcee434d9f7a'
    receipt = read(path)
    assert all(sha(p) == h for p, h in receipt['files'].items())
    state = read(HERE / 'status.json')
    assert state['candidate_combinations'] == 23 and 'quarterly_change_inputs' not in state
    save(HERE / 'before_quarterly_inputs_status.json', state)
    state.update(checked_at_utc=datetime.now(timezone.utc).isoformat(),
        unit_tests_passed=state['unit_tests_passed'] + receipt['behavior_tests_passed'],
        quarterly_change_inputs={'path': str(path), 'sha256': sha(path),
            'new_factor_inputs': 2, 'decision_clocks_verified': 22410,
            'selected_filings_verified_against_API': 7858, 'factor_states_verified_including_unknowns': 45000,
            'EQ_coverage_of22500': 15658, 'SQ_coverage_of22500': 14225,
            'new_strategy_combinations': 0, 'account_returns_calculated': False},
        next_work='Quarterly profit-changeEQ and revenue-changeSQ inputs now independently verified; coverage69.59/63.22percent and five-way sector-qualified common range63-318issuers. Freeze a finite next combination study with explicit quarterly seasonality/common masks and component controls before calculating new targets or returns. Preserve the23prior results. Do not call low correlation alpha or aggregate/API arithmetic original filing authentication. Economic target remains unmet.',
        recording_code=str(Path(__file__).resolve()), recording_code_sha256=sha(__file__))
    (HERE / 'status.json').write_text(__import__('json').dumps(state, indent=2, ensure_ascii=False) + '\n')
    print({k: state[k] for k in ['goal_status', 'candidate_combinations', 'pending_registered_combinations', 'unit_tests_passed']})


if __name__ == '__main__': run()
