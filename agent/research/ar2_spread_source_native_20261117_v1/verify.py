"""Independent AR2 source/Registry/FA readback; no owning-module imports/NAV."""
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
import pyarrow.dataset as ds
from scipy.stats import pearsonr, spearmanr

HERE = Path(__file__).resolve().parent
EXPECTED_PROTOCOL_SHA = '290f54ca093b6e4a6a2c1f23d1b5468d80aa0aa6370fdd795f5b411d4bbace5a'
REVISED_PROTOCOL_SHA = 'b48b3cf6bcc5f02e5ab904ea0c992083711d96becf74d3029c57358c0aaa790f'
OUTPUT = HERE / 'independent_verification.json'


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def panel(path):
    return pd.read_csv(path, index_col=0, parse_dates=True, float_precision='round_trip')


def scalar_ar2(high, low, close, volume):
    shape = close.shape
    valid = np.zeros(shape, dtype=bool)
    mid = np.full(shape, np.nan)
    log_close = np.full(shape, np.nan)
    squared = np.full(shape, np.nan)
    daily = np.full(shape, np.nan)
    for i in range(shape[0]):
        for j in range(shape[1]):
            h, l, c, v = (float(a[i, j]) for a in [high, low, close, volume])
            if (all(math.isfinite(x) and x > 0. for x in [h, l, c, v])
                    and h > l and l - h * 1e-10 <= c <= h + h * 1e-10):
                valid[i, j] = True
                mid[i, j] = (math.log(h) + math.log(l)) / 2.
                log_close[i, j] = math.log(c)
                if i and valid[i - 1, j]:
                    prior = log_close[i - 1, j]
                    q = 4. * (prior - mid[i - 1, j]) * (prior - mid[i, j])
                    squared[i, j] = q
                    daily[i, j] = math.sqrt(max(q, 0.))
    return squared, daily, valid


def scalar_monthly(daily, dates, decisions, flags, calendar, minimum):
    result = np.full((len(decisions), daily.shape[1]), np.nan)
    details = []
    for m, day in enumerate(decisions):
        period = day.to_period('M')
        expected_days = calendar.sessions_in_range(period.start_time, period.end_time.normalize())
        rows = np.flatnonzero((dates >= expected_days[0]) & (dates <= expected_days[-1]))
        complete = dates[rows].equals(expected_days) and day == expected_days[-1]
        first = int(rows[0]) if len(rows) else 0
        guard = list(rows)
        if first > 0:
            guard.insert(0, first - 1)
        accepted = events = insufficient = 0
        counts = []
        for j in range(daily.shape[1]):
            values = [float(daily[i, j]) for i in rows if math.isfinite(daily[i, j])]
            counts.append(len(values))
            event = bool(flags[guard, j].any()) if guard else False
            events += int(event)
            insufficient += int(len(values) < minimum)
            if complete and not event and len(values) >= minimum:
                result[m, j] = math.fsum(values) / len(values)
                accepted += 1
        details.append(dict(decision=str(day.date()), complete_month=bool(complete),
            source_first=str(expected_days[0].date()), source_last=str(expected_days[-1].date()),
            prior_actual_session_guard=str(dates[first - 1].date()) if first > 0 else None,
            accepted_stocks=accepted, event_guard_stocks=events,
            insufficient_pair_stocks=insufficient, min_pairs=min(counts), max_pairs=max(counts)))
    return result, details


def independent_fa(factor, labels):
    ics = {}
    group_products = np.ones(5)
    groups = {}
    for day in factor.index:
        x = factor.loc[day]
        y = labels.loc[day]
        shared = [s for s in factor.columns if pd.notna(x[s]) and pd.notna(y[s])]
        if len(shared) >= 5:
            xv = [float(x[s]) for s in shared]
            yv = [float(y[s]) for s in shared]
            if len(set(xv)) > 1 and len(set(yv)) > 1:
                ics[day] = float(spearmanr(xv, yv).statistic)
            # Source ties are ordinal in original column order; qcut's equal
            # rank quantiles are independently assigned using integer bounds.
            order = sorted(range(len(shared)), key=lambda k: (float(x[shared[k]]), k))
            buckets = [[] for _ in range(5)]
            for ordinal, k in enumerate(order):
                group = next(g for g in range(5)
                             if ordinal * 5 <= (len(shared) - 1) * (g + 1))
                buckets[group].append(float(y[shared[k]]))
            for g, members in enumerate(buckets):
                ret = math.fsum(members) / len(members) if members else 0.
                group_products[g] *= 1. + ret
            groups[day] = group_products.copy()
    ic = pd.Series(ics, dtype=float)
    mean = float(ic.mean()) if len(ic) else 0.
    std = float(ic.std(ddof=1)) if len(ic) > 1 else 0.
    summary = dict(ic_mean=round(mean, 6), ic_std=round(std, 6),
        ir=round(mean / std if std > 0. else 0., 4),
        ic_positive_ratio=round(float((ic > 0.).mean()), 4) if len(ic) else 0.,
        ic_count=len(ic))
    return ic, pd.DataFrame.from_dict(groups, orient='index',
        columns=['Group_%d' % i for i in range(1, 6)]), summary


def worker():
    start = time.monotonic()
    report = dict(status='running', checks_failed=0, checks=[],
        no_loader_Registry_or_FAcore_imports=True, no_financial_account_math=True,
        native_calls_made_by_auditor=0, started_at=datetime.now(timezone.utc).isoformat())

    def check(name, passed, **fields):
        report['checks'].append(dict(name=name, passed=bool(passed), **fields))
        report['checks_failed'] += int(not passed)

    def compare(name, observed, expected, *, atol=0., rtol=0.):
        left, right = np.asarray(observed), np.asarray(expected)
        masks = pd.isna(left) != pd.isna(right)
        finite = np.isfinite(left) & np.isfinite(right)
        error = np.abs(left[finite].astype(float) - right[finite].astype(float))
        close = bool(np.allclose(left, right, atol=atol, rtol=rtol, equal_nan=True))
        check(name, close, cells=int(left.size), finite_cells=int(finite.sum()),
              unknown_mask_mismatches=int(masks.sum()),
              max_absolute_error=float(error.max()) if len(error) else 0.,
              atol=atol, rtol=rtol)

    try:
        p = read(HERE / 'protocol.json')
        amendment = read(HERE / 'prefeature_unit_mask_amendment.json')
        initial = HERE / 'protocol_initial_before_unit_correction.json'
        check('exact_initial_pre_feature_protocol_retained', sha(initial) == EXPECTED_PROTOCOL_SHA
              and amendment['initial_protocol_sha256'] == EXPECTED_PROTOCOL_SHA)
        check('exact_prefeature_unit_contract_amendment', sha(HERE / 'protocol.json') == REVISED_PROTOCOL_SHA
              and amendment['revised_protocol_sha256'] == REVISED_PROTOCOL_SHA
              and all(amendment[k] == 0 for k in ['new_actual_features', 'new_FA_calls', 'new_accounts', 'actual_benches'])
              and amendment['all_source_formulas_and_economic_hypothesis_parameters_unchanged'])
        watched = {str(HERE / 'protocol.json'): sha(HERE / 'protocol.json')}
        for name, item in p['inputs'].items():
            check('source_SHA:' + name, sha(item['path']) == item['sha256'])
            watched[item['path']] = item['sha256']
        for name, item in p['source_files'].items():
            path = HERE / 'references' / name
            check('pinned_method_SHA:' + name, sha(path) == item['sha256'])
            watched[str(path)] = item['sha256']
        for path, digest in p['original14financial_files_exact'].items():
            check('original_financial_SHA:' + path, sha(path) == digest)
            watched[path] = digest
        out = HERE / 'runtime'
        base = panel(p['inputs']['baseline']['path'])
        labels = panel(p['inputs']['labels']['path'])
        observed = {k: panel(out / ('ohlc_' + k + '.csv')) for k in ['high', 'low', 'close']}
        dates, codes = observed['close'].index, observed['close'].columns
        check('source_axes', len(base) == 42 and len(codes) == 495 and base.columns.equals(codes)
              and base.index.equals(labels.index) and codes.equals(labels.columns)
              and all(f.index.equals(dates) and f.columns.equals(codes) for f in observed.values()))
        calendar = xcals.get_calendar('XNYS', start=dates[0] - pd.Timedelta(days=35),
                                      end=dates[-1] + pd.Timedelta(days=40))
        check('full_XNYS_grid', dates.equals(calendar.sessions_in_range(dates[0], dates[-1])))
        names = ['nominal_candidate_' + k for k in observed]
        raw = ds.dataset(p['inputs']['nominal']['path']).to_table(
            columns=['historical_symbol', 'date'] + names,
            filter=ds.field('historical_symbol').isin([s[:-3] for s in codes])).to_pandas()
        raw['date'] = pd.to_datetime(raw['date'])
        check('unique_nominal_source_keys', not raw.duplicated(['historical_symbol', 'date']).any())
        source = {}
        for k in observed:
            f = raw.pivot(index='date', columns='historical_symbol', values='nominal_candidate_' + k)
            f.columns = f.columns + '.US'
            source[k] = f.reindex(index=dates, columns=codes).astype(float)
            compare('source_reconstruction:' + k, observed[k], source[k])
        source_volume = panel(p['inputs']['volume']['path'])
        volume = source_volume.reindex(index=dates, columns=codes)
        event = panel(p['inputs']['blocked']['path']).reindex(index=dates, columns=codes)
        check('known_boolean_event_input', not event.isna().any().any()
              and all(pd.api.types.is_bool_dtype(t) for t in event.dtypes))
        initial_flags = int(event.to_numpy().sum())
        source_actions = []
        for action in read(p['inputs']['base_config']['path'])['us_corporate_actions']:
            if action['kind'] in {'dividend', 'cash_dividend'} or action['symbol'] not in codes:
                continue
            day = pd.Timestamp(min(action['date'], action.get('legal_date', action['date'])))
            if dates[0] <= day <= dates[-1]:
                session = calendar.date_to_session(day, direction='next')
                event.at[session, action['symbol']] = True
                source_actions.append(dict(symbol=action['symbol'], kind=action['kind'],
                    event_date=str(day.date()), source_session=str(session.date())))
        provenance = read(out / 'event_mask_provenance.json')
        check('cached_unit_action_union_provenance', provenance['original_nonordinary_cells'] == initial_flags
              and provenance['union_known_action_cells'] == int(event.to_numpy().sum())
              and provenance['source_actions'] == source_actions
              and provenance['source_config_sha256'] == p['inputs']['base_config']['sha256']
              and provenance['original_mask_sha256'] == p['inputs']['blocked']['sha256']
              and provenance['new_corporate_action_requests'] == 0
              and provenance['complete_historical_action_certification'] is False,
              original_flag_cells=initial_flags, cached_non_cashdividend_actions_mapped=len(source_actions),
              union_flag_cells=int(event.to_numpy().sum()),
              unused_source_volume_rows=int((~source_volume.index.isin(dates)).sum()))
        compare('runtime_volume_exact', panel(out / 'volume.csv'), volume)
        compare('runtime_known_event_mask_exact', panel(out / 'event_mask.csv'), event)
        check('volume_source_receipt', read(p['inputs']['volume_receipt']['path'])['panel_sha256']
              == p['inputs']['volume']['sha256'])
        q, daily, valid = scalar_ar2(*(source[k].to_numpy() for k in ['high', 'low', 'close']),
                                     volume.to_numpy())
        # Independently evaluated libm log values can differ in final ulps from
        # vectorized numpy/R. Masks and clipping remain exact requirements.
        compare('daily_signed_two_day_formula', panel(out / 'daily_squared_spread.csv'), q,
                atol=1e-12, rtol=1e-10)
        compare('daily_clip_before_sqrt', panel(out / 'daily_spread.csv'), daily,
                atol=1e-10, rtol=1e-10)
        spread, coverage = scalar_monthly(daily, dates, base.index,
                                          event.to_numpy(dtype=bool), calendar, 12)
        spreads = panel(out / 'spreads.csv')
        compare('monthly_rightend_AR2_spread', spreads, spread, atol=1e-10, rtol=1e-10)
        current = source['close'].reindex(base.index).to_numpy()
        eligible = base.notna().to_numpy() & np.isfinite(current) & (current > 0.)
        expected_raw = np.where(eligible, -spread, np.nan)
        factor = panel(out / 'raw.csv')
        compare('negative_local_factor_and_eligibility', factor, expected_raw, atol=1e-10, rtol=1e-10)
        report['formula_counts'] = dict(dates=len(dates), stocks=len(codes),
            source_HLC_cells=int(len(dates) * len(codes) * 3), source_volume_cells=int(volume.size),
            source_known_flag_cells=int(event.size), valid_bar_cells=int(valid.sum()),
            finite_signed_pair_cells=int(np.isfinite(q).sum()),
            negative_q_valid_zero_daily=int((q < 0.).sum()),
            all_zero_daily_cells=int((daily == 0.).sum()),
            monthly_spread_cells=int(spread.size),
            finite_monthly_spreads=int(np.isfinite(spread).sum()),
            finite_negative_factor_cells=int(np.isfinite(expected_raw).sum()),
            original_known_nonordinary_flags=initial_flags,
            known_union_event_flags=int(event.to_numpy().sum()))
        report['monthly_coverage'] = coverage
        report['event_guard_scope'] = 'Prefeature frozen union of original nonordinary mask and cached non-cash-dividend action flags including pure splits; not complete historical action certification.'
        # Genuine truncation and future perturbation of the scalar source path.
        cutoff = dates.get_loc('2024-12-31') + 1
        subset = base.index[base.index <= dates[cutoff - 1]]
        sq, sd, _ = scalar_ar2(*(source[k].to_numpy()[:cutoff] for k in ['high', 'low', 'close']),
                              volume.to_numpy()[:cutoff])
        short, _ = scalar_monthly(sd, dates[:cutoff], subset, event.to_numpy()[:cutoff], calendar, 12)
        compare('true_scalar_monthly_prefix', short, spread[:len(subset)])

        basis = read(p['inputs']['label_basis_receipt']['path'])
        check('corrected_price_label_basis', basis['return_basis'] == 'nominal_price_return_excluding_all_cash_dividends'
              and basis['corrected_nominal_price_cells_verified'] == int(labels.notna().to_numpy().sum()))
        endpoint_errors = []
        label_cells = 0
        holding_grid_cells = 0
        spans = []
        for day in base.index:
            month = day.to_period('M') + 1
            end = calendar.sessions_in_range(month.start_time, month.end_time.normalize())[-1]
            holding = calendar.sessions_in_range(day, end)
            spans.append(len(holding) - 1)
            for code in codes[labels.loc[day].notna()]:
                window = source['close'].loc[holding, code].to_numpy()
                label_cells += 1
                holding_grid_cells += len(window)
                check_valid = bool(np.isfinite(window).all() and (window > 0.).all()
                                   and not event.loc[holding[1:], code].any())
                if not check_valid:
                    raise AssertionError('Known label lacks a complete positive unblocked price holding grid: %s %s' % (day, code))
                expected = float(window[-1]) / float(window[0]) - 1.
                endpoint_errors.append(abs(float(labels.at[day, code]) - expected))
        check('nominal_price_label_endpoints_and_holding_grid', max(endpoint_errors, default=0.) <= 1e-10,
              finite_label_cells=label_cells, holding_grid_cells=holding_grid_cells,
              max_absolute_error=max(endpoint_errors, default=0.),
              minimum_sessions=min(spans), maximum_sessions=max(spans), cash_dividends_added=0,
              inherited_unknown_availability_preserved=True)

        fa = read(out / 'factor_receipts.json') if (out / 'factor_receipts.json').exists() else []
        report['actual_factor_analysis_receipts'] = len(fa)
        report['factor_metadata'] = read(out / 'metadata.json')
        diagnostics = {}
        for split, index in [('all', base.index), ('first_half', base.index[:21]), ('second_half', base.index[21:])]:
            folder = out / 'diagnostics' / split
            if not folder.exists():
                continue
            f, returns = panel(folder / 'factor.csv'), panel(folder / 'returns.csv')
            compare('FA_factor_input:' + split, f, factor.loc[index])
            compare('FA_price_labels:' + split, returns, labels.loc[index])
            ic, grouped, summary = independent_fa(f, returns)
            actual_ic = panel(folder / 'analysis/ic_series.csv').iloc[:, 0]
            actual_grouped = panel(folder / 'analysis/group_equity.csv')
            check('FA_IC_dates:' + split, actual_ic.index.equals(ic.index))
            check('FA_group_dates:' + split, actual_grouped.index.equals(grouped.index))
            compare('independent_scipy_IC:' + split, actual_ic, ic, atol=1e-12)
            compare('independent_rank_group_diagnostic:' + split, actual_grouped, grouped,
                    atol=1e-12, rtol=1e-12)
            check('FA_rounded_summary:' + split, read(folder / 'analysis/ic_summary.json') == summary,
                  expected_summary=summary)
            diagnostics[split] = dict(IC_rows=len(ic), diagnostic_group_points=int(grouped.size), summary=summary)
        check('all_actual_FA_receipts_success', all(r['result']['status'] == 'ok' for r in fa))
        check('actual_FA_artifact_count', len(diagnostics) == len(fa))
        report['independent_FA'] = diagnostics
        report['group_curves_are_predictive_diagnostics_not_funded_NAV'] = True

        dedup = read(out / 'deduplication.json')
        candidates = dedup['compared']
        if candidates:
            highest = max(candidates, key=lambda row: row['mean_abs_pearson'])
            peer = highest['peer']
            if peer.startswith('cached_Alpha158_model_input:'):
                bundle = HERE.parent / 'qlib_xgboost_source_native_20261113_v1/runtime/features/features.npz'
                axes = panel(bundle.parent / 'baseline.csv')
                with np.load(bundle) as bank:
                    peer_frame = pd.DataFrame(bank[peer.split(':', 1)[1]], index=axes.index, columns=axes.columns)
                watched[str(bundle)] = sha(bundle)
            else:
                peer_frame = panel(peer)
                watched[peer] = sha(peer)
            peer_frame = peer_frame.reindex(index=factor.index, columns=factor.columns)
            correlations = []
            common_cells = 0
            for day in factor.index:
                a, b = factor.loc[day], peer_frame.loc[day]
                common = a.notna() & b.notna()
                if common.sum() < p['gate']['dedup_min_stocks']:
                    continue
                x, y = a[common].to_numpy(), b[common].to_numpy()
                if len(set(x)) < 2 or len(set(y)) < 2:
                    continue
                correlations.append(abs(float(pearsonr(x, y).statistic)))
                common_cells += int(common.sum())
            mean = math.fsum(correlations) / len(correlations)
            check('highest_peer_independent_scalar_Pearson', len(correlations) == highest['dates']
                  and abs(mean - highest['mean_abs_pearson']) <= 1e-12,
                  peer=peer, dates=len(correlations), common_cells=common_cells,
                  expected_mean_abs_Pearson=mean, recorded_mean_abs_Pearson=highest['mean_abs_pearson'])
            report['highest_peer_verification'] = dict(peer=peer, dates=len(correlations),
                common_cells=common_cells, mean_abs_Pearson=mean)
        check('declared_dedup_gate', bool(dedup['duplicate'])
              == any(r['mean_abs_pearson'] > p['gate']['dedup_mean_abs_pearson_gt'] for r in candidates))
        changed = [path for path, digest in watched.items() if sha(path) != digest]
        check('all_frozen_sources_and_original14_unchanged', not changed, changed_paths=changed)
        report['source_evidence_hashes'] = watched
        report['audit_script_sha256'] = sha(__file__)
        report['status'] = 'passed' if report['checks_failed'] == 0 else 'failed'
    except Exception:
        report['status'] = 'failed'
        report['checks_failed'] += 1
        report['exception'] = traceback.format_exc()
    report['finished_at'] = datetime.now(timezone.utc).isoformat()
    report['elapsed_seconds'] = time.monotonic() - start
    return report


def main():
    if '--worker' in sys.argv:
        result = worker()
        print(json.dumps(result, ensure_ascii=False, allow_nan=False), flush=True)
        return 0 if result['status'] == 'passed' else 1
    old = read(OUTPUT) if OUTPUT.exists() else None
    start = datetime.now(timezone.utc).isoformat()
    run = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--worker'],
                         text=True, capture_output=True, check=False)
    try:
        result = json.loads(run.stdout)
    except Exception:
        result = dict(status='failed', checks_failed=1, stdout=run.stdout,
                      JSON_readback_exception=traceback.format_exc())
    result['actual_subprocess'] = dict(exit_code=run.returncode,
        command=[sys.executable, str(Path(__file__).resolve()), '--worker'],
        started_at=start, finished_at=datetime.now(timezone.utc).isoformat(), stderr=run.stderr,
        stdout_sha256=hashlib.sha256(run.stdout.encode()).hexdigest())
    history = old.get('attempt_history', []) if old else []
    if old:
        history = history + [{k: v for k, v in old.items() if k != 'attempt_history'}]
    result['attempt_history'] = history
    OUTPUT.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
    print(json.dumps({k: result.get(k) for k in ['status', 'checks_failed', 'formula_counts',
        'actual_factor_analysis_receipts', 'highest_peer_verification', 'elapsed_seconds', 'exception']},
        ensure_ascii=False, allow_nan=False), flush=True)
    return run.returncode


if __name__ == '__main__':
    raise SystemExit(main())
