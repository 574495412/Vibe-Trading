"""Retrospective HK execution scenario, isolated from all forward accounts.

Current board lots are a declared counterfactual assumption, not historical facts.
The logical historical receipt clock is simulated; actual generation is recorded.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from decimal import Decimal, ROUND_FLOOR
import json
from pathlib import Path
import sys

import exchange_calendars as xcals
import pandas as pd

import run
from supplement_2026 import scalar_2026, source_actions

ROOT = Path(__file__).resolve().parent
CROSS = ROOT.parents[1] / 'agent/research/cross_market_promotion_20261104'
sys.path.insert(0, str(CROSS))
import validation_accounts as planner
from independent_audit import reconstruct
from paper_ledger import Ledger, D
from paper_store import immutable_json

NAMES = ['core_risk_adjusted_momentum_252_21', 'same_cohort_equal_weight_80pct']
ORIGINAL = ROOT / 'supplement_2026_20261105_v1'
RULE_PATH = ROOT / 'data/venue_rules_20261104/rules.json'
EVIDENCE = 'RETROSPECTIVE_EXECUTION_SCENARIO_NOT_FORWARD_RECORD'


def scenario_schedule(market, start, end):
    if market != 'HK' or xcals.__version__ != '4.13.2':
        raise ValueError('Only frozen HK calendar version is supported')
    calendar = xcals.get_calendar('XHKG', start='2024-01-01', end='2028-01-01')
    return calendar.schedule.loc[start:end].loc[lambda frame: frame.index < pd.Timestamp(end)]


def metrics(values, initial):
    peak, drawdown = D(initial), D(0)
    for value in values:
        peak = max(peak, D(value))
        drawdown = max(drawdown, 1 - D(value) / peak)
    return {'net_return': str(D(values[-1]) / D(initial) - 1),
            'max_close_drawdown': str(drawdown), 'sessions': len(values),
            'end_value': str(values[-1])}


def detail(ledger, day):
    snapshot = ledger.snapshot()
    market_value = sum((q * ledger.marks[s] for s, q in ledger.positions.items() if q), D(0))
    exit_fees = sum((max(D(ledger.policy['minimum_fee']), q * ledger.marks[s] *
                        D(ledger.policy['fee_bps']) / 10000) for s, q in ledger.positions.items() if q), D(0))
    return {'date': day, 'cash': snapshot['cash'], 'nav': snapshot['equity'],
            'positions': snapshot['positions'], 'market_value': str(market_value),
            'dividend_receivable': str(sum((r['amount'] for r in ledger.receivables.values() if r['kind'] == 'dividend'), D(0))),
            'sale_receivable': str(sum((r['amount'] for r in ledger.receivables.values() if r['kind'] == 'sale'), D(0))),
            'exit_fee_reserve': str(exit_fees),
            'nav_less_exit_fees': str(ledger.equity() - exit_fees),
            'gross_exposure': str(market_value / ledger.equity())}


def audit_scenario(policy, events, snapshot, curve, bundles, calendar):
    """Separate arithmetic audit plus source-priced fills and daily exit reserves."""
    financial = reconstruct(policy, events, snapshot)
    positions = {s: Decimal(0) for s in policy['symbols']}
    rows = {row['date']: row for row in curve}
    audited_curve = {row['valuation_at'][:10]: row for row in financial['observed_curve']}
    checked_fills = 0
    fee_nav = []
    slippage = Decimal(0)
    tolerance = Decimal('1e-20')
    for event in events:
        if event['kind'] == 'fill':
            order = snapshot['orders'][event['order_id']]['request']
            symbol, side = order['symbol'], order['side']
            day = event['execution_at'][:10]
            bundle = bundles[day]
            previous = str(calendar.index[calendar.index.get_loc(pd.Timestamp(day)) - 1].date())
            raw = Decimal(bundle['bars'][symbol][day]['open'])
            rate = Decimal(policy['slippage_bps']) / 10000
            price = raw * (1 + (1 if side == 'buy' else -1) * rate)
            if Decimal(event['reference_open']) != raw or abs(Decimal(event['price']) - price) > tolerance:
                raise ValueError('Fill differs from frozen source open/slippage')
            rule = snapshot['schedules'][event['order_id']]['rule']
            step = Decimal(rule['step'])
            capacity = (Decimal(bundle['bars'][symbol][previous]['volume']) * Decimal('.001') / step).to_integral_value(rounding=ROUND_FLOOR) * step
            if Decimal(event['observed_capacity']) != capacity:
                raise ValueError('Fill capacity does not use previous session volume')
            index = calendar.index.get_loc(pd.Timestamp(day))
            if pd.Timestamp(event['settles_at']) != calendar.iloc[index + 2]['close']:
                raise ValueError('Modeled sale release differs from second following close')
            quantity = Decimal(event['quantity'])
            positions[symbol] += quantity * (1 if side == 'buy' else -1)
            slippage += quantity * raw * rate
            checked_fills += 1
        if event['kind'] == 'mark':
            day = event['valuation_at'][:10]
            row = rows[day]
            if any(quantity != Decimal(row['positions'][symbol]) for symbol, quantity in positions.items()):
                raise ValueError('Daily holding reconstruction mismatch')
            value = sum((quantity * Decimal(bundles[day]['bars'][symbol][day]['close']) for symbol, quantity in positions.items()), Decimal(0))
            exit_fees = sum((max(Decimal(policy['minimum_fee']), quantity * Decimal(bundles[day]['bars'][symbol][day]['close']) * Decimal(policy['fee_bps']) / 10000)
                             for symbol, quantity in positions.items() if quantity), Decimal(0))
            nav = Decimal(audited_curve[day]['equity'])
            if abs(value - Decimal(row['market_value'])) > tolerance or abs(exit_fees - Decimal(row['exit_fee_reserve'])) > tolerance or abs(nav - exit_fees - Decimal(row['nav_less_exit_fees'])) > tolerance:
                raise ValueError('Daily valuation or exit reserve mismatch')
            if nav != Decimal(row['nav']):
                raise ValueError('Reported daily NAV differs from independently rebuilt NAV')
            fee_nav.append(nav - exit_fees)
    # Independent metric loop, including the initial capital in the high water mark.
    initial = Decimal(policy['initial_cash'])
    high, loss = initial, Decimal(0)
    for value in fee_nav:
        if value > high:
            high = value
        loss = max(loss, (high - value) / high)
    financial.update(performance_status='RETROSPECTIVE_SCENARIO_ONLY', evidence_type=EVIDENCE,
                     historical_clocks_are_simulated=True, source_fill_checks=checked_fills,
                     independent_fee_reserve_metrics={'net_return': str(fee_nav[-1] / initial - 1),
                                                      'max_close_drawdown': str(loss)},
                     modeled_execution_slippage_hkd=str(slippage))
    return financial


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    out = parser.parse_args().output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    actual = datetime.now(timezone.utc).isoformat()
    try:
        registration = json.loads((CROSS / 'validation_policy_v1.json').read_text())
        account = next(a for a in registration['accounts'] if a['market'] == 'HK')
        rules = json.loads(RULE_PATH.read_text())
        source_files = [Path(__file__), ROOT / 'run.py', ROOT / 'protocol.json', ROOT / 'supplement_2026.py',
                        ROOT / 'data/capture_20261104_v2/manifest.json', ROOT / 'data/tencent_20261104/manifest.json',
                        RULE_PATH, RULE_PATH.parent / 'ListOfSecurities.xlsx',
                        CROSS / 'validation_policy_v1.json', CROSS / 'cash_allocator_amendment_v1.json',
                        CROSS / 'validation_accounts.py', CROSS / 'paper_ledger.py', CROSS / 'independent_audit.py',
                        CROSS / 'market_inputs.py', CROSS.parents[1] / 'src/tools/paper_trade/order_lifecycle.py']
        source_files += [ORIGINAL / (name + '_50bps.json') for name in NAMES]
        record = {'schema': 'hk-execution-scenario-2026.v1', 'actual_registered_at': actual,
                  'evidence_type': EVIDENCE, 'window': ['2026-01-02', '2026-11-04'], 'strategies': NAMES,
                  'account_model': account, 'max_target_gross': registration['max_target_gross'],
                  'historical_lots_verified': False, 'rules_observed_at': rules['observed_at'],
                  'rules_effective_date': rules['effective_date_hk'],
                  'lot_assumption': 'Apply the Nov5 current board lots to the whole past window as an explicit counterfactual scenario only.',
                  'historical_recording_clock_not_actual': True, 'unseen_out_of_sample': False,
                  'calendar_adapter': 'Same exchange_calendars4.13.2 XHKG; extend start to2024 to include Dec31 signal and previous volume. Verify identical2026 sessions; no live code changes.',
                  'exit_reserve_comparison': 'NAV less hypothetical close-price exit fees, matching old fractional measure. Neither measure implies actual liquidation; new entry/rebalance fills additionally include10bps adverse slippage.',
                  'sources': {str(path): run.sha(path) for path in source_files},
                  'promotion': 'NOT_PROMOTED', 'orders_enabled': False}
        immutable_json(out / 'registration.json', record)
        p, cal, frames, quality = run.inputs(ROOT / 'data/capture_20261104_v2', ROOT / 'data/tencent_20261104')
        scores, checks = run.score_panels(p, frames)
        old_checks = json.loads((ORIGINAL / 'input_quality.json').read_text())['factor_checks']
        if checks != old_checks:
            raise ValueError('Factors differ from frozen fractional comparison')
        scalar = scalar_2026(p, cal, frames, scores)
        actions = source_actions(ROOT / 'data/capture_20261104_v2')
        first = cal.index[cal.index < pd.Timestamp('2026-01-01')][-1]
        earliest = cal.index[cal.index.get_loc(first) - 252]
        if any(earliest < pd.Timestamp(a['ex_date']) < pd.Timestamp('2026-11-05') for a in actions):
            raise ValueError('Known unsupported action overlaps scenario inputs')
        if run.sha(RULE_PATH.parent / 'ListOfSecurities.xlsx') != rules['source']['sha256']:
            raise ValueError('Current lot reference changed')
        current = planner.schedule('HK', '2026-01-01', '2026-11-20')
        wide = scenario_schedule('HK', '2025-12-01', '2026-11-20')
        pd.testing.assert_frame_equal(current, wide.loc[current.index])
        historical = cal.loc['2026-01-01':'2026-11-04']
        for column in ['open', 'close']:
            if not (historical[column] == wide.loc[historical.index, column]).all():
                raise ValueError('Historical and execution calendars differ')
        # This replacement exists only in this child process; production sources stay untouched.
        planner.schedule = scenario_schedule
        immutable_json(out / 'input_quality.json', {'quality': quality, 'factor_checks': checks,
                       'scalar_2026': scalar, 'same_2026_calendar': True,
                       'known_action_overlap': False, 'exhaustive_corporate_action_certification': False})
        symbols = account['symbols']
        lots = {row['symbol']: str(row['board_lot']) for row in rules['symbols']}
        bundles = {}
        for date in [first] + list(historical.index):
            day = str(date.date())
            previous = cal.index[cal.index.get_loc(date) - 1]
            bundle = {'evidence_type': EVIDENCE, 'actual_generated_at': actual,
                      'historical_recording_clock_not_actual': True, 'market': 'HK', 'day': day,
                      'known_at': (wide.loc[date, 'close'] + pd.Timedelta(minutes=5)).isoformat(),
                      'bars': {s: {str(d.date()): {k: str(frames[s].at[d, k]) for k in ['open', 'high', 'low', 'close', 'volume']}
                                   for d in [previous, date]} for s in symbols},
                      'actions': {s: ([{'kind': 'dividends', 'date': day, 'amount': str(frames[s].at[date, 'dividend'])}]
                                      if frames[s].at[date, 'dividend'] else []) for s in symbols},
                      'forecast_sealed': False, 'monthend': False}
            if any(not frames[s].at[d, 'valid'] for s in symbols for d in [previous, date]):
                raise ValueError('Incomplete fixed-universe source bar')
            path = out / 'sources' / (day + '.json')
            path.parent.mkdir(exist_ok=True)
            immutable_json(path, bundle)
            bundles[day] = {**bundle, 'path': str(path), 'source_sha256': run.sha(path)}
        summaries = []
        for name in NAMES:
            folder = out / name
            folder.mkdir()
            policy = {**account, 'id': name + '_retrospective_scenario', 'mode': 'research_validation_paper',
                      'orders_enabled': False, 'max_target_gross': registration['max_target_gross'],
                      'created_at': bundles[str(first.date())]['known_at'], 'evidence_type': EVIDENCE,
                      'historical_recording_clock_not_actual': True, 'actual_generated_at': actual,
                      'historical_lots_verified': False, 'economic_admission': 'NOT_PROMOTED'}
            ledger = Ledger(policy)

            def seal(date):
                day = str(date.date())
                bundle = bundles[day]
                known = (pd.Timestamp(bundle['known_at']) + pd.Timedelta(minutes=1)).isoformat()
                next_date = wide.index[wide.index.get_loc(date) + 1]
                selected = run.pick(p, frames, scores, name, date)
                if selected is None:
                    raise ValueError('Missing frozen-rule decision')
                event = {'id': name + ':target:' + day, 'kind': 'target', 'known_at': known,
                         'decision_session': day, 'signal_at': wide.loc[date, 'close'].isoformat(),
                         'execute_at': wide.loc[next_date, 'open'].isoformat(),
                         'expires_at': wide.loc[next_date, 'close'].isoformat(),
                         'weights': {s: str(selected.get(s, 0)) for s in symbols},
                         'marks': {s: bundle['bars'][s][day]['close'] for s in symbols},
                         'source_path': bundle['path'], 'source_sha256': bundle['source_sha256'],
                         'evidence_type': EVIDENCE, 'historical_recording_clock_not_actual': True,
                         'rules': {s: {'known_at': known, 'valid_from': known,
                                       'valid_until': (wide.loc[next_date, 'close'] + pd.Timedelta(seconds=1)).isoformat(),
                                       'step': lots[s], 'min_qty': lots[s], 'min_notional': '0',
                                       'actual_rule_observed_at': rules['observed_at'],
                                       'historical_rule_certified': False, 'rule_meaning': 'COUNTERFACTUAL_CURRENT_LOT_ASSUMPTION'} for s in symbols}}
                ledger.apply(event)

            seal(first)
            curve = []
            for date in historical.index:
                day = str(date.date())
                bundle = bundles[day]
                events, _ = planner.build_plan(ledger, bundle, policy, bundle['known_at'], allow_targets=False)
                for event in events:
                    event.update(evidence_type=EVIDENCE, historical_recording_clock_not_actual=True)
                    ledger.apply(event)
                curve.append(detail(ledger, day))
                if date in run.monthly_dates(cal):
                    seal(date)
            snapshot = ledger.snapshot()
            audit = audit_scenario(policy, ledger.events, snapshot, curve, bundles, wide)
            matched = metrics([row['nav_less_exit_fees'] for row in curve], policy['initial_cash'])
            for key in ['net_return', 'max_close_drawdown']:
                if abs(D(matched[key]) - D(audit['independent_fee_reserve_metrics'][key])) > D('1e-20'):
                    raise ValueError('Independent comparable-metric audit failed')
            old = json.loads((ORIGINAL / (name + '_50bps.json')).read_text())
            targets = {event['decision_session']: event for event in ledger.events if event['kind'] == 'target'}
            for row in old['selections']:
                if {s: str(row['weights'].get(s, 0)) for s in symbols} != targets[row['date']]['weights']:
                    raise ValueError('Month-end factor choices changed from original comparison')
            summary = {'strategy': name, 'evidence_type': EVIDENCE, 'initial_cash_hkd': policy['initial_cash'],
                       'nav_metrics': metrics([row['nav'] for row in curve], policy['initial_cash']),
                       'nav_less_exit_fees_metrics': matched,
                       'fractional_prior_same_window': old['metrics']['2026_all'],
                       'net_return_difference_pp': str((D(matched['net_return']) - D(old['metrics']['2026_all']['net_return'])) * 100),
                       'daily_average_gross_exposure': str(sum((D(row['gross_exposure']) for row in curve), D(0)) / len(curve)),
                       'daily_minimum_gross_exposure': str(min(D(row['gross_exposure']) for row in curve)),
                       'end_positions': snapshot['positions'], 'end_dividend_receivables': curve[-1]['dividend_receivable'],
                       'targets': len(targets), 'orders': len(snapshot['orders']), 'fills': len(snapshot['fills']),
                       'canceled_unfilled_or_partial_orders': sum(order['status'] == 'canceled' for order in snapshot['orders'].values()),
                       'total_paid_model_fees': audit['total_fees'],
                       'total_modeled_execution_slippage': audit['modeled_execution_slippage_hkd'],
                       'independent_arithmetic': audit['arithmetic_audit'],
                       'promotion': 'NOT_PROMOTED', 'orders_enabled': False}
            immutable_json(folder / 'events_and_snapshot.json', {'evidence_type': EVIDENCE, 'events': ledger.events, 'snapshot': snapshot})
            immutable_json(folder / 'daily_curve.json', curve)
            immutable_json(folder / 'audit.json', audit)
            immutable_json(folder / 'summary.json', summary)
            summaries.append(summary)
            print(json.dumps(summary), flush=True)
        for path, expected in record['sources'].items():
            if run.sha(path) != expected:
                raise ValueError('An owning source changed during the scenario run')
        result = {'evidence_type': EVIDENCE, 'actual_completed_at': datetime.now(timezone.utc).isoformat(),
                  'registration_sha256': run.sha(out / 'registration.json'), 'accounts': summaries,
                  'promotion': 'NOT_PROMOTED', 'orders_enabled': False,
                  'limits': ['Posthoc known-price scenario, not independent unseen OOS or actual forward P&L.',
                             'Nov5 current board lots assumed throughout; historical lot changes unverified.',
                             'No exhaustive action certification; unpaid dividends remain nonspendable claims.',
                             'Joint execution-model difference, not attribution to one individual constraint.',
                             'Matching target gross does not imply matching realized holdings, volatility, or beta.',
                             'NAV less exit fees excludes terminal adverse exit slippage and does not model executable liquidation.']}
        immutable_json(out / 'summary.json', result)
        return 0
    except Exception as error:
        immutable_json(out / 'failure.json', {'actual_failed_at': datetime.now(timezone.utc).isoformat(),
                       'error': f'{type(error).__name__}: {error}', 'evidence_type': EVIDENCE,
                       'promotion': 'NOT_PROMOTED', 'orders_enabled': False})
        raise


if __name__ == '__main__':
    raise SystemExit(main())
