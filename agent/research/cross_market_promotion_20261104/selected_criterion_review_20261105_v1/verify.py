"""Read-only refresh for the user's historical-holdout admission criterion.

Checks existing bytes and recomputes account metrics. It does not manufacture
a holdout, change a strategy, or write to a running account.
"""
from datetime import datetime, timezone
from decimal import Decimal, localcontext
import hashlib
import json
from pathlib import Path
import subprocess
import sys

OUT = Path(__file__).resolve().parent
CROSS = OUT.parent
REPO = CROSS.parents[2]


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    value = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(block)
    return value.hexdigest()


def save(name, obj):
    with (OUT / name).open('x') as stream:
        stream.write(json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + '\n')


def main():
    old = read(CROSS / 'admission_review_20261105_v1/evidence_inventory.json')
    bindings = dict(old['sources'])
    for path, expected in bindings.items():
        if sha(path) != expected:
            raise ValueError(f'Previously reviewed evidence changed: {path}')

    accounts = []
    for path in sorted((CROSS / 'runtime/validation_accounts').glob('*/policy.json')):
        policy = read(path)
        engine = path.with_name('engine.json')
        latest = read(path.with_name('latest.json'))['snapshot']
        if policy['orders_enabled'] is not False or latest['orders_enabled'] is not False:
            raise ValueError('Unexpected order authorization')
        for p in [path, engine]:
            bindings[str(p)] = sha(p)
        accounts.append({'account_id': path.parent.name, 'event_head': latest['head'],
                         'orders': len(latest['orders']), 'fills': len(latest['fills']),
                         'snapshot_sha256': hashlib.sha256(json.dumps(
                             latest, sort_keys=True, separators=(',', ':')).encode()).hexdigest()})
    if len(accounts) != 7:
        raise ValueError('Unexpected account inventory')

    metrics = []
    specs = [
        ('US', 'agent/research/us_factor_promotion_20261104/historical_execution_20261105_v1',
         ['negaccr_equal_weight', 'matched_target_gross_equal_weight'], Decimal('100000'), 'nav'),
        ('CRYPTO', 'agent/research/crypto_factor_promotion_20261104/historical_execution_20261105_v1/execution',
         ['spot_trend_28d', 'matched_target_gross_equal_weight', 'fixed_80_equal_weight'],
         Decimal('1000'), 'nav_less_exit_fees'),
    ]
    with localcontext() as context:
        context.prec = 40
        for market, root, names, initial, nav_key in specs:
            for name in names:
                folder = REPO / root / name
                curve = read(folder / 'daily_curve.json')
                summary = read(folder / 'summary.json')
                if len({row['date'] for row in curve}) != len(curve):
                    raise ValueError('Duplicate account dates')
                if [row['date'] for row in curve] != sorted(row['date'] for row in curve):
                    raise ValueError('Account dates out of order')
                peak, drawdown = initial, Decimal('0')
                for row in curve:
                    nav = Decimal(row[nav_key])
                    if not nav.is_finite() or nav <= 0:
                        raise ValueError('Invalid NAV')
                    peak = max(peak, nav)
                    drawdown = max(drawdown, 1 - nav / peak)
                total_return = Decimal(curve[-1][nav_key]) / initial - 1
                expected = (summary['trading_cost_net_NAV_including_gross_merger_claim']
                            if market == 'US' else summary['windows']['all'])
                ret_key = 'return' if market == 'US' else 'net_return'
                if abs(total_return - Decimal(expected[ret_key])) > Decimal('1e-24'):
                    raise ValueError('Persisted return disagreement')
                if abs(drawdown - Decimal(expected['max_close_drawdown'])) > Decimal('1e-24'):
                    raise ValueError('Persisted drawdown disagreement')
                metrics.append({'market': market, 'strategy': name,
                                'window': [curve[0]['date'], curve[-1]['date']],
                                'sessions': len(curve), 'net_return': str(total_return),
                                'max_close_drawdown': str(drawdown), 'nav_basis': nav_key,
                                'source': str(folder.relative_to(REPO)),
                                'historical_test_partition_established_by_this_check': False})

    status = json.loads(subprocess.check_output(
        [sys.executable, str(CROSS / 'status.py')], text=True))
    audit = read(CROSS / 'runtime/validation_accounts/independent_audit.json')
    if len(audit['accounts']) != 7 or any(
            item['arithmetic_audit'] != 'PASS' for item in audit['accounts'].values()):
        raise ValueError('Current account arithmetic audit is not complete')
    if status['economic_admission']['validation_errors']:
        raise ValueError('Existing economic admission evidence is invalid')
    if not status['matching_watch_process_alive'] or status['heartbeat_age_seconds'] > 120:
        raise ValueError('Supervisor liveness is not current')
    for path, expected in bindings.items():
        if sha(path) != expected:
            raise ValueError(f'Evidence changed during review: {path}')
    save('verification.json', {
        'verified_at_utc': datetime.now(timezone.utc).isoformat(),
        'script_sha256': sha(__file__), 'sources': bindings,
        'prior_bindings_rechecked': len(old['sources']),
        'total_bindings_rechecked': len(bindings), 'metrics_recomputed': metrics,
        'forward_accounts': accounts,
        'current_arithmetic_audit_generated_at': audit['generated_at'],
        'all_seven_current_arithmetic_audits_pass': True,
        'all_seven_forward_fill_counts': {k: v['fill_count'] for k, v in audit['accounts'].items()},
        'method': 'Fresh SHA checks and Decimal return/drawdown recomputation; not a new full execution replay or independent sample.',
        'orders_enabled': False, 'admission_registry_changed': False,
    })
    save('runtime_status.json', status)
    print(json.dumps({'verified_bindings': len(bindings), 'metric_accounts': len(metrics),
                      'forward_accounts': len(accounts), 'promotion': status['promotion'],
                      'supervisor_pid': status['pid'], 'output': str(OUT)}))


if __name__ == '__main__':
    main()
