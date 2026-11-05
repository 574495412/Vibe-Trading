"""Audit saved scenario artifacts using stdlib Decimal, without the planner."""
import argparse
from datetime import datetime, timezone
from decimal import Decimal, ROUND_FLOOR
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parents[1] / 'agent/research/cross_market_promotion_20261104'))
from independent_audit import reconstruct, file_sha


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    root = args.directory.resolve()
    registration = json.loads((root / 'registration.json').read_text())
    for file, expected in registration['sources'].items():
        if file_sha(file) != expected:
            raise ValueError('Registered input changed: ' + file)
    results = {}
    for name in registration['strategies']:
        folder = root / name
        data = json.loads((folder / 'events_and_snapshot.json').read_text())
        snapshot = data['snapshot']
        curve = json.loads((folder / 'daily_curve.json').read_text())
        summary = json.loads((folder / 'summary.json').read_text())
        rows = {row['date']: row for row in curve}
        audit = reconstruct(snapshot['policy'], data['events'], snapshot)
        for field in ['net_return', 'max_close_drawdown']:
            if abs(Decimal(audit[field]) - Decimal(summary['nav_metrics'][field])) > Decimal('1e-20'):
                raise ValueError('Persisted metrics mismatch')
        target_stats = []
        for event in data['events']:
            if event['kind'] != 'target':
                continue
            day = event['decision_session']
            nav = Decimal(rows[day]['nav']) if day in rows else Decimal(snapshot['policy']['initial_cash'])
            chosen = [s for s, weight in event['weights'].items() if Decimal(weight) > 0]
            quantities = {s: str((nav * Decimal(event['weights'][s]) / Decimal(event['marks'][s]) /
                                  Decimal(event['rules'][s]['step'])).to_integral_value(rounding=ROUND_FLOOR) *
                                 Decimal(event['rules'][s]['step'])) for s in chosen}
            target_stats.append({'day': day, 'chosen': len(chosen),
                                 'zero_after_board_lot_rounding': sum(Decimal(q) == 0 for q in quantities.values()),
                                 'reference_quantities': quantities})
        results[name] = {'persisted_arithmetic': audit['arithmetic_audit'],
                         'marks': audit['completed_mark_observations'], 'fills': audit['fill_count'],
                         'first_date': curve[0]['date'], 'last_date': curve[-1]['date'],
                         'zero_exposure_sessions': sum(Decimal(row['market_value']) == 0 for row in curve),
                         'targets': target_stats}
    output = {'actual_checked_at': datetime.now(timezone.utc).isoformat(),
              'evidence_type': registration['evidence_type'], 'accounts': results,
              'verification_code_sha256': file_sha(__file__), 'promotion': 'NOT_PROMOTED', 'orders_enabled': False}
    with (root / 'persisted_artifact_verification.json').open('x') as handle:
        json.dump(output, handle, indent=2)
        handle.write('\n')
    print(json.dumps({name: {k: v for k, v in value.items() if k != 'targets'} for name, value in results.items()}, indent=2))


if __name__ == '__main__':
    main()
