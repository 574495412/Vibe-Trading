"""Reconstruct versioned-close account audits from a sealed local export.

This checks only arithmetic and the supplied observations. It does not prove
that the observations, source transformations, identity, timestamps, corporate
actions, prices or fills are authentic or complete. This is not admission.
"""
from dataclasses import asdict, fields
from hashlib import sha256
from math import isfinite
from pathlib import Path
import argparse
import json

import numpy as np
import pandas as pd

from research.high_quality_factors.account_path_diagnostics import describe_account_path
from research.high_quality_factors.asof_input_bundle import read_asof_bundle
from research.high_quality_factors.asof_membership_audit import audit_asof_membership
from research.high_quality_factors.asof_research_runner import _code_hashes, _protocol_hashes
from research.high_quality_factors.asof_signal_audit import audit_asof_signals
from research.high_quality_factors.asof_versioned_close_runner import verify_versioned_close_export, _source_hashes
from research.high_quality_factors.asof_zero_fee_comparison import _sources, _protocols
from research.high_quality_factors.calendar_check import check_xnys_calendar
from research.high_quality_factors.cash_replay import INITIAL_CASH, CorporateAction
from research.high_quality_factors.evaluation import evaluate_oos
from research.high_quality_factors.input_bundle import _file_bytes, _load_json, _read_parquet_checked
from research.high_quality_factors.ledger_audit import audit_ledger, audit_zero_fee_ledger
from research.high_quality_factors.membership import membership_at_close
from research.high_quality_factors.research_runner import _frozen_signals, _json_hash
from research.high_quality_factors.strategy_audit import audit_orders_from_scores, audit_zero_fee_orders_from_scores
from research.high_quality_factors.tradability import opens_as_known_at_session


def _json(path):
    return _load_json(_file_bytes(path))


def _selections(rows, signals):
    if not isinstance(rows, list) or len(rows) != len(signals):
        raise ValueError('invalid selections length')
    result = {}
    for row, signal in zip(rows, signals):
        if not isinstance(row, dict) or set(row) != {'date', 'ids'}:
            raise ValueError('invalid selections row')
        date = pd.Timestamp(row['date'])
        ids = row['ids']
        if date.tz is None or date != signal or (ids is not None and
                (not isinstance(ids, list) or any(not isinstance(x, str) or not x for x in ids)
                 or len(ids) != len(set(ids)))):
            raise ValueError('invalid selections date or IDs')
        result[signal] = None if ids is None else tuple(ids)
    return result


def _same_frame(actual, expected, name):
    try:
        pd.testing.assert_frame_equal(actual, expected, check_exact=True)
    except AssertionError as exc:
        raise ValueError(f'{name} mismatch') from exc


def _same_json(actual, expected, name):
    if _json_hash(actual) != _json_hash(expected):
        raise ValueError(f'{name} mismatch')


def _checked_period_return(daily, mask, *, available=True):
    """Recompute a return from account NAV; do not use stored return fields."""
    if not available:
        return None
    indices = np.flatnonzero(mask)
    if not len(indices) or indices[0] == 0:
        return None
    anchor = float(daily['nav'].iloc[indices[0] - 1])
    end = float(daily['nav'].iloc[indices[-1]])
    if not isfinite(anchor) or not isfinite(end) or anchor <= 0 or end < 0:
        return None
    result = end / anchor - 1.0
    return result if isfinite(result) else None


def _check_period(comparison, values, name):
    """Check all four independent returns and their derived differences."""
    nc, nb, zc, zb = values
    def difference(left, right):
        if left is None or right is None:
            return None
        value = left - right
        return value if isfinite(value) else None
    expected = {
        'net_candidate': nc, 'net_benchmark': nb,
        'zero_fee_candidate': zc, 'zero_fee_benchmark': zb,
        'net_excess': difference(nc, nb), 'zero_fee_excess': difference(zc, zb),
        'candidate_zero_minus_net': difference(zc, nc),
        'benchmark_zero_minus_net': difference(zb, nb),
        'status': 'AVAILABLE' if all(value is not None for value in values) else 'UNKNOWN',
    }
    _same_json(comparison, expected, name)


def _check_comparison(comparison, accounts, paths, evaluation):
    """Recheck 2005–2025 and OOS against independently audited NAV paths."""
    keys = [('net', 'candidate'), ('net', 'benchmark'),
            ('zero', 'candidate'), ('zero', 'benchmark')]
    for year in range(2005, 2026):
        values = []
        for key in keys:
            daily = accounts[key]['daily']
            years = daily.index.tz_convert('America/New_York').year
            available = paths[key].get('years', {}).get(str(year), {}).get('status') == 'AVAILABLE'
            values.append(_checked_period_return(daily, years == year, available=available))
        _check_period(comparison['annual'][str(year)], values, f'comparison year {year}')
    values = []
    for key in keys:
        daily = accounts[key]['daily']
        years = daily.index.tz_convert('America/New_York').year
        # Net OOS metrics are absent when the frozen evaluator cannot produce
        # account statistics; zero-fee values have their own NAV-only rule.
        available = key[0] == 'zero' or getattr(evaluation, key[1]) is not None
        values.append(_checked_period_return(daily, (years >= 2022) & (years <= 2025),
                                             available=available))
    _check_period(comparison['oos_2022_2025'], values, 'comparison OOS')


def reaudit_versioned_close_export(directory):
    """Recompute conditional checks. A successful return is always UNKNOWN.

    Raises if bytes, run version, frozen schedule, observations, accounts,
    selection or previously reported audits disagree. This does not reproduce
    market data provenance and is not a trading or economic admission gate.
    """
    root = Path(directory)
    verify_versioned_close_export(root)
    initial_manifest = _file_bytes(root / 'manifest.json')
    net_root, zero_root = root / 'net', root / 'zero_fee'
    net_manifest, zero_manifest = _json(net_root / 'manifest.json'), _json(zero_root / 'manifest.json')
    net_receipt, zero_receipt = _json(net_root / 'research_receipt.json'), _json(zero_root / 'comparison_receipt.json')
    outer_receipt = _json(root / 'receipt.json')
    auditor_path = Path(__file__).resolve()
    auditor_hash = sha256(auditor_path.read_bytes()).hexdigest()
    if (net_receipt['code_sha256'] != _code_hashes() or net_receipt['protocol_sha256'] != _protocol_hashes()
            or zero_receipt['source_sha256'] != _sources() or zero_receipt['protocol_sha256'] != _protocols()
            or outer_receipt['source_sha256'] != _source_hashes()):
        raise ValueError('auditor source or protocol differs from recorded run')
    frames, actions, _, _ = read_asof_bundle(root / 'input')
    calendar, closes = frames['raw_close'].index, frames['raw_close']
    opening = frames['session_open_at']
    closing = pd.Series(calendar, index=calendar)
    signals = list(_frozen_signals(calendar))
    check_xnys_calendar(calendar, opening, start='2004-01-01', end='2026-01-02')
    if _json(net_root / 'signal_dates.json') != [x.isoformat() for x in signals]:
        raise ValueError('signal schedule mismatch')

    def frame(base, manifest, name):
        return _read_parquet_checked(base / name, manifest['files'][name])

    view = membership_at_close(frames['membership'], frames['membership_known_at'])
    member_reasons = frame(net_root, net_manifest, 'membership_reasons.parquet')
    _same_frame(member_reasons, view.reason, 'membership reasons')
    member_audit = audit_asof_membership(frames['membership'], frames['membership_known_at'],
                                          signals, view.eligible, member_reasons)
    _same_json(member_audit, _json(net_root / 'membership_audit.json'), 'membership audit')
    if (member_audit['membership_conformance'] != 'pass' or
            member_audit['cells_checked'] != len(signals) * len(closes.columns)):
        raise ValueError('incomplete membership audit')
    execution = opens_as_known_at_session(frames['raw_open'], frames['trade_status'],
                                          frames['trade_status_known_at'], opening)
    for name, expected in [('execution_open.parquet', execution.masked_open),
                           ('execution_allowed.parquet', execution.can_execute),
                           ('tradability_reasons.parquet', execution.reason)]:
        _same_frame(frame(net_root, net_manifest, name), expected, name)
    signal_scores = frame(net_root, net_manifest, 'asof_scores.parquet')
    signal_reasons = frame(net_root, net_manifest, 'asof_reasons.parquet')
    observations = frame(net_root, net_manifest, 'asof_observations.parquet')
    signal_audit = audit_asof_signals(frames['versions'], calendar, view.eligible, signals,
                                     signal_scores, signal_reasons, observations)
    _same_json(signal_audit, _json(net_root / 'signal_audit.json'), 'signal audit')
    if signal_audit.get('signal_conformance') not in {'pass', 'unknown'}:
        raise ValueError('invalid signal audit result')
    scores = pd.DataFrame(np.nan, index=calendar, columns=closes.columns)
    scores.loc[signals] = signal_scores
    _same_frame(frame(net_root, net_manifest, 'scores.parquet'), scores, 'full score panel')
    action_table = pd.DataFrame([asdict(action) for action in actions],
                                columns=[f.name for f in fields(CorporateAction)])
    paths, accounts, selections, account_coverage = {}, {}, {}, {}
    for scenario, base, manifest in [('net', net_root, net_manifest), ('zero', zero_root, zero_manifest)]:
        for label in ('candidate', 'benchmark'):
            prefix = label if scenario == 'net' else 'zero_' + label
            values = {field: frame(base, manifest, f'{prefix}_{field}.parquet')
                      for field in ('daily', 'positions', 'orders', 'events', 'stock_receivables')}
            chosen = _selections(_json(base / f'{prefix}_selections.json'), signals)
            if scenario == 'zero' and chosen != selections[label]:
                raise ValueError('zero-fee selections differ from net')
            if scenario == 'net':
                selections[label] = chosen
            ledger_fn = audit_ledger if scenario == 'net' else audit_zero_fee_ledger
            order_fn = audit_orders_from_scores if scenario == 'net' else audit_zero_fee_orders_from_scores
            ledger = ledger_fn(values['daily'], values['positions'], values['orders'], values['events'],
                               execution.masked_open, closes, opening, closing, values['stock_receivables'])
            order = order_fn(execution.masked_open, closes, frames['membership'], frames['membership_known_at'],
                             scores, values['daily'], values['positions'], values['orders'], chosen,
                             values['events'], action_table, benchmark=label == 'benchmark',
                             stock_receivables=values['stock_receivables'])
            if order.get('signal_dates') != len(signals):
                raise ValueError('order audit did not cover frozen schedule')
            _same_json(ledger, _json(base / f'{prefix}_ledger_audit.json'), prefix + ' ledger audit')
            _same_json(order, _json(base / f'{prefix}_order_audit.json'), prefix + ' order audit')
            path = describe_account_path(values['daily'], values['positions'], closes, values['orders'],
                                         values['stock_receivables'], initial_nav=INITIAL_CASH,
                                         membership_reasons=member_reasons, tradability_reasons=execution.reason,
                                         signal_dates=signals)
            _same_json(path, _json(base / f'{prefix}_path_diagnostics.json'), prefix + ' path diagnostics')
            paths[scenario, label], accounts[scenario, label] = path, values
            account_coverage[prefix] = {
                'ledger_arithmetic': ledger['arithmetic'], 'sessions_checked': ledger['sessions'],
                'order_conformance_given_scores': order['order_conformance_given_scores'],
                'signal_dates_checked': order['signal_dates'],
                'selected_signal_dates': order['selected_signal_dates'], 'orders_checked': order['orders_checked'],
            }
    evaluation = evaluate_oos(accounts['net', 'candidate']['daily'], accounts['net', 'candidate']['orders'],
                              accounts['net', 'benchmark']['daily'], accounts['net', 'benchmark']['orders'],
                              expected_calendar=calendar, session_opens=opening,
                              evidence={'pit': None, 'calendar': None, 'ledger': None, 'independent_audit': None})
    if evaluation.status != 'UNKNOWN':
        raise ValueError('unadmitted evaluation cannot be promoted')
    _same_json(asdict(evaluation), _json(net_root / 'evaluation.json'), 'net evaluation')
    _check_comparison(_json(zero_root / 'comparison.json'), accounts, paths, evaluation)
    if _file_bytes(root / 'manifest.json') != initial_manifest:
        raise ValueError('export changed during audit')
    verify_versioned_close_export(root)
    if (sha256(auditor_path.read_bytes()).hexdigest() != auditor_hash
            or net_receipt['code_sha256'] != _code_hashes() or net_receipt['protocol_sha256'] != _protocol_hashes()
            or zero_receipt['source_sha256'] != _sources() or zero_receipt['protocol_sha256'] != _protocols()
            or outer_receipt['source_sha256'] != _source_hashes()):
        raise ValueError('audit code or protocol changed during audit')
    return {'status': 'UNKNOWN', 'outcome': 'CONDITIONAL_REAUDIT_COMPLETED',
            'export_manifest_sha256': sha256(initial_manifest).hexdigest(),
            'auditor_file_sha256': auditor_hash,
            'signal_conformance': signal_audit['signal_conformance'],
            'effective_signal_dates': signal_audit['effective_signal_dates'],
            'trace_rows_checked': signal_audit['trace_rows_checked'],
            'signal_dates_checked': len(signals), 'accounts_checked': 4,
            'account_coverage': account_coverage,
            'zero_comparison_metrics': 'recomputed_from_conditional_account_nav',
            'limitations': ['Checks are conditional on supplied inputs and selected accounting model.',
                            'Source authenticity, completeness, rights, transformations, data vintages and fills remain unverified.',
                            'File checksums are not signatures; loaded code is not attested to the recorded runtime.',
                            'No data, factor, economic, paper or live admission is established.']}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('export_directory')
    args = parser.parse_args(argv)
    print(json.dumps(reaudit_versioned_close_export(args.export_directory), ensure_ascii=False, sort_keys=True))


if __name__ == '__main__':
    main()
