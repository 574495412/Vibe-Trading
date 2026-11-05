"""Seal this source milestone and refresh progress without economic promotion."""
from datetime import datetime, timezone
from pathlib import Path
import json
import subprocess
from ..factor_research_campaign_20261105.freeze_broad_inputs import read, save, sha, snapshot

HERE = Path(__file__).resolve().parent
CAMPAIGN = HERE.parent / 'factor_research_campaign_20261105'


def run():
    status_path = CAMPAIGN / 'status.json'
    status = read(status_path)
    verification = read(HERE / 'review_verification.json')
    candidates = read(HERE / 'candidate_verification.json')
    if verification['errors'] or candidates['errors']:
        raise ValueError('Source audit failed')
    protected = read(HERE.parent / 'factor_combinations_20261105_v1/protected_before.json')['files']
    changed = [p for p, expected in protected.items() if sha(p) != expected]
    sealed = {p: sha(p) == expected for p, expected in status['completion_receipts'].items()}
    prior_sources = {name: sha(status[name]['path']) == status[name]['sha256'] for name in
        ['broad_universe_source_checkpoint', 'broad_factor_input_completion']}
    if changed or not all(sealed.values()) or not all(prior_sources.values()):
        raise ValueError('Protected or previously sealed evidence changed')
    python = '/tmp/vibe-factor-repro-20261103/bin/python'
    command = [python, str(HERE.parent / 'cross_market_promotion_20261104/status.py')]
    state = json.loads(subprocess.run(command, capture_output=True, text=True, check=True).stdout)
    paper = {'alive': state.get('matching_watch_process_alive', False),
        'pid': state.get('pid'), 'process_command': state.get('process_command'),
        'promotion': state['promotion'], 'orders_enabled': state['orders_enabled'],
        'validation_errors': state['economic_admission'].get('validation_errors', []),
        'checked_at_utc': state.get('checked_utc')}
    if paper['orders_enabled'] or paper['validation_errors']:
        raise ValueError('Existing paper state requires investigation')
    save(HERE / 'safety_check.json', {
        'checked_at_utc': datetime.now(timezone.utc).isoformat(), 'protected_file_count': len(protected),
        'changed_protected_files': changed, 'prior_completion_receipts_unchanged': sealed,
        'prior_source_checkpoints_unchanged': prior_sources, 'paper_status': paper,
        'new_paper_accounts_created': 0, 'orders_enabled': False,
    })
    checkpoint = snapshot(HERE, HERE / 'checkpoint.json',
        'SOURCE_LIFECYCLE_MILESTONE_COMPLETE_FULL_ACCOUNT_ADMISSION_UNRESOLVED')
    save(CAMPAIGN / 'status_before_lifecycle_audit.json', status)
    status.update({
        'checked_at_utc': datetime.now(timezone.utc).isoformat(),
        'goal_status': 'ACTIVE_ECONOMIC_TARGET_NOT_YET_MET',
        'old_paper_status': paper, 'security_lifecycle_checkpoint': checkpoint,
        'security_lifecycle_progress': {
            'price_recovery_targets': candidates['target_count'],
            'candidate_rows_independently_verified': candidates['counts']['rows'],
            'primary_legal_filings_captured': verification['counts']['original_legal_documents'],
            'primary_supplements_captured': 8, 'successor_documents_captured': 8,
            'selected_material_event_records': verification['counts']['event_records'],
            'event_passages_bound_to_source': verification['counts']['bound_passages'],
            'evidence_and_coverage_checks_passed': verification['counts']['assertions'],
            'complete_numeric_event_bounded_intervals': verification['coverage_totals']['complete_numeric_assessed_intervals'],
            'event_bounded_interval_denominator': candidates['target_count'],
            'full_account_admission_verified': False, 'new_strategy_returns_computed': False,
        },
        'next_work': 'Use the recovered lifecycle evidence to verify nominal price/share units and successor rights without dropping original members. Keep unknown contingent assets and bank equity explicit. Then preregister a small complementary-factor cohort, screen with a fixed missingness contract, and perform costed full-account SPY and strong single-factor comparisons; do not retune rejected families.',
    })
    # Campaign progress is mutable; all completed research batches remain sealed.
    status_path.write_text(json.dumps(status, indent=2, ensure_ascii=False) + '\n')
    print({'checkpoint': checkpoint, 'protected_unchanged': len(protected), 'old_paper': paper,
        'completed_economic_batches': status['completed_batches'],
        'candidate_combinations': status['candidate_combinations'], 'new_paper_accounts': 0})


if __name__ == '__main__':
    run()
