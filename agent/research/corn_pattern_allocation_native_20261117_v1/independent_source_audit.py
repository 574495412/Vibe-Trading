"""Audit actual CORN selector weights; no owner imports, optimizer, or NAV.

Only the adjacent audit JSON is written. The parent process records the actual
audit-worker exit code and preserves all earlier audit attempts in that JSON.
"""
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import time
import traceback

import exchange_calendars as xcals
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
OUTPUT = HERE / 'independent_source_audit.json'


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    value = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(chunk)
    return value.hexdigest()


def scalar_pearson(left, right):
    """Scalar Pearson arithmetic independent of numpy.corrcoef/owner helpers."""
    if all(x == left[0] for x in left) or all(x == right[0] for x in right):
        return math.nan
    n = len(left)
    left_mean = math.fsum(float(x) for x in left) / n
    right_mean = math.fsum(float(x) for x in right) / n
    a = [float(x) - left_mean for x in left]
    b = [float(x) - right_mean for x in right]
    aa = math.fsum(x * x for x in a)
    bb = math.fsum(x * x for x in b)
    if aa == 0. or bb == 0.:
        return math.nan
    return math.fsum(x * y for x, y in zip(a, b, strict=True)) / math.sqrt(aa * bb)


def price_relatives(price, blocked):
    """Use actual adjacent prices; no initial synthetic 1, padding or compression."""
    values = price.to_numpy(dtype=float)
    result = np.full(values.shape, np.nan)
    good = np.isfinite(values) & (values > 0.)
    for column in range(values.shape[1]):
        for row in range(1, values.shape[0]):
            if good[row, column] and good[row - 1, column] and not blocked.iat[row, column]:
                ratio = float(values[row, column]) / float(values[row - 1, column])
                if math.isfinite(ratio) and ratio > 0.:
                    result[row, column] = ratio
    return result


def matched_successors(values, dates, window, rho):
    """Read-only scalar source rule: pattern [i-window:i], successor i."""
    n = len(values)
    query = values[-window:].reshape(-1)
    current_valid = bool(np.isfinite(query).all() and (query > 0.).all())
    report = dict(history_rows=n, current_pattern_valid=current_valid,
        candidate_index_first=window, candidate_index_last=n - 1,
        candidate_slots=max(0, n - window), valid_candidates=0,
        excluded_unknown_pattern_or_successor=0, undefined_correlations=0,
        matched_count=0, threshold_classification_mismatches_vs_source=0,
        max_correlation_error_vs_source=0., near_threshold_cases=[],
        matched_successor_dates=[], source_weak_cases=[],
        scalar_mean_matched_correlation=None, source_mean_matched_correlation=None)
    if not current_valid:
        report['source_weak_cases'].append('CURRENT_PATTERN_UNKNOWN_NOT_UNIFORM_OR_CASH')
        return np.empty((0, values.shape[1])), report
    indices = []
    correlations = []
    source_correlations = []
    for i in range(window, n):
        pattern = values[i - window:i]
        target = values[i]
        if (not np.isfinite(pattern).all() or not (pattern > 0.).all()
                or not np.isfinite(target).all() or not (target > 0.).all()):
            report['excluded_unknown_pattern_or_successor'] += 1
            continue
        report['valid_candidates'] += 1
        flat = pattern.reshape(-1)
        correlation = scalar_pearson(query, flat)
        with np.errstate(all='ignore'):
            source = float(np.corrcoef(query, flat)[0, 1])
        if math.isfinite(correlation) and math.isfinite(source):
            report['max_correlation_error_vs_source'] = max(
                report['max_correlation_error_vs_source'], abs(correlation - source))
        elif math.isfinite(correlation) != math.isfinite(source):
            report['source_weak_cases'].append('FINITE_CORRELATION_MASK_DISAGREEMENT:%s' % dates[i])
        else:
            report['undefined_correlations'] += 1
        if (correlation >= rho) != (source >= rho):
            report['threshold_classification_mismatches_vs_source'] += 1
        if math.isfinite(correlation) and abs(correlation - rho) <= 1e-12:
            report['near_threshold_cases'].append(dict(successor_index=i,
                successor_date=str(dates[i].date()), scalar=correlation, source=source))
        if correlation >= rho:
            indices.append(i)
            correlations.append(correlation)
            source_correlations.append(source)
            assert i < n and dates[i] <= dates[-1]
            assert dates[i - 1] < dates[i]
    report['matched_count'] = len(indices)
    report['matched_successor_dates'] = [str(dates[i].date()) for i in indices]
    if correlations:
        report['scalar_mean_matched_correlation'] = math.fsum(correlations) / len(correlations)
        report['source_mean_matched_correlation'] = math.fsum(source_correlations) / len(source_correlations)
    else:
        report['source_weak_cases'].append('NO_MATCH_SOURCE_UNIFORM_REQUIRED')
    if report['undefined_correlations']:
        report['source_weak_cases'].append('CONSTANT_FLATTENED_PATTERN_CORRELATION_UNDEFINED')
    return values[indices], report


def actual_weight_certificate(C, weights, floor, tiny):
    """Concave mean-log simplex certificate evaluated at actual native weights."""
    gain = C - 1.
    # Scalar accumulation provides a second arithmetic path to matrix kernels.
    ratios = [1. + math.fsum(float(x) * float(w) for x, w in zip(row, weights, strict=True))
              for row in gain]
    mean_log = math.fsum(math.log(max(value, floor)) for value in ratios) / len(C)
    gradient = np.array([math.fsum(float(gain[i, j]) / ratios[i] for i in range(len(C))) / len(C)
                         for j in range(C.shape[1])])
    matrix_ratios = 1. + gain @ weights
    matrix_objective = float(np.mean(np.log(np.maximum(matrix_ratios, floor))))
    matrix_gradient = np.mean(gain / matrix_ratios[:, None], axis=0)
    total = math.fsum(float(x) for x in weights)
    cash = 1. - total
    multiplier = max(0., float(np.max(gradient)))
    positive = weights > tiny
    stationarity = float(np.max(np.abs(gradient[positive] - multiplier))) if positive.any() else 0.
    bound_inequality = float(np.maximum(gradient[~positive] - multiplier, 0.).max(initial=0.))
    complementarity = abs(multiplier * cash)
    # Support function of {w>=0,sum(w)<=1}: max(0,max(gradient)). A small gap
    # is a global first-order optimality certificate; it does not require a
    # unique weight vector when historical assets are indistinguishable.
    gap = multiplier - math.fsum(float(g) * float(w) for g, w in zip(gradient, weights, strict=True))
    # Retain the pre-frozen owner's exact KKT convention as the acceptance
    # gate. The support-function certificate above is additional evidence,
    # never a changed post-result solver tolerance or promotion rule.
    source_active = weights > 0.
    source_multiplier = (max(0., math.fsum(float(x) for x in gradient[source_active])
                             / int(source_active.sum())) if source_active.any() else 0.)
    source_stationarity = (float(np.max(np.abs(gradient[source_active] - source_multiplier)))
                           if source_active.any() else 0.)
    source_inactive = (float(np.maximum(gradient[~source_active] - source_multiplier, 0.).max())
                       if (~source_active).any() else 0.)
    source_complementarity = abs(source_multiplier * cash)
    source_feasibility = max(0., -float(weights.min()), float(weights.max()) - 1., total - 1.)
    return dict(mean_log_objective=mean_log, analytic_gradient=gradient.tolist(),
        sum_stock_weights=total, residual_cash_mass=cash,
        active_assets=int(positive.sum()), dual_multiplier=multiplier,
        positive_weight_stationarity_residual=stationarity,
        zero_weight_dual_inequality_residual=bound_inequality,
        cash_complementarity_residual=complementarity,
        component_KKT_residual=max(stationarity, bound_inequality, complementarity),
        frozen_KKT_residual=max(source_stationarity, source_inactive, source_complementarity),
        frozen_budget_multiplier=source_multiplier,
        frozen_stationarity_error=source_stationarity,
        frozen_inactive_dual_error=source_inactive,
        frozen_budget_complementarity_error=source_complementarity,
        frozen_feasibility_error=source_feasibility,
        simplex_global_first_order_gap=gap,
        minimum_matched_relative=float(np.min(C)), minimum_portfolio_relative=min(ratios),
        max_ratio_scalar_matrix_error=max(abs(a - b) for a, b in zip(ratios, matrix_ratios, strict=True)),
        objective_scalar_matrix_error=abs(mean_log - matrix_objective),
        gradient_scalar_matrix_max_error=float(np.max(np.abs(gradient - matrix_gradient))))


def recorded_scores(artifacts):
    """Rebuild native one-own-bar lag and five-master-row fill from raw artifacts."""
    frames = {}
    for path in sorted(artifacts.glob('ohlcv_*.csv')):
        frame = pd.read_csv(path, usecols=['trade_date', 'decision_monthly', 'score_monthly_baseline'],
                            float_precision='round_trip')
        frame.index = pd.DatetimeIndex(pd.to_datetime(frame.pop('trade_date')))
        if len(frame):
            assert frame.index.is_unique and frame.index.is_monotonic_increasing
            frames[path.stem.removeprefix('ohlcv_')] = frame
    names = sorted(frames)
    master = pd.DatetimeIndex(sorted(set().union(*(set(f.index) for f in frames.values()))))
    raw = pd.DataFrame({s: frames[s]['score_monthly_baseline'].where(
                       frames[s]['decision_monthly'].eq(1.)) for s in names}, index=master)
    # Independent ordinal sorting, including alphabetical tie order.
    strength = pd.DataFrame(0., index=master, columns=names)
    for day in master:
        observed = raw.loc[day].dropna()
        ordered = sorted(observed.index, key=lambda s: (-float(observed[s]), s))
        for rank, symbol in enumerate(ordered):
            strength.at[day, symbol] = (len(names) - rank) / len(names)
    lagged = pd.DataFrame(np.nan, index=master, columns=names)
    for symbol in names:
        own = strength[symbol].reindex(frames[symbol].index).to_numpy()
        shifted = np.r_[0., own[:-1]]
        lagged.loc[frames[symbol].index, symbol] = shifted
    return lagged.ffill(limit=5).fillna(0.), frames


def worker():
    started = time.monotonic()
    out = dict(status='running', checks_failed=0, checks=[], calls=[],
        no_owner_imports=True, no_independent_optimizer=True, no_account_NAV_math=True,
        source_requests=0, files_modified_outside_audit_JSON=0,
        source_weak_cases=[], started_at=datetime.now(timezone.utc).isoformat())

    def check(name, condition, **details):
        passed = bool(condition)
        out['checks'].append(dict(name=name, passed=passed, **details))
        out['checks_failed'] += int(not passed)

    try:
        p = read(HERE / 'protocol.json')
        native_path = HERE / 'native_results.json'
        native = read(native_path)  # Deliberately require terminal runner evidence.
        rows = native['accounts'] if isinstance(native, dict) else native
        watched = {str(HERE / 'protocol.json'): sha(HERE / 'protocol.json'),
                   str(native_path): sha(native_path),
                   str(HERE / 'signal_engine.py'): sha(HERE / 'signal_engine.py')}
        for filename in ['corn.py', 'tools.py', 'algo.py', 'LICENSE']:
            path = HERE / 'references' / filename
            watched[str(path)] = sha(path)
        check('pinned_primary_CORN_source', sha(HERE / 'references/corn.py') == p['source_sha256'])
        check('frozen_single_expert_contract', p['method']['window'] == 5 and p['method']['rho'] == .1
              and p['method']['certificate']['KKT_absolute_tolerance'] == 1e-7)
        for name, item in p['inputs'].items():
            check('input_SHA:' + name, sha(item['path']) == item['sha256'])
            watched[item['path']] = item['sha256']
        price = pd.read_csv(p['inputs']['price']['path'], index_col=0, parse_dates=True,
                            float_precision='round_trip')
        flags = pd.read_csv(p['inputs']['blocked']['path'], index_col=0, parse_dates=True,
                            float_precision='round_trip')
        calendar = xcals.get_calendar('XNYS', start=price.index[0] - pd.Timedelta(days=10),
                                      end=price.index[-1] + pd.Timedelta(days=10))
        check('exact_full_XNYS_price_and_known_flag_axes', price.index.equals(flags.index)
              and price.columns.equals(flags.columns) and price.shape == (1695, 495)
              and price.index.equals(calendar.sessions_in_range(price.index[0], price.index[-1]))
              and not flags.isna().any().any()
              and all(pd.api.types.is_bool_dtype(t) for t in flags.dtypes))
        ratios = price_relatives(price, flags)
        check('no_synthetic_first_relative', np.isnan(ratios[0]).all())
        out['input_counts'] = dict(price_cells=price.size, known_flag_cells=flags.size,
            true_blocked_cells=int(flags.to_numpy().sum()),
            finite_price_relatives=int(np.isfinite(ratios).sum()),
            unknown_price_relatives=int(np.isnan(ratios).sum()),
            first_row_synthetic_relatives=0,
            event_masks_only_flagged_session_ratio=True)
        corn_rows = [r for r in rows if r.get('policy') == 'corn']
        check('two_terminal_CORN_attempts', len(corn_rows) == 2)
        out['native_failed_or_UNKNOWN_CORN'] = [
            {k: v for k, v in row.items() if k in ['key', 'policy', 'cost', 'complete', 'native_status', 'native_error', 'error']}
            for row in corn_rows if not row.get('complete', False)]
        complete = [row for row in corn_rows if row.get('complete', False)]
        comparisons = p['budget_by_execution']
        tolerance = p['method']['certificate']['KKT_absolute_tolerance']
        feasibility = p['method']['certificate']['feasibility_tolerance']
        tiny = p['method']['certificate']['tiny_bound_clip']
        floor = p['method']['certificate']['cash_floor']
        for account in complete:
            run = Path(account['run_dir'])
            artifacts = run / 'artifacts'
            traces = read(artifacts / 'selector_state_trace.json')
            watched[str(artifacts / 'selector_state_trace.json')] = sha(artifacts / 'selector_state_trace.json')
            score_panel, frames = recorded_scores(artifacts)
            actual_days = [pd.Timestamp(t['timestamp']).date().isoformat() for t in traces]
            check('actual_42_selector_calls:' + account['key'], len(traces) == 42
                  and actual_days == sorted(comparisons), actual_trace_count=len(traces))
            for trace in traces:
                execution = pd.Timestamp(trace['timestamp']).date().isoformat()
                decision, budget = comparisons[execution]
                stamp = pd.Timestamp(execution)
                state = trace['state']
                check('causal_decision_clock:' + account['key'] + ':' + execution,
                      decision < execution and calendar.previous_session(stamp) == pd.Timestamp(decision))
                available = score_panel.loc[stamp]
                ordered = sorted((s for s in available.index if available[s] > 0.),
                                 key=lambda s: (-float(available[s]), s))
                incumbents = [s for s in ordered if s in state['positions']][:10]
                protected = set(incumbents[:max(0, len(incumbents) - 1)])
                additions = [s for s in ordered if s not in protected][:10 - len(protected)]
                selected = sorted(protected.union(additions)) if len(ordered) >= 10 else []
                actual = trace['selected']
                check('funded_Top10_drop1_members:' + account['key'] + ':' + execution,
                      sorted(actual) == selected and len(selected) == 10,
                      expected=selected, actual=sorted(actual),
                      held_before=sorted(state['positions']), protected=sorted(protected))
                columns = price.columns.get_indexer(selected)
                if (columns < 0).any():
                    raise ValueError('Selected execution-only successor lacks admitted CORN alpha-price history')
                end = price.index.get_loc(pd.Timestamp(decision)) + 1
                history = ratios[:end, columns]
                C, matching = matched_successors(history, price.index[:end], 5, .1)
                current_valid = matching['current_pattern_valid']
                # If the actual wrapper produced a selected map for an invalid
                # current pattern, it silently substituted a result for UNKNOWN.
                check('current_pattern_not_cash_fallback:' + account['key'] + ':' + execution,
                      current_valid, actual_selected_present=bool(actual))
                if not current_valid:
                    raise ValueError('Actual successful selector returned weights for an UNKNOWN current pattern')
                weights = np.array([float(actual[s]) / budget for s in selected])
                total = math.fsum(float(x) for x in weights)
                feasible = bool(np.isfinite(weights).all() and (weights >= -feasibility).all()
                                and total <= 1. + feasibility)
                check('cash_simplex_and_original_budget:' + account['key'] + ':' + execution,
                      feasible and .5 <= budget <= 1., normalized_stock_mass=total,
                      actual_target_stock_mass=math.fsum(float(v) for v in actual.values()),
                      original_budget=budget)
                check('scalar_Pearson_matches_source_threshold:' + account['key'] + ':' + execution,
                      matching['threshold_classification_mismatches_vs_source'] == 0
                      and matching['max_correlation_error_vs_source'] <= 1e-12,
                      classification_mismatches=matching['threshold_classification_mismatches_vs_source'],
                      max_absolute_error=matching['max_correlation_error_vs_source'])
                record = dict(account_key=account['key'], execution=execution, decision=decision,
                    selected=selected, budget=budget, normalized_actual_weights=weights.tolist(),
                    matching=matching, current_pattern_or_successor_never_after_decision=True)
                if len(C):
                    check('matched_convex_domain:' + account['key'] + ':' + execution,
                          bool((C >= floor).all()), minimum_relative=float(np.min(C)))
                    certificate = actual_weight_certificate(C, weights, floor, tiny)
                    record['certificate'] = certificate
                    check('actual_weight_KKT:' + account['key'] + ':' + execution,
                          feasible and certificate['frozen_KKT_residual'] <= tolerance
                          and certificate['frozen_feasibility_error'] <= feasibility,
                          frozen_KKT_residual=certificate['frozen_KKT_residual'],
                          frozen_feasibility_error=certificate['frozen_feasibility_error'],
                          additional_global_first_order_gap=certificate['simplex_global_first_order_gap'],
                          tolerance=tolerance)
                else:
                    error = float(np.max(np.abs(weights - 1. / len(weights))))
                    record['no_match_uniform_max_error'] = error
                    record['certificate'] = dict(sum_stock_weights=total,
                        residual_cash_mass=1. - total, active_assets=int((weights > tiny).sum()),
                        no_match_uniform_reference=True)
                    check('actual_no_match_source_uniform:' + account['key'] + ':' + execution,
                          error <= 1e-12, max_absolute_error=error)
                if matching['source_weak_cases']:
                    out['source_weak_cases'].append(dict(account=account['key'], execution=execution,
                                                        cases=matching['source_weak_cases']))
                out['calls'].append(record)
        expected_count = 42 * len(complete)
        check('actual_CORN_trace_total', len(out['calls']) == expected_count,
              complete_CORN_accounts=len(complete), actual_trace_count=len(out['calls']),
              expected_if_both_completed=84)
        out['complete_CORN_accounts'] = len(complete)
        out['actual_CORN_selector_calls'] = len(out['calls'])
        out['actual_current_invalid_calls'] = sum(not c['matching']['current_pattern_valid'] for c in out['calls'])
        certificates = [c['certificate'] for c in out['calls'] if 'mean_log_objective' in c['certificate']]
        out['summary'] = dict(
            matched_successor_observations=sum(c['matching']['matched_count'] for c in out['calls']),
            valid_pattern_successor_candidates=sum(c['matching']['valid_candidates'] for c in out['calls']),
            excluded_unknown_pattern_successor_candidates=sum(c['matching']['excluded_unknown_pattern_or_successor'] for c in out['calls']),
            undefined_correlation_candidates=sum(c['matching']['undefined_correlations'] for c in out['calls']),
            no_match_uniform_calls=sum(c['matching']['matched_count'] == 0 for c in out['calls']),
            nonzero_cash_mass_calls=sum(c['certificate']['residual_cash_mass'] > 1e-10 for c in out['calls']),
            minimum_cash_mass=min((c['certificate']['residual_cash_mass'] for c in out['calls']), default=None),
            maximum_cash_mass=max((c['certificate']['residual_cash_mass'] for c in out['calls']), default=None),
            min_active_assets=min((c['certificate']['active_assets'] for c in out['calls']), default=None),
            max_active_assets=max((c['certificate']['active_assets'] for c in out['calls']), default=None),
            max_correlation_error_vs_source=max((c['matching']['max_correlation_error_vs_source'] for c in out['calls']), default=None),
            max_component_KKT_residual=max((c['component_KKT_residual'] for c in certificates), default=None),
            max_frozen_KKT_residual=max((c['frozen_KKT_residual'] for c in certificates), default=None),
            max_global_first_order_gap=max((c['simplex_global_first_order_gap'] for c in certificates), default=None),
            max_objective_float_error=max((c['objective_scalar_matrix_error'] for c in certificates), default=None),
            max_gradient_float_error=max((c['gradient_scalar_matrix_max_error'] for c in certificates), default=None))
        changed = [path for path, digest in watched.items() if sha(path) != digest]
        check('all_read_sources_and_actual_traces_unchanged', not changed, changed_paths=changed)
        out['source_evidence_hashes'] = watched
        out['audit_script_sha256'] = sha(__file__)
        out['KKT_multiple_optima_policy'] = 'Certify the actual w on the cash simplex; no optimizer or uniqueness-by-weight comparison.'
        out['current_invalid_scope'] = 'Actual invalid current patterns must fail native execution; absence of such actual calls is not a synthetic guard proof.'
        out['status'] = ('failed' if out['checks_failed'] else
                         'passed' if len(complete) == 2 else 'incomplete_native_UNKNOWN')
    except Exception:
        out['status'] = 'failed'
        out['checks_failed'] += 1
        out['exception'] = traceback.format_exc()
    out['finished_at'] = datetime.now(timezone.utc).isoformat()
    out['elapsed_seconds'] = time.monotonic() - started
    return out


def main():
    if '--worker' in sys.argv:
        report = worker()
        print(json.dumps(report, ensure_ascii=False, allow_nan=False), flush=True)
        return 0 if report['status'] == 'passed' else 1
    previous = read(OUTPUT) if OUTPUT.exists() else None
    start = datetime.now(timezone.utc).isoformat()
    completed = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--worker'],
                               text=True, capture_output=True, check=False)
    try:
        report = json.loads(completed.stdout)
    except Exception:
        report = dict(status='failed', checks_failed=1,
                      worker_stdout=completed.stdout, JSON_parse_traceback=traceback.format_exc())
    report['actual_subprocess'] = dict(command=[sys.executable, str(Path(__file__).resolve()), '--worker'],
        started_at=start, finished_at=datetime.now(timezone.utc).isoformat(),
        exit_code=completed.returncode, stderr=completed.stderr,
        stdout_sha256=hashlib.sha256(completed.stdout.encode()).hexdigest())
    history = previous.get('attempt_history', []) if previous else []
    if previous:
        history = history + [{k: v for k, v in previous.items() if k != 'attempt_history'}]
    report['attempt_history'] = history
    OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
    print(json.dumps({k: report.get(k) for k in ['status', 'checks_failed',
        'complete_CORN_accounts', 'actual_CORN_selector_calls', 'summary', 'exception']},
        ensure_ascii=False, allow_nan=False), flush=True)
    return completed.returncode


if __name__ == '__main__':
    raise SystemExit(main())
