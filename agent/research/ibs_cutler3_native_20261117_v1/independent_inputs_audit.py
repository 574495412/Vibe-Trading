"""Read-only full-axis source-input audit; no owner imports or account math."""
from datetime import datetime, timezone
from decimal import Decimal, localcontext
import hashlib
import json
import math
from pathlib import Path
import time
import traceback

import exchange_calendars as xcals
import numpy as np
import pandas as pd
import pyarrow.dataset as ds

HERE = Path(__file__).resolve().parent


def digest(path):
    value = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(block)
    return value.hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def panel(path):
    return pd.read_csv(path, index_col=0, parse_dates=True, float_precision='round_trip')


def same(left, right):
    return (left == right) | (pd.isna(left) & pd.isna(right))


def states(rsi, ibs, valid):
    # State inference is independent of price-window arithmetic and of the
    # owning implementation. Only a strict boundary or an invalid row changes
    # the latch; the separate daily IBS gate cannot change it.
    latch = np.full(rsi.shape, np.nan)
    for column in range(rsi.shape[1]):
        events = np.where(rsi[:, column] < 10., 1.,
                          np.where(rsi[:, column] > 40., 0., np.nan))
        group = np.cumsum(~valid[:, column])
        latch[:, column] = pd.Series(events).groupby(group).ffill().to_numpy()
        latch[~valid[:, column], column] = np.nan
    known = valid & np.isfinite(rsi) & np.isfinite(latch) & np.isfinite(ibs)
    active = np.where(known, ((latch == 1.) & (ibs <= .5)).astype(float), np.nan)
    return latch, known, active


def independent_features(close, bars, blocked):
    # Derive eligibility directly from the source contract. Windows are direct
    # four-row slices rather than an owner-maintained rolling close list.
    high, low = bars['high'], bars['low']
    valid = np.isfinite(close) & (close > 0.) & ~blocked
    for values in bars.values():
        valid &= np.isfinite(values) & (values > 0.)
    valid &= (high >= low)
    valid &= (bars['open'] >= low) & (bars['open'] <= high)
    valid &= (bars['close'] >= low) & (bars['close'] <= high)
    with np.errstate(all='ignore'):
        unit = close / bars['close']
        valid &= np.isfinite(unit) & (unit > 0.)
        valid &= np.isfinite(unit * high) & np.isfinite(unit * low)
        ibs = (bars['close'] - low) / (high - low)
    ibs[~valid | (high == low)] = np.nan
    rsi = np.full(close.shape, np.nan)
    literal = rsi.copy()
    support = np.zeros(close.shape, dtype=bool)
    windows = np.lib.stride_tricks.sliding_window_view(close, 4, axis=0)
    supported = np.lib.stride_tricks.sliding_window_view(valid, 4, axis=0).all(axis=-1)
    support[3:] = supported
    for i, j in np.argwhere(supported):
        changes = np.diff(windows[i, j])
        gain = math.fsum(changes[changes > 0.])
        loss = math.fsum(-changes[changes < 0.])
        row = i + 3
        if loss == 0.:
            rsi[row, j] = literal[row, j] = 100.
        else:
            # Preserve the frozen binary evaluation order; separately report
            # the paper's algebraically equivalent literal quotient below.
            rsi[row, j] = 100. * gain / (gain + loss)
            literal[row, j] = 100. - 100. / (1. + gain / loss)
    latch, known, active = states(rsi, ibs, valid)
    return dict(rsi=rsi, ibs=ibs, latch=latch, known=known, active=active), valid, support, literal


def main():
    started = time.monotonic()
    result = dict(status='running', checks_failed=0, checks=[],
                  started_at=datetime.now(timezone.utc).isoformat(),
                  no_owner_imports=True, no_financial_account_math=True,
                  no_frozen_files_modified=True)

    def check(name, passed, **details):
        result['checks'].append(dict(name=name, passed=bool(passed), **details))
        result['checks_failed'] += int(not passed)

    try:
        protocol, prepared = read(HERE / 'protocol.json'), read(HERE / 'prepared.json')
        freeze = read(HERE / 'implementation_freeze.json')
        feature_path = HERE / 'runtime/inputs/features.npz'
        watched = {str(HERE / name): digest(HERE / name)
                   for name in ['protocol.json', 'prepared.json', 'implementation_freeze.json',
                                'execution_freeze.json', 'prepare.py', 'run_native.py']}
        watched[str(feature_path)] = digest(feature_path)
        for path, expected in freeze['files'].items():
            check('frozen_owner_hash:' + path, digest(path) == expected)
        for name, item in protocol['inputs'].items():
            check('source_hash:' + name, digest(item['path']) == item['sha256'])

        price = panel(protocol['inputs']['price']['path'])
        blocked = panel(protocol['inputs']['blocked']['path'])
        base = panel(protocol['priority_monthly'])
        saved = np.load(feature_path, allow_pickle=False)
        dates = pd.DatetimeIndex(saved['dates'])
        codes = pd.Index(saved['codes'])
        check('complete_source_axes', price.shape == (1695, 495)
              and dates.equals(price.index) and codes.equals(price.columns)
              and price.index.equals(blocked.index) and price.columns.equals(blocked.columns)
              and base.columns.equals(price.columns))
        check('known_boolean_blocked', not blocked.isna().any().any()
              and all(pd.api.types.is_bool_dtype(t) for t in blocked.dtypes))
        calendar = xcals.get_calendar('XNYS', start=dates[0] - pd.Timedelta(days=14),
                                     end=dates[-1] + pd.Timedelta(days=40))
        check('complete_XNYS_grid', dates.equals(calendar.sessions_in_range(dates[0], dates[-1])))
        names = ['nominal_candidate_' + k for k in ['open', 'high', 'low', 'close']]
        nominal = ds.dataset(protocol['inputs']['nominal']['path']).to_table(
            columns=['historical_symbol', 'date'] + names,
            filter=ds.field('historical_symbol').isin([s[:-3] for s in codes])).to_pandas()
        nominal['date'] = pd.to_datetime(nominal['date'])
        check('nominal_symbol_date_unique', not nominal.duplicated(['historical_symbol', 'date']).any())
        bars = {}
        for name in ['open', 'high', 'low', 'close']:
            table = nominal.pivot(index='date', columns='historical_symbol',
                                  values='nominal_candidate_' + name)
            table.columns = table.columns + '.US'
            bars[name] = table.reindex(index=dates, columns=codes).to_numpy(dtype=float)
        close = price.to_numpy(dtype=float)
        expected, valid, support, literal = independent_features(close, bars, blocked.to_numpy(dtype=bool))
        rows = len(dates)
        priority = np.full(price.shape, np.nan)
        priority_source = np.full(rows, -1, dtype=int)
        # Independent date search selects a complete row. Never fill individual
        # missing stock values across monthly qualification changes.
        for i, day in enumerate(dates):
            eligible = np.flatnonzero(base.index <= day)
            if len(eligible):
                source = int(eligible[-1])
                priority[i] = base.iloc[source].to_numpy(dtype=float)
                priority_source[i] = source
        expected['priority'] = priority
        comparisons = {}
        for name, reference in expected.items():
            actual = saved[name]
            mask = same(actual, reference)
            finite = np.isfinite(actual) & np.isfinite(reference)
            max_error = float(np.max(np.abs(actual[finite].astype(float) - reference[finite].astype(float)))) if finite.any() else 0.
            comparisons[name] = dict(cells=int(reference.size), mismatches=int((~mask).sum()),
                                     finite_reference=int(np.isfinite(reference).sum()),
                                     max_absolute_error=max_error,
                                     unknown_mask_mismatches=int((pd.isna(actual) != pd.isna(reference)).sum()))
            check('full_axis_' + name, bool(mask.all()), **comparisons[name])
        result['full_axis_comparisons'] = comparisons

        literal_latch, literal_known, literal_active = states(literal, expected['ibs'], valid)
        differences = np.isfinite(literal) & (literal != expected['rsi'])
        boundaries = np.isfinite(literal) & (((literal < 10.) != (expected['rsi'] < 10.))
                                            | ((literal > 40.) != (expected['rsi'] > 40.)))
        boundary_rows = []
        for i, j in np.argwhere(boundaries):
            binary_changes = np.diff(close[i - 3:i + 1, j])
            with localcontext() as ctx:
                ctx.prec = 80
                gain = sum((Decimal.from_float(float(x)) for x in binary_changes if x > 0.), Decimal(0))
                loss = sum((-Decimal.from_float(float(x)) for x in binary_changes if x < 0.), Decimal(0))
                exact = Decimal(100) if loss == 0 else Decimal(100) * gain / (gain + loss)
            frozen = expected['rsi'][i, j]
            boundary_rows.append(dict(date=str(dates[i].date()), symbol=str(codes[j]),
                frozen_RSI=float(frozen), literal_paper_formula_RSI=float(literal[i, j]),
                high_precision_from_binary_deltas=str(exact),
                absolute_difference=float(abs(frozen - literal[i, j])),
                difference_in_frozen_ULPs=float(abs(frozen - literal[i, j]) / abs(np.spacing(frozen)))))
        result['algebraic_formula_rounding_diagnostic'] = dict(
            compared_finite_RSI_cells=int(np.isfinite(literal).sum()),
            different_float_values=int(differences.sum()),
            max_absolute_difference=float(np.nanmax(np.abs(literal - expected['rsi']))),
            strict_threshold_classification_differences=int(boundaries.sum()),
            boundary_cases=boundary_rows,
            propagated_latch_differences=int((~same(literal_latch, expected['latch'])).sum()),
            propagated_known_differences=int((literal_known != expected['known']).sum()),
            propagated_active_differences=int((~same(literal_active, expected['active'])).sum()),
            diagnostic_only_no_parameter_or_frozen_arithmetic_changes=True)
        result['counts'] = dict(source_dates=rows, source_stocks=len(codes),
            source_OHLC_cells=int(price.size * 4), source_price_cells=int(price.size),
            source_blocked_cells=int(blocked.size), six_feature_cells=int(price.size * 6),
            valid_bar_cells=int(valid.sum()), invalid_or_blocked_cells=int((~valid).sum()),
            blocked_cells=int(blocked.to_numpy().sum()), valid_four_close_windows=int(support.sum()),
            valid_zero_range_bars=int((valid & (bars['high'] == bars['low'])).sum()),
            RSI_finite_latch_unknown_cells=int((np.isfinite(expected['rsi']) & ~np.isfinite(expected['latch'])).sum()),
            known_cells=int(expected['known'].sum()), active_cells=int((expected['active'] == 1.).sum()),
            RSI_latch_active_cells=int((expected['latch'] == 1.).sum()),
            priority_finite_cells=int(np.isfinite(priority).sum()),
            future_prefix_prepare_comparison_cells_each=prepared['future_prefix_cells_each_comparison'])

        # Check the inherited 42x495 score table against the actual frozen source
        # CSV columns as well as the 1695x495 daily expansion and bridge fields.
        monthly_source_mismatch = 0
        bridge_feature_mismatch = 0
        bridge_feature_cells = 0
        bridge_hash_failures = 0
        quotes_read = 0
        for item in prepared['checks']:
            code = item['symbol']
            target = panel(item['prepared'])
            quotes_read += 1
            bridge_hash_failures += int(digest(item['prepared']) != item['prepared_sha256'])
            original = panel(item['source'])
            if code in codes:
                monthly_source = original['score_monthly_baseline'].reindex(base.index).to_numpy()
                monthly_source_mismatch += int((~same(monthly_source, base[code].to_numpy())).sum())
            for name in expected:
                if code in codes:
                    reference = pd.Series(expected[name][:, codes.get_loc(code)], index=dates).reindex(target.index).to_numpy(dtype=float)
                else:
                    reference = np.full(len(target), np.nan)
                observed = target['ibs_' + name].to_numpy(dtype=float)
                bridge_feature_cells += len(target)
                bridge_feature_mismatch += int((~same(observed, reference)).sum())
        check('monthly_source_scores', monthly_source_mismatch == 0,
              checked_cells=int(base.size), mismatches=monthly_source_mismatch)
        check('prepared_bridge_features', bridge_feature_mismatch == 0 and bridge_hash_failures == 0,
              files_read=quotes_read, feature_cells=bridge_feature_cells,
              mismatches=bridge_feature_mismatch, prepared_hash_failures=bridge_hash_failures)
        valid_priority_days = np.flatnonzero(priority_source >= 0)
        future_month_rows = sum(base.index[priority_source[i]] > dates[i] for i in valid_priority_days)
        qualification_na = sum(int(base.iloc[priority_source[i]].isna().sum()) for i in valid_priority_days)
        # Detect the otherwise tempting column-wise forward fill. Its differences
        # must be preserved as missing, not carried from an older qualification.
        wrong_column_fill = pd.DataFrame(priority, index=dates, columns=codes).ffill().to_numpy()
        missing_not_filled = int((~same(wrong_column_fill, priority)).sum())
        monthly_last_sessions = []
        for month in base.index.to_period('M'):
            sessions = calendar.sessions_in_range(month.start_time, month.end_time.normalize())
            monthly_last_sessions.append(sessions[-1])
        check('monthly_completed_row_clock', not future_month_rows
              and base.index.equals(pd.DatetimeIndex(monthly_last_sessions)),
              monthly_rows=len(base), daily_rows_with_a_prior_or_current_monthly_score=len(valid_priority_days),
              future_month_rows=int(future_month_rows),
              carried_NaN_cells=int(qualification_na),
              cells_that_would_be_wrongly_filled_columnwise=missing_not_filled,
              first_monthly_date=str(base.index[0].date()), last_monthly_date=str(base.index[-1].date()))

        executions = calendar.sessions_in_range(protocol['account']['start'], protocol['account']['end'])
        decision_dates = [calendar.previous_session(day) for day in executions]
        next_open_ok = all(calendar.next_session(day) == execution and day < execution
                           for day, execution in zip(decision_dates, executions, strict=True))
        check('funded_next_XNYS_open_input_clock', len(executions) == 877 and next_open_ok
              and all(day in dates for day in decision_dates),
              execution_sessions=len(executions), first_decision=str(decision_dates[0].date()),
              first_execution=str(executions[0].date()), last_decision=str(decision_dates[-1].date()),
              last_execution=str(executions[-1].date()),
              feature_date_is_completed_close_not_execution_open=True,
              actual_account_execution_audit_outside_this_input_audit=True)

        # True truncated source reference and independently perturbed future.
        cutoff = dates.get_loc('2024-12-31') + 1
        short, _, _, _ = independent_features(close[:cutoff], {k: v[:cutoff] for k, v in bars.items()},
                                             blocked.to_numpy()[:cutoff])
        altered_close = close.copy()
        altered_bars = {k: v.copy() for k, v in bars.items()}
        altered_blocked = blocked.to_numpy(copy=True)
        altered_close[cutoff:] *= 7.
        for value in altered_bars.values():
            value[cutoff:] *= 7.
        altered_close[cutoff + 1] = np.nan
        altered_blocked[cutoff + 2] = True
        future, _, _, _ = independent_features(altered_close, altered_bars, altered_blocked)
        prefix_mismatch = sum(int((~same(short[k], expected[k][:cutoff])).sum())
                              + int((~same(short[k], future[k][:cutoff])).sum()) for k in short)
        check('independent_true_prefix_and_future_mutation', prefix_mismatch == 0,
              cut_date='2024-12-31', feature_fields=5,
              cells_each=int(cutoff * len(codes) * 5), comparisons=2,
              mismatches=prefix_mismatch)
        altered_base = base.copy()
        altered_base.loc[altered_base.index > dates[cutoff - 1]] = 999999.
        priority_prefix_ok = all(np.array_equal(base.iloc[priority_source[i]].to_numpy(),
                                  altered_base.iloc[priority_source[i]].to_numpy(), equal_nan=True)
                                 for i in range(cutoff) if priority_source[i] >= 0)
        check('monthly_priority_future_rows_do_not_enter_prefix', priority_prefix_ok,
              checked_source_days=int((priority_source[:cutoff] >= 0).sum()))

        changed = [path for path, sha in watched.items() if digest(path) != sha]
        changed += [path for path, sha in freeze['files'].items() if digest(path) != sha]
        check('frozen_sources_and_features_unchanged', not changed, changed_paths=changed)
        result['evidence_hashes'] = watched
        result['audit_script_sha256'] = digest(__file__)
        result['status'] = 'passed' if result['checks_failed'] == 0 else 'failed'
    except Exception:
        result['status'] = 'failed'
        result['checks_failed'] += 1
        result['exception'] = traceback.format_exc()
    result['elapsed_seconds'] = time.monotonic() - started
    result['finished_at'] = datetime.now(timezone.utc).isoformat()
    (HERE / 'independent_inputs_audit.json').write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps(dict(status=result['status'], checks_failed=result['checks_failed'],
                         checks=len(result['checks']), elapsed_seconds=result['elapsed_seconds'],
                         counts=result.get('counts'),
                         exception=result.get('exception')), allow_nan=False), flush=True)
    return 0 if result['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
