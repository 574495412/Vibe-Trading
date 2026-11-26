"""Actual native cash reconciliation plus independent source stop-state audit."""
from collections import defaultdict
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path
import json
import math
import sqlite3

import exchange_calendars as xcals
import pandas as pd
import yaml

from audit_cash_v2 import audit_account
from freeze import HERE, read, save, sha


def guard_audit(run):
    cfg = read(run / 'config.json'); artifacts = run / 'artifacts'
    journal = read(artifacts / 'profit_guard.json')
    sources = yaml.safe_load((run / 'data_bridge.yaml').read_text())['sources']
    quotes = {s['symbol']: pd.read_csv(s['path'], index_col=0, parse_dates=True, float_precision='round_trip') for s in sources}
    fills = [json.loads(s) for s in (artifacts / 'fills.jsonl').read_text().splitlines()]
    by_day = defaultdict(list); actions = defaultdict(list); observations = defaultdict(list)
    for f in fills:
        by_day[f['timestamp'][:10]].append(f)
    for a in read(artifacts / 'corporate_action_journal.json'):
        actions[a['processed_session']].append(a)
    for r in journal:
        if r['event'] == 'observe':
            observations[r['date']].append(r)
    cal = xcals.get_calendar('XNYS'); held = defaultdict(float); state = {}; checked = 0
    for day in pd.read_csv(artifacts / 'equity.csv', index_col=0).index:
        day = day[:10]
        for a in actions[day]:
            s = a['symbol']; q = held[s]; assert abs(q-a['held_size']) < 1e-7
            if a['kind'] == 'split':
                held[s] = q*a['ratio'] - a.get('fractional_size', 0)
            elif a['kind'] == 'merger':
                held[s] = 0
            if a.get('child'):
                if a.get('us_stock_merger_cil_contract'):
                    f = Fraction(int(q)*a['stock_ratio_numerator'], a['stock_ratio_denominator'])
                    held[a['child']] += f.numerator // f.denominator
                else:
                    held[a['child']] += q*a['ratio']
        for f in by_day[day]:
            if f['reason'] != 'end_of_backtest':
                held[f['symbol']] += f['signed_quantity']
        actual = {s: q for s, q in held.items() if q > 1e-7}
        assert set(actual) == {r['symbol'] for r in observations[day]}, (day, actual, observations[day])
        for r in observations[day]:
            s = r['symbol']; ts = pd.Timestamp(day); frame = quotes[s]
            # Independent calendar-month endpoint selection, not the new
            # native reference helper or its returned metadata.
            previous_month = ts.to_period('M') - 1
            anchor = cal.sessions_in_range(previous_month.start_time, previous_month.end_time.normalize())[-1].tz_localize(None)
            raw = float(frame.at[anchor, 'close']); ratio = math.prod(float(a['ratio']) for a in cfg['us_corporate_actions']
                 if a['symbol'] == s and a['kind'] == 'split' and str(anchor.date()) < a['date'] <= day)
            reference = raw / ratio; close = float(frame.at[ts, 'close'])
            assert r['anchor'] == str(anchor.date()) and r['month'] == day[:7]
            for expected, actual_value in [(raw, r['raw_reference_close']), (ratio, r['split_ratio']),
                     (reference, r['reference_close']), (reference*.9, r['stop_level']), (close, r['close'])]:
                assert abs(expected-actual_value) < 1e-10
            assert abs(actual[s]-r['quantity']) < 1e-7
            key = (s, r['entry_time'], r['month'])
            pending = state.get(key, False) or close <= reference*.9
            assert r['pending'] is pending; state[key] = pending; checked += 1
        for f in by_day[day]:
            if f['reason'] == 'end_of_backtest':
                held[f['symbol']] += f['signed_quantity']
    executed = []
    for r in journal:
        if r['event'] != 'execute':
            continue
        assert r['observation_date'] < r['date'] and r['observation_date'][:7] == r['date'][:7]
        obs = [x for x in observations[r['observation_date']] if x['symbol'] == r['symbol'] and x['entry_time'] == r['entry_time']]
        assert len(obs) == 1 and obs[0]['pending']
        assert cal.next_session(pd.Timestamp(r['observation_date'])).strftime('%Y-%m-%d') == r['date']
        for i in range(r['first_fill_index'], r['first_fill_index']+r['fill_count']):
            f = fills[i]; assert f['symbol'] == r['symbol'] and f['timestamp'][:10] == r['date'] and f['signed_quantity'] < 0
            executed.append(i)
        if r['remaining_quantity'] == 0:
            assert not any(f['symbol'] == r['symbol'] and r['date'] <= f['timestamp'][:10]
                           and f['timestamp'][:7] == r['date'][:7] and f['signed_quantity'] > 0 for f in fills)
    assert len(executed) == len(set(executed))
    assert all(i in executed for i, f in enumerate(fills) if f['reason'] == 'profit_guard')
    return dict(actual_close_observations_checked=checked, execution_events=sum(r['event']=='execute' for r in journal),
                actual_exit_fills_checked=len(executed), monthly_resets=sum(r.get('reason')=='monthly_reference_reset' for r in journal),
                reference_and_split_math_exact=True, actual_next_open_execution_verified=True)


def main():
    assert not (HERE / 'independent_verification.json').exists()
    p = read(HERE / 'protocol.json'); results = read(HERE / 'native_results.json')
    frozen = read(HERE / 'implementation_freeze.json')
    for group in ['owner_hashes', 'input_hashes']:
        for name, digest in frozen[group].items():
            assert sha(name) == digest, name
    prepared = dict(score_policy='baseline', calendars=dict(monthly=dict(
        decisions=[v[0] for v in p['monthly'].values()], executions=list(p['monthly']))))
    protocol = dict(markets=dict(US=dict(start='2023-04-03', end='2026-09-30', top_k=10,
        budget=1., replay_split='2025-01-01')), replacement_limit=1)
    db = sqlite3.connect((HERE / 'runtime/strategy_store.db').as_uri()+'?mode=ro', uri=True); db.row_factory = sqlite3.Row
    checked = []
    for account in results['accounts']:
        run = Path(account['run_dir']); receipt = read(run / 'backtest_tool_receipt.json')
        row = dict(account, market='US', horizon='monthly', status=account.get('native_status'), bench=receipt['bench_record'])
        save(run / 'research_provenance.json', dict(config_sha256=sha(run / 'config.json'),
            signal_sha256=sha(run / 'code/signal_engine.py'), bridge_sha256=sha(run / 'data_bridge.yaml'),
            source='OriginalSignalEngine plus native price-stop extension'))
        audit = audit_account(row, prepared, protocol, db)
        if audit['complete']:
            assert abs(audit['calendar_cagr']-account['calendar_cagr']) < 1e-12
            if account['policy'] == 'control':
                for name, digest in p['original_financial_hashes'][account['cost']].items():
                    assert sha(run / name) == digest, name
                audit['original7financial_files_exact'] = True
            else:
                audit['stop_rule_audit'] = guard_audit(run)
        assert db.execute('select status from artifacts where id=?', (account['artifact_id'],)).fetchone()[0] == 'disabled'
        checked.append(audit); print('AUDITED_MONTH_STOP', account['key'], audit['complete'], audit.get('calendar_cagr'), flush=True)
    benches = db.execute('select count(*) from bench_history').fetchone()[0];db.close()
    assert benches == sum(a['complete'] for a in checked)
    for group in ['owner_hashes', 'input_hashes']:
        for name, digest in frozen[group].items():
            assert sha(name) == digest, name
    save(HERE / 'independent_verification.json', dict(verified_at=datetime.now(timezone.utc).isoformat(),
        actual_attempts=4, complete_accounts=sum(a['complete'] for a in checked), actual_initial_benches=benches,
        accounts=checked, NAV_rows_checked=sum(a.get('equity_rows',0) for a in checked),
        fills_checked=sum(a.get('fill_count',0) for a in checked), target_cells_checked=sum(a.get('target_cells_checked',0) for a in checked),
        goal_complete=False, independent_OOS=False, orders=0, services_changed=False))


if __name__ == '__main__':
    main()
