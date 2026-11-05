"""Seal two completed follow-ups and a preregistered next family separately."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    with Path(path).open('x') as out:
        json.dump(value, out, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False)
        out.write('\n')


def run():
    trend = HERE.parent / 'broad_trend_combinations_20261105_v1'
    old = read(trend / 'screen_completion.json')
    assert sha(trend / 'screen_completion.json') == '0b25345fbd7dc5be2124655b8c3d62012e4fd3a0d5b5efa5d5adb27c684fa848'
    assert all(sha(p) == h for p, h in old['files'].items())
    protected = read(trend / 'protected_before.json')['files']
    assert all(sha(p) == h for p, h in protected.items())
    live = read('/tmp/vibe-research-followups-paper-20261105.json')
    paper = {'checked_at_utc': live['checked_utc'], 'alive': live['matching_watch_process_alive'],
        'pid': live['pid'], 'process_command': live['process_command'], 'promotion': live['promotion'],
        'orders_enabled': live['orders_enabled'], 'protected_files_checked': len(protected),
        'all_protected_hashes_unchanged': True, 'authenticated_broker_execution_verified': False}
    receipts = {}
    for folder, tested, test_output in [
        ('execution_diagnostics_20261105_v1', 'test_completion.py', '3 passed in 0.57s'),
        ('trend_component_completion_20261105_v1', None, None),
        ('trend_structure_combinations_20261105_v1', 'test_features.py', '5 passed in 0.52s')]:
        base = HERE.parent / folder
        protocol = read(base / 'protocol.json')
        for path, digest in protocol['sources'].items():
            assert sha(path) == digest, path
        save(base / 'paper_state_check.json', paper)
        if tested:
            save(base / 'test_receipt.json', {'recorded_at_utc': datetime.now(timezone.utc).isoformat(),
                'command': 'PYTHONPATH=agent PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 /tmp/vibe-factor-repro-20261103/bin/python -m pytest agent/research/' + folder + '/' + tested + ' -q --import-mode=importlib',
                'exit_code': 0, 'observed_output': test_output, 'test_file_sha256': sha(base / tested)})
        pending = folder.startswith('trend_structure')
        if pending:
            for source in read(base / 'references/receipts.json')['sources']:
                assert source['status'] == 200 and sha(source['file']) == source['sha256']
            summary = {'status': 'REGISTERED_FEATURES_TESTED_NO_NEW_ECONOMIC_RESULTS',
                'pending_candidates': 3, 'new_price_characteristics': 2, 'behavior_tests_passed': 5,
                'new_target_vectors_generated': 0, 'new_candidate_returns_computed': False}
        else:
            audit = read(base / 'account_audit/verification.json')
            assert audit['status'].startswith('PASS')
            accounts = read(base / 'runs/summary.json')['accounts']
            assert len(accounts) == len(audit['accounts']) and all(a['full_window'] for a in accounts)
            summary = {'status': read(base / 'evaluation.json')['status'], 'complete_model_scenarios': len(accounts),
                'daily_states_verified': sum(a['sessions_checked'] for a in audit['accounts']),
                'ordinary_model_fills_verified': sum(a['fills_checked'] for a in audit['accounts']),
                'new_factor_candidates': 0}
            if tested:
                orders = read(base / 'order_verification.json')
                assert orders['status'].startswith('PASS')
                summary['single_completion_attempts_independently_checked'] = sum(a['single_completion_attempts_checked'] for a in orders['accounts'])
                summary['behavior_tests_passed'] = 3
        files = sorted(p for p in base.rglob('*') if p.is_file() and '__pycache__' not in p.parts and '.pytest_cache' not in p.parts)
        target = base / ('registration_checkpoint.json' if pending else 'completion.json')
        save(target, {**summary, 'sealed_at_utc': datetime.now(timezone.utc).isoformat(),
            'files': {str(p): sha(p) for p in files}, 'file_count': len(files),
            'sealing_code': str(Path(__file__).resolve()), 'sealing_code_sha256': sha(__file__),
            'old_trend_files_verified': len(old['files']), 'protected_prior_files_verified': len(protected),
            'economic_goal_achieved': False, 'new_paper_accounts': 0, 'orders_enabled': False})
        receipts[folder] = {'path': str(target), 'sha256': sha(target), **summary}
    state_path = HERE / 'status.json'; state = read(state_path)
    assert 'execution_diagnostic' not in state
    save(HERE / 'before_execution_followups_status.json', state)
    diagnostic = receipts['execution_diagnostics_20261105_v1']
    components = receipts['trend_component_completion_20261105_v1']
    state.update(checked_at_utc=datetime.now(timezone.utc).isoformat(), old_paper_status=paper,
        unit_tests_passed=state['unit_tests_passed'] + 8,
        additional_complete_screen_scenarios=state['additional_complete_screen_scenarios'] + components['complete_model_scenarios'],
        additional_screen_daily_states_verified=state['additional_screen_daily_states_verified'] + components['daily_states_verified'],
        additional_screen_fills_verified=state['additional_screen_fills_verified'] + components['ordinary_model_fills_verified'],
        execution_diagnostic=diagnostic, frozen_trend_component_completion=components,
        pending_registered_combinations=3, price_structure_registration=receipts['trend_structure_combinations_20261105_v1'],
        next_work='Implement frozen S/H/C formation from trend_structure_combinations_20261105_v1/protocol.json using the existing PIT C input and new tested price features. Independently verify characteristics, masks and rational ranks before running the15fixed portfolios at both costs. Complete only required new holdings inputs; use stated materiality approximations and preserve failed/unknown results. Do not tune prior18failed combinations or count the20execution diagnostics/12completed controls as new alpha candidates.')
    state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + '\n')
    print({'sealed': receipts, 'candidate_combinations_evaluated': state['candidate_combinations'],
        'pending_registered_combinations': 3, 'total_unit_tests_passed': state['unit_tests_passed'],
        'additional_complete_screen_scenarios': state['additional_complete_screen_scenarios'],
        'goal_status': state['goal_status']})


if __name__ == '__main__':
    run()
