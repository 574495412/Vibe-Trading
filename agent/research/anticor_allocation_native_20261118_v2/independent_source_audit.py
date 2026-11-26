"""Independent stable Anticor allocation audit; no archived source or NAV simulation.

--preflight compares three real native probes before accounts. Default mode
requires terminal native results and reconciles the actual selector traces.
The oracle uses independent NumPy windows and explicit claim/transfer loops.
Only native pure mathematics is called for synthetic parity checks. Real-data
comparisons read recorded native outputs, never invoke an account or strategy.
"""
from datetime import datetime, timezone
from decimal import Decimal, localcontext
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
ROOT = HERE.parents[2]
PROTOCOL_SHA = 'b9d4a76fc8a4b18f739a0cf49fff1bf1436a7c7a5a9d2270da661d749baae1f1'
# Frozen before real probe/account inspection. Independent window reductions
# differ from pandas rolling compensation at roughly machine precision before
# division by small return variances. Do not tune this after observing results.
WEIGHT_ATOL = 1e-8
MASS_ATOL = 1e-10


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    value = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(chunk)
    return value.hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat()


def price_relatives(price, blocked):
    """Independent adjacent actual-calendar observations; no loader imports."""
    values = price.to_numpy(dtype=float)
    result = np.full(values.shape, np.nan)
    for j in range(values.shape[1]):
        for t in range(1, values.shape[0]):
            left, right = values[t - 1, j], values[t, j]
            if (math.isfinite(left) and left > 0 and math.isfinite(right)
                    and right > 0 and not bool(blocked.iat[t, j])):
                relative = right / left
                if math.isfinite(relative) and relative > 0:
                    result[t, j] = relative
    return result


def window_statistics(older, current, *, centered=False):
    """M[i,j] current i/older j; population moments, never source helpers."""
    mu = np.mean(current, axis=0)
    old_mu = np.mean(older, axis=0)
    if centered:
        a, b = current - mu, older - old_mu
        var_now, var_old = np.mean(a * a, axis=0), np.mean(b * b, axis=0)
        covariance = (a.T @ b) / len(current)
    else:
        var_now = np.mean(current * current, axis=0) - mu * mu
        var_old = np.mean(older * older, axis=0) - old_mu * old_mu
        covariance = np.mean(current[:, :, None] * older[:, None, :], axis=0)
        covariance -= mu[:, None] * old_mu[None, :]
    matrix = np.full(covariance.shape, np.nan)
    for i in range(len(mu)):
        for j in range(len(mu)):
            # Native declared guard excludes either negative variance, even
            # when a product of two small negative values would be positive.
            if var_now[i] > 0. and var_old[j] > 0.:
                denominator = math.sqrt(float(var_now[i] * var_old[j]))
                if denominator:
                    matrix[i, j] = float(covariance[i, j]) / denominator
                elif covariance[i, j] != 0.:
                    matrix[i, j] = math.copysign(math.inf, covariance[i, j])
    if np.isinf(matrix).any():
        raise ValueError('Independent correlation is infinite: UNKNOWN')
    return mu, matrix, var_now, var_old


def transfer_step(weights, mu, matrix, *, transpose=False, self_bonus=True):
    """Independent explicit donor claims and transfer, without renormalization."""
    m = len(weights)
    claims = np.zeros((m, m))
    matrix = matrix.T if transpose else matrix
    for i in range(m):
        for j in range(m):
            if i == j or not mu[i] > mu[j] or not matrix[i, j] > 0:
                continue
            claims[i, j] = matrix[i, j]
            if self_bonus and matrix[i, i] < 0:
                claims[i, j] += abs(matrix[i, i])
            if self_bonus and matrix[j, j] < 0:
                claims[i, j] += abs(matrix[j, j])
    transfers = np.zeros((m, m))
    for i in range(m):
        total = float(np.sum(claims[i]))
        if total != 0.:
            for j in range(m):
                transfers[i, j] = float(weights[i]) * float(claims[i, j]) / total
    # Real-arithmetic source equivalence: a positive-claim donor transfers
    # its entire prior weight. Retain exactly zero for it; never subtract two
    # almost-equal float totals and never clip or renormalize a result.
    retained = np.array([0. if np.any(claims[i] > 0.) else weights[i] for i in range(m)])
    following = retained + np.sum(transfers, axis=0)
    return following, claims, transfers


def replay(values, window=30, *, transpose=False, logarithms=False, drift=False):
    """Pure allocation oracle on the full unchanged calendar, including last row."""
    values = np.asarray(values, dtype=float)
    if values.ndim != 2 or values.shape[1] == 0:
        raise ValueError('nonempty asset dimension required')
    n, m = values.shape
    weights = np.full(m, 1. / m)
    stats = dict(history_rows=n, complete_window_steps=0,
                 unknown_window_steps=0, transfer_steps=0, warmup_rows=min(n, 2 * window - 1),
                 maximum_mass_error=0., minimum_raw_weight=float(weights.min()),
                 final_asof_update_included=True, final_statistics=None)
    if n < 2 * window:
        stats['warmup'] = True
        return weights, stats
    if not (np.isfinite(values[-2 * window:]).all() and (values[-2 * window:] > 0).all()):
        raise ValueError('final complete60 finitepositive rows required: UNKNOWN')
    stats['warmup'] = False
    working = np.log(values) if logarithms else values
    for t in range(2 * window - 1, n):
        panel = values[t - 2 * window + 1:t + 1]
        if not (np.isfinite(panel).all() and (panel > 0).all()):
            stats['unknown_window_steps'] += 1
            continue
        older = working[t - 2 * window + 1:t - window + 1]
        current = working[t - window + 1:t + 1]
        mu, matrix, now_var, old_var = window_statistics(older, current)
        if drift:
            weights = weights * values[t] / np.dot(weights, values[t])
        weights_before = weights.copy()
        weights, claims, transfers = transfer_step(weights, mu, matrix, transpose=transpose)
        stats['complete_window_steps'] += 1
        stats['transfer_steps'] += int(bool((transfers != 0).any()))
        error = abs(float(np.sum(weights)) - 1.)
        stats['maximum_mass_error'] = max(stats['maximum_mass_error'], error)
        stats['minimum_raw_weight'] = min(stats['minimum_raw_weight'], float(weights.min()))
        if not np.isfinite(weights).all() or weights.min() < -1e-12 or error > MASS_ATOL:
            raise ValueError('independent recursive weight numeric guard: UNKNOWN')
        if t == n - 1:
            stats['final_statistics'] = dict(mu=mu.tolist(),
                correlation=[[float(x) if math.isfinite(x) else None for x in row] for row in matrix],
                current_variance=now_var.tolist(), previous_variance=old_var.tolist(),
                positive_claims=int((claims > 0).sum()),
                negative_self_correlations=int((np.diag(matrix) < 0).sum()),
                undefined_correlations=int(np.isnan(matrix).sum()),
                claims=claims.tolist(), transfers=transfers.tolist(),
                weights_before_update=weights_before.tolist())
    if (weights < 0).any():
        raise ValueError('negative raw terminal weight: UNKNOWN')
    return weights, stats


def recorded_scores(artifacts):
    """Recreate native own-bar lag/five-master-row fill, without engine imports."""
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
    strength = pd.DataFrame(0., index=master, columns=names)
    for day in master:
        observed = raw.loc[day].dropna()
        ordered = sorted(observed.index, key=lambda s: (-float(observed[s]), s))
        for rank, symbol in enumerate(ordered):
            strength.at[day, symbol] = (len(names) - rank) / len(names)
    lagged = pd.DataFrame(np.nan, index=master, columns=names)
    for symbol in names:
        own = strength[symbol].reindex(frames[symbol].index).to_numpy()
        lagged.loc[frames[symbol].index, symbol] = np.r_[0., own[:-1]]
    return lagged.ffill(limit=5).fillna(0.)


def diagnostic_checks(check, diagnostic, expected, stats, key, decision):
    """Reconcile saved last-window statistics and actual last-row update."""
    check('diagnostic_recursive_counts:' + key,
          diagnostic['history_rows'] == stats['history_rows']
          and diagnostic['complete_window_steps'] == stats['complete_window_steps']
          and diagnostic['incomplete_window_steps'] == stats['unknown_window_steps'],
          independent_transfer_steps=stats['transfer_steps'],
          native_transfer_steps=diagnostic['transfer_steps'],
          transfer_count_is_diagnostic='tiny residual donor weights can alter nonzero-transfer counts without changing bounded weight parity')
    if stats['warmup']:
        check('diagnostic_warmup:' + key, diagnostic['warmup']
              and not diagnostic['terminal_next_day_update_applied'])
        return
    final = stats['final_statistics']
    check('diagnostic_actual_last_asof_update:' + key,
          not diagnostic['warmup'] and diagnostic['terminal_next_day_update_applied']
          and diagnostic['last_update_date'] == decision)
    for owner_key, reference_key in [('final_means', 'mu'),
            ('final_correlations', 'correlation'), ('final_claims', 'claims'),
            ('final_transfers', 'transfers'), ('final_weights_before_update', 'weights_before_update')]:
        actual = np.asarray(diagnostic[owner_key], dtype=float)
        reference = np.asarray(final[reference_key], dtype=float)
        mask_same = actual.shape == reference.shape and np.array_equal(np.isnan(actual), np.isnan(reference))
        defined = np.isfinite(actual) & np.isfinite(reference) if actual.shape == reference.shape else np.zeros(0, bool)
        error = float(np.max(np.abs(actual[defined] - reference[defined]))) if defined.any() else 0.
        check('diagnostic_independent_' + owner_key + ':' + key,
              mask_same and error <= WEIGHT_ATOL, maximum_absolute_error=error,
              same_undefined_mask=mask_same, tolerance=WEIGHT_ATOL)
    before = np.asarray(diagnostic['final_weights_before_update'])
    transfer = np.asarray(diagnostic['final_transfers'])
    claims = np.asarray(diagnostic['final_claims'])
    retained = np.where(np.any(claims > 0., axis=1), 0., before)
    last = retained + np.sum(transfer, axis=0)
    check('diagnostic_simultaneous_last_update:' + key,
          np.max(np.abs(last - expected)) <= WEIGHT_ATOL,
          maximum_absolute_error=float(np.max(np.abs(last - expected))))


def decimal_mass_checks(check, out):
    """80-digit reference proof on fixed synthetic nonnegative donor claims.

    No data/strategy selection or wealth process enters this calculation.
    Exact binary64 input values are promoted with Decimal.from_float. Finite
    precision Decimal residuals are reported; no residual is reassigned.
    """
    fixtures = [
        ('mixed_donors', [.2, .3, .5], [[0., .7, .3], [0., 0., 0.], [.1, .2, 0.]]),
        ('one_whole_donor', [1., 0., 0.], [[0., .17, .83], [0., 0., 0.], [0., 0., 0.]]),
        ('no_claims', [.1, .2, .7], [[0., 0., 0.], [0., 0., 0.], [0., 0., 0.]]),
        ('different_scales', [.1, .2, .7], [[0., 1e-12, .8], [.2, 0., .4], [.9, .1, 0.]]),
    ]
    reports = []
    with localcontext() as context:
        context.prec = 80
        zero = Decimal(0)
        for name, initial, claims in fixtures:
            weights = [Decimal.from_float(float(x)) for x in initial]
            matrix = [[Decimal.from_float(float(x)) for x in row] for row in claims]
            transfers = [[zero for _ in weights] for _ in weights]
            retained, row_errors = [], []
            for i, row in enumerate(matrix):
                total = sum(row, zero)
                retained.append(zero if total > zero else weights[i])
                if total > zero:
                    transfers[i] = [weights[i] * claim / total for claim in row]
                    row_errors.append(abs(sum(transfers[i], zero) - weights[i]))
                else:
                    row_errors.append(zero)
            result = [retained[j] + sum((row[j] for row in transfers), zero)
                      for j in range(len(weights))]
            row_error = max(row_errors)
            mass_error = abs(sum(result, zero) - sum(weights, zero))
            check('Decimal80_whole_donor_row_mass:' + name, row_error <= Decimal('1e-77'),
                  max_absolute_error=str(row_error))
            check('Decimal80_total_mass_and_nonnegative:' + name,
                  mass_error <= Decimal('1e-77') and min(result) >= zero,
                  absolute_mass_error=str(mass_error), minimum_weight=str(min(result)))
            float_claims = np.array(claims)
            floating_transfer = np.zeros_like(float_claims)
            for i in range(len(initial)):
                total = float(np.sum(float_claims[i]))
                if total > 0.:
                    floating_transfer[i] = initial[i] * float_claims[i] / total
            floating_retained = np.where(np.any(float_claims > 0., axis=1), 0., initial)
            floating = floating_retained + floating_transfer.sum(axis=0)
            error = max(abs(float(x) - y) for x, y in zip(result, floating, strict=True))
            check('Decimal80_binary64_stable_parity:' + name,
                  error <= 1e-15 and (floating >= 0.).all(), maximum_absolute_error=error)
            reports.append(dict(name=name, decimal_precision=80, weights=[str(x) for x in weights],
                claims=[[str(x) for x in row] for row in matrix],
                retained=[str(x) for x in retained], result=[str(x) for x in result],
                maximum_row_outflow_error=str(row_error), total_mass_error=str(mass_error),
                binary64_maximum_error=error, nonnegative=True))
    out['Decimal80_synthetic_mass_certificates'] = reports


def synthetic_checks(check, out):
    # Only the native mathematics under test is imported. It is not an oracle,
    # source package, strategy wrapper, allocator-loader, or financial engine.
    from src.quantlib.anticor_stable_allocation import anticorrelation_stable_allocation as anticorrelation_allocation
    out['native_core_import_for_synthetic_only'] = True
    rng = np.random.default_rng(603)
    random_values = 1. + rng.normal(0., .025, (160, 4))
    cases = {
        'warmup59': np.full((59, 3), np.nan),
        'constant120': np.ones((120, 3)),
        'asymmetric160': random_values,
        'single_asset120': random_values[:120, :1],
    }
    old_b = 1. + .01 * np.sin(np.arange(30))
    cases['self_nan_bonus_zero'] = np.column_stack([
        np.r_[np.ones(30), old_b + .05],
        np.r_[old_b, 1. + .01 * np.cos(np.arange(30))]])
    gap = random_values.copy()
    gap[45, 1] = np.nan
    cases['history_gap_not_compressed'] = gap
    native_calls, reports = 0, []
    for name, values in cases.items():
        expected, stats = replay(values)
        index = pd.bdate_range('2020-01-02', periods=len(values))
        columns = [f'S{i}' for i in range(values.shape[1])]
        actual, diagnostic = anticorrelation_allocation(pd.DataFrame(values, index=index, columns=columns))
        native_calls += 1
        difference = float(np.max(np.abs(actual.reindex(columns).to_numpy() - expected)))
        check('synthetic_native_weight_parity:' + name, difference <= WEIGHT_ATOL,
              max_absolute_error=difference, tolerance=WEIGHT_ATOL)
        check('synthetic_JSON_diagnostic:' + name,
              json.loads(json.dumps(diagnostic, allow_nan=False)) == diagnostic)
        diagnostic_checks(check, diagnostic, expected, stats, 'synthetic:' + name,
                          index[-1].date().isoformat())
        if name in {'warmup59', 'constant120'}:
            check('known_uniform:' + name, np.array_equal(expected, np.full(values.shape[1], 1. / values.shape[1])))
        if name == 'self_nan_bonus_zero':
            check('known_self_NaN_finite_cross_claim', np.allclose(expected, [0., 1.], atol=1e-14, rtol=0.))
        if name == 'history_gap_not_compressed':
            check('known_gap60_steps_skipped', stats['unknown_window_steps'] == 46,
                  skipped=stats['unknown_window_steps'])
        reports.append(dict(name=name, expected_weights=expected.tolist(), actual_weights=actual.tolist(),
                            maximum_error=difference, independent=stats))
    # Mechanism-discriminating synthetic probes; not alternative real policies.
    # At the first complete pair of windows all donor weights are nonzero.
    # A much later synthetic terminal can be an absorbing all-in-one-asset
    # state shared by several different mechanisms, so it is no discriminator.
    first_complete = random_values[:60]
    base, _ = replay(first_complete)
    for key, kwargs in [('transpose', dict(transpose=True)), ('logs', dict(logarithms=True)),
                        ('price_drift', dict(drift=True))]:
        wrong, _ = replay(first_complete, **kwargs)
        difference = float(np.max(np.abs(base - wrong)))
        check('synthetic_distinguishes_' + key, difference > 1e-6, maximum_weight_difference=difference)
    prefix, _ = replay(first_complete[:-1])
    check('synthetic_final_asof_update_material', np.max(np.abs(base - prefix)) > 1e-6)
    for bad in [np.nan, 0., -1., math.inf]:
        values = random_values.copy()
        values[-1, 0] = bad
        raised = None
        try:
            anticorrelation_allocation(pd.DataFrame(values,
                index=pd.bdate_range('2020-01-02', periods=len(values)), columns=list('ABCD')))
        except (ValueError, ArithmeticError) as error:
            raised = type(error).__name__
        native_calls += 1
        check('synthetic_final_unknown_rejected:' + repr(bad), raised is not None,
              raised_type=raised)
    out['synthetic_native_core_calls'] = native_calls
    out['synthetic_cases'] = reports


def worker(preflight):
    started = time.monotonic()
    out = dict(status='running', mode='preflight' if preflight else 'final', checks=[],
               checks_failed=0, calls=[], source_package_imports=0,
               owner_helpers_used_as_oracle=0, real_native_core_calls=0,
               native_account_calls=0, NAV_or_financial_wealth_calculations=0,
               market_SEC_or_event_requests=0, started_at=now(), weight_atol=WEIGHT_ATOL)

    def check(name, condition, **details):
        passed = bool(condition)
        out['checks'].append(dict(name=name, passed=passed, **details))
        out['checks_failed'] += int(not passed)

    try:
        p = read(HERE / 'protocol.json')
        interpretation = read(HERE / 'protocol_interpretation.json')
        watched = {str(HERE / name): sha(HERE / name) for name in [
            'protocol.json', 'protocol_interpretation.json', 'signal_engine.py',
            'source_metadata.json', 'native_document_readback.json']}
        check('frozen_protocol_SHA', sha(HERE / 'protocol.json') == PROTOCOL_SHA)
        check('prefeature_interpretation_same_protocol', interpretation['protocol_sha256'] == PROTOCOL_SHA)
        check('frozen_single_Git_Python30_contract', p['method']['window'] == 30
              and p['method']['single_expert'] is True and p['policies'] == ['baseline', 'anticor'])
        for row in read(HERE / 'source_receipts.json'):
            check('source_SHA:' + Path(row['path']).name, sha(row['path']) == row['sha256'])
            watched[row['path']] = row['sha256']
        documents = read(HERE / 'native_document_readback.json')
        metadata = read(HERE / 'source_metadata.json')
        check('reused_parent_13_document_calls_current_zero', len(documents) == 13 and all(
            x.get('result', {}).get('status') == 'ok' and not x['result'].get('truncated') for x in documents)
            and metadata['native_DocReader_calls'] == 0
            and metadata['reused_parent_native_DocReader_calls'] == 13
            and sha(HERE / 'native_document_readback.json') == metadata['parent_native_document_readback_sha256'])
        for part in ['agent/src/quantlib/anticor_allocation.py', 'agent/src/quantlib/anticor_stable_allocation.py', 'agent/backtest/loaders/anticor_inputs.py']:
            watched[str(ROOT / part)] = sha(ROOT / part)
        synthetic_checks(check, out)
        decimal_mass_checks(check, out)
        for name, item in p['inputs'].items():
            check('input_SHA:' + name, sha(item['path']) == item['sha256'])
            watched[item['path']] = item['sha256']
        price = pd.read_csv(p['inputs']['price']['path'], index_col=0, parse_dates=True,
                            float_precision='round_trip')
        flags = pd.read_csv(p['inputs']['blocked']['path'], index_col=0, parse_dates=True,
                            float_precision='round_trip')
        calendar = xcals.get_calendar('XNYS', start=price.index[0] - pd.Timedelta(days=10),
                                     end=price.index[-1] + pd.Timedelta(days=10))
        check('full_native_input_calendar_axes', price.shape == flags.shape == (1695, 495)
              and price.index.equals(flags.index) and price.columns.equals(flags.columns)
              and price.index.equals(calendar.sessions_in_range(price.index[0], price.index[-1]))
              and not flags.isna().any().any()
              and all(pd.api.types.is_bool_dtype(t) for t in flags.dtypes))
        ratios = price_relatives(price, flags)
        check('no_synthetic_first_relative', np.isnan(ratios[0]).all())
        out['input_counts'] = dict(shape=list(price.shape), unknown_relatives=int(np.isnan(ratios).sum()),
                                   finite_relatives=int(np.isfinite(ratios).sum()),
                                   blocked_cells=int(flags.to_numpy().sum()))
        cache = {}

        def compare(selected, decision, actual, key, diagnostic=None):
            columns = price.columns.get_indexer(selected)
            if (columns < 0).any():
                raise ValueError('selected execution-only code lacks alpha history')
            end = price.index.get_loc(pd.Timestamp(decision)) + 1
            cache_key = (decision, tuple(selected))
            if cache_key not in cache:
                cache[cache_key] = replay(ratios[:end, columns])
            expected, stats = cache[cache_key]
            actual = np.array([actual[s] for s in selected], dtype=float)
            error = float(np.max(np.abs(expected - actual)))
            check('independent_recursive_weights:' + key, error <= WEIGHT_ATOL,
                  maximum_absolute_error=error, tolerance=WEIGHT_ATOL)
            check('raw_mass_and_nonnegative:' + key, np.isfinite(actual).all()
                  and (actual >= 0).all() and abs(float(np.sum(actual)) - 1.) <= MASS_ATOL)
            if diagnostic is not None:
                diagnostic_checks(check, diagnostic, expected, stats, key, decision)
            out['calls'].append(dict(key=key, decision=decision, selected=selected,
                history_rows=end, expected_weights=expected.tolist(), actual_weights=actual.tolist(),
                maximum_absolute_error=error, independent=stats))

        if preflight:
            data = read(HERE / 'preflight_results.json')
            watched[str(HERE / 'preflight_results.json')] = sha(HERE / 'preflight_results.json')
            probes = data.get('source_clock_probes', [])
            check('actual_three_preaccount_native_probes', data.get('status') == 'passed'
                  and len(probes) == 3 and data.get('accounts') == data.get('actual_initial_benches') == 0
                  and data.get('actual_native_math_calls') == 9
                  and [r['decision'] for r in probes] == ['2023-03-31', '2024-12-31', '2026-08-31'])
            baseline_path = ROOT / 'agent/research/us_momrev_native_20261113_v1/runtime/inputs_recent/baseline.csv'
            check('original_baseline_scores_SHA', sha(baseline_path) == data['original_baseline_score_sha256'])
            watched[str(baseline_path)] = sha(baseline_path)
            baseline = pd.read_csv(baseline_path, index_col=0, parse_dates=True, float_precision='round_trip')
            for row in probes:
                decision = row['decision']
                scores = baseline.loc[decision].dropna()
                selected = sorted(sorted(scores.index, key=lambda s: (-float(scores[s]), s))[:10])
                check('predeclared_anchor_members:' + decision, row['selected'] == selected)
                check('native_anchor_clock:' + decision,
                      row['future_invariance'] and row['prefix_invariance']
                      and row['history_rows'] == price.index.get_loc(pd.Timestamp(decision)) + 1)
                compare(selected, decision, row['weights'], 'preflight:' + decision, row['diagnostic'])
            out['complete_Anticor_accounts'] = 0
            out['actual_Anticor_selector_calls'] = 0
            check('three_independent_real_anchor_comparisons', len(out['calls']) == 3)
            enough = len(out['calls']) == 3
        else:
            native = read(HERE / 'native_results.json')
            watched[str(HERE / 'native_results.json')] = sha(HERE / 'native_results.json')
            rows = native['accounts']
            anticor = [r for r in rows if r['policy'] == 'anticor']
            complete = [r for r in anticor if r.get('complete')]
            check('four_attempts_terminal', native.get('status') == 'four_attempts_terminal'
                  and len(rows) == 4 and len(anticor) == 2)
            out['native_failed_or_UNKNOWN_Anticor'] = [{k: r.get(k) for k in [
                'key', 'complete', 'native_status', 'actual_initial_benches', 'native_error', 'error']}
                for r in anticor if not r.get('complete')]
            out['complete_Anticor_accounts'] = len(complete)
            for account in complete:
                artifacts = Path(account['run_dir']) / 'artifacts'
                trace_file = artifacts / 'selector_state_trace.json'
                traces = read(trace_file)
                watched[str(trace_file)] = sha(trace_file)
                scores = recorded_scores(artifacts)
                check('42_actual_selector_calls:' + account['key'], len(traces) == 42
                      and [pd.Timestamp(t['timestamp']).date().isoformat() for t in traces]
                      == sorted(p['budget_by_execution']))
                for trace in traces:
                    stamp = pd.Timestamp(trace['timestamp'])
                    execution = stamp.date().isoformat()
                    decision, budget = p['budget_by_execution'][execution]
                    available = scores.loc[stamp]
                    ordered = sorted((s for s in available.index if available[s] > 0),
                                     key=lambda s: (-float(available[s]), s))
                    incumbents = [s for s in ordered if s in trace['state']['positions']][:10]
                    protected = set(incumbents[:max(0, len(incumbents) - 1)])
                    selected = sorted(protected.union(
                        [s for s in ordered if s not in protected][:10 - len(protected)]))
                    actual = trace['selected']
                    key = account['key'] + ':' + execution
                    check('actual_funded_Top10_drop1:' + key, sorted(actual) == selected and len(selected) == 10)
                    check('prior_completed_close_and_original_budget:' + key,
                          decision < execution and .5 <= budget <= 1.
                          and calendar.previous_session(stamp) == pd.Timestamp(decision))
                    compare(selected, decision, {s: actual[s] / budget for s in selected}, key)
            out['actual_Anticor_selector_calls'] = len(out['calls'])
            check('actual_trace_total_for_completed_accounts', len(out['calls']) == 42 * len(complete),
                  complete_accounts=len(complete), expected_if_two_complete=84,
                  actual_calls=len(out['calls']))
            enough = len(complete) == 2 and len(out['calls']) == 84
            freeze = read(HERE / 'implementation_freeze.json')
            changed = [path for path, digest in freeze['owners'].items() if sha(path) != digest]
            check('frozen_implementation_owners_unchanged', not changed, changed_paths=changed)
            out['implementation_freeze_owner_count'] = len(freeze['owners'])
        changed = [path for path, digest in watched.items() if sha(path) != digest]
        check('all_read_sources_and_records_unchanged', not changed, changed_paths=changed)
        out['source_evidence_hashes'] = watched
        out['summary'] = dict(independent_real_comparisons=len(out['calls']),
            unique_recursive_replays=len(cache),
            maximum_weight_error=max((c['maximum_absolute_error'] for c in out['calls']), default=None),
            maximum_oracle_mass_error=max((c['independent']['maximum_mass_error'] for c in out['calls']), default=None),
            total_skipped_unknown_windows=sum(c['independent']['unknown_window_steps'] for c in out['calls']))
        out['audit_script_sha256'] = sha(__file__)
        out['status'] = 'failed' if out['checks_failed'] else 'passed' if enough else 'incomplete_native_UNKNOWN'
    except Exception:
        out['status'] = 'failed'
        out['checks_failed'] += 1
        out['exception'] = traceback.format_exc()
    out['finished_at'] = now()
    out['elapsed_seconds'] = time.monotonic() - started
    return out


def main():
    preflight = '--preflight' in sys.argv
    output = HERE / ('independent_source_audit_preaccount.json' if preflight else 'independent_source_audit.json')
    if '--worker' in sys.argv:
        report = worker(preflight)
        print(json.dumps(report, ensure_ascii=False, allow_nan=False), flush=True)
        return 0 if report['status'] == 'passed' else 1
    previous = read(output) if output.exists() else None
    command = [sys.executable, str(Path(__file__).resolve()), '--worker']
    if preflight:
        command.append('--preflight')
    start = now()
    completed = subprocess.run(command, text=True, capture_output=True, check=False)
    try:
        report = json.loads(completed.stdout)
    except Exception:
        report = dict(status='failed', checks_failed=1, worker_stdout=completed.stdout,
                      JSON_parse_traceback=traceback.format_exc())
    report['actual_subprocess'] = dict(command=command, started_at=start, finished_at=now(),
        exit_code=completed.returncode, stderr=completed.stderr,
        stdout_sha256=hashlib.sha256(completed.stdout.encode()).hexdigest())
    history = previous.get('attempt_history', []) if previous else []
    if previous:
        history += [{k: v for k, v in previous.items() if k != 'attempt_history'}]
    report['attempt_history'] = history
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
    print(json.dumps({k: report.get(k) for k in ['status', 'mode', 'checks_failed',
        'complete_Anticor_accounts', 'actual_Anticor_selector_calls', 'summary', 'exception']},
        ensure_ascii=False, allow_nan=False), flush=True)
    return completed.returncode


if __name__ == '__main__':
    raise SystemExit(main())
