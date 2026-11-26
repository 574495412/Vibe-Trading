"""Native source and initial-release admission; no factor/account computation."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import pandas as pd

from backtest.loaders.bls_releases import parse_bls_release
from backtest.loaders.factset_cpi_preview import parse_factset_cpi_preview
from backtest.loaders.macro_surprises import FORECAST_FIELDS, admit_macro_surprises

HERE = Path(__file__).resolve().parent
AGENT = HERE.parents[1]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def save(path, value):
    with path.open('x') as stream:
        json.dump(value, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write('\n')


def assert_clock_frame_equal(left, right):
    # pandas assigns naive datetime64 to an entirely-NaT forecast clock column.
    # Normalize only these semantically empty columns; preserve every known clock.
    left, right = left.copy(), right.copy()
    for frame in (left, right):
        for field in ('forecast_published_at', 'forecast_available_at'):
            if frame[field].isna().all():
                frame[field] = pd.to_datetime(frame[field], utc=True)
    pd.testing.assert_frame_equal(left, right, check_exact=True)


def main():
    assert not (HERE / 'results.json').exists(), 'Completed evidence immutable'
    protocol = read(HERE / 'protocol.json')
    freeze = read(HERE / 'implementation_freeze_v2.json')
    for path, digest in {**protocol['old_input_manifest'], **freeze['files']}.items():
        assert sha(path) == digest, path
    capture = read(HERE / 'capture_results.json')
    assert capture['attempted'] <= 6 and len(capture['receipts']) == capture['attempted']
    runtime = HERE / 'runtime_v2'
    runtime.mkdir(exist_ok=False)
    forecasts, audits, unknown = [], [], []
    for receipt in capture['receipts']:
        if receipt.get('status') != 200 or receipt.get('final_url') != receipt['source_url']:
            unknown.append(dict(reference_period=receipt['reference_period'], reason='source_not_admitted'))
            continue
        assert sha(receipt['path']) == receipt['sha256']
        try:
            parsed = parse_factset_cpi_preview(Path(receipt['path']).read_bytes(),
                receipt['source_url'], receipt['sha256'], latency_hours=1)
            assert all(r['reference_period'] == receipt['reference_period'] for r in parsed['forecasts'])
        except (ValueError, AssertionError) as error:
            unknown.append(dict(reference_period=receipt['reference_period'], reason=str(error)))
            continue
        forecasts.extend(parsed.pop('forecasts'))
        audits.append(dict(reference_period=receipt['reference_period'], source_sha256=receipt['sha256'], **parsed))
    forecasts = pd.DataFrame(forecasts, columns=FORECAST_FIELDS)
    forecasts.to_csv(runtime / 'forecast_contract.csv', index=False)
    save(runtime / 'source_audits.json', audits)
    actual_path = AGENT / 'research/macro_surprise_admission_native_20261112_v1/runtime/initial_release_contract.csv'
    actuals = pd.read_csv(actual_path)
    old_source = read(AGENT / 'research/bls_macro_state_repair_native_20261112_v1/capture_progress.json')
    receipts = {r['url']: r for r in old_source['receipts'] if r.get('status') == 200}
    selected = actuals[actuals.release_id.isin(forecasts.release_id)].copy()
    raw_receipts = {}
    for url in sorted(selected.source_url.unique()):
        receipt = receipts[url]
        assert receipt['kind'] == 'cpi' and sha(receipt['path']) == receipt['sha256']
        native = pd.DataFrame(parse_bls_release(Path(receipt['path']).read_text(),
            'cpi', url, receipt['sha256'], latency_hours=1))
        saved = selected[selected.source_url.eq(url)].set_index('series_id').sort_index()
        native = native.set_index('series_id').sort_index()
        pd.testing.assert_frame_equal(saved[native.columns], native, check_dtype=False, check_exact=True)
        raw_receipts[url] = receipt
    save(runtime / 'reused_bls_receipts.json', raw_receipts)
    args = dict(forecast_source_id='FactSet', forecast_statistic='median')
    as_of = '2026-09-30T23:59:59Z'
    output = admit_macro_surprises(actuals, forecasts, as_of=as_of, **args)
    output.to_csv(runtime / 'all_release_admission.csv', index=False)
    admitted = output[output.surprise_known].copy()
    admitted.to_csv(runtime / 'known_surprises.csv', index=False)
    assert len(output) == 168
    assert len(admitted) == len(forecasts) and set(admitted.release_id) == set(forecasts.release_id)
    assert output[~output.surprise_known].surprise.isna().all()
    calls, probes = 1, []
    for release_time, batch in selected.groupby('published_at', sort=True):
        publication = pd.Timestamp(release_time)
        available = pd.to_datetime(batch.available_at, utc=True).max()
        for name, cutoff in [('before_publication', publication - pd.Timedelta(seconds=1)),
                             ('at_publication', publication),
                             ('before_actual_available', available - pd.Timedelta(seconds=1)),
                             ('at_actual_available', available)]:
            native = admit_macro_surprises(actuals, forecasts, as_of=cutoff, **args)
            mature = ((pd.to_datetime(output.published_at, utc=True) <= cutoff)
                      & (pd.to_datetime(output.available_at, utc=True) <= cutoff))
            expected = output[mature].reset_index(drop=True)
            assert_clock_frame_equal(native, expected)
            future_actuals = actuals.copy()
            future_a = pd.to_datetime(actuals.available_at, utc=True) > cutoff
            future_actuals.loc[future_a, 'value'] = -999999
            future_forecasts = forecasts.copy()
            future_f = pd.to_datetime(forecasts.available_at, utc=True) > cutoff
            future_forecasts.loc[future_f, 'value'] = 999999
            mutated = admit_macro_surprises(future_actuals, future_forecasts, as_of=cutoff, **args)
            truncated = admit_macro_surprises(actuals[~future_a], forecasts[~future_f], as_of=cutoff, **args)
            assert_clock_frame_equal(native, mutated)
            assert_clock_frame_equal(native, truncated)
            probes.append(dict(clock=str(cutoff), boundary=name, known_surprises=int(native.surprise_known.sum()),
                future_actual_rows=int(future_a.sum()), future_forecast_rows=int(future_f.sum()),
                mutation_and_truncation_exact=True))
            calls += 3
    save(runtime / 'clock_probes.json', probes)
    all_cpi = output[output.series_id.isin(protocol['series_ids'])]
    # Count the original account's full decision month grid without changing it.
    baseline_path = AGENT / 'research/us_momrev_native_20261113_v1/runtime/inputs_recent/baseline.csv'
    decisions = pd.to_datetime(pd.read_csv(baseline_path, index_col=0).index)
    coverage = []
    for decision in decisions:
        month_rows = all_cpi[pd.to_datetime(all_cpi.published_at, utc=True).dt.tz_localize(None).dt.to_period('M') == decision.to_period('M')]
        coverage.append(dict(decision=str(decision.date()), cpi_actuals=len(month_rows),
            forecast_matched=int(month_rows.surprise_known.sum()),
            forecast_unknown=int((~month_rows.surprise_known).sum())))
    save(runtime / 'decision_month_source_coverage.json', coverage)
    result = dict(status='native macro source pilot complete;not financial evidence',
        completed_at=datetime.now(timezone.utc).isoformat(), attempted_forecast_documents=capture['attempted'],
        source_admitted_documents=len(audits), source_unknown_documents=unknown,
        forecast_provider='FactSet', forecast_statistic='median',
        source_forecast_rows=len(forecasts), admitted_surprise_rows=len(admitted),
        raw_bls_documents_reparsed=len(raw_receipts), all_existing_actual_rows=len(output),
        all_actual_without_this_provider_forecast=int((~output.surprise_known).sum()),
        original_account_decision_months=len(decisions),
        covered_decision_months=sum(r['forecast_matched'] == 2 for r in coverage),
        all_cpi_reference_months=int(all_cpi.reference_period.nunique()),
        all_cpi_unknown_rows=int((~all_cpi.surprise_known).sum()),
        source_identity_and_initial_release_exact=True, native_macro_admission_calls=calls,
        boundary_scenarios=len(probes), mutation_comparisons=len(probes), truncation_comparisons=len(probes),
        first_seen_certified=False, original_historical_bytes_certified=False,
        complete_revision_history_certified=False, continuous_forecast_coverage=False,
        new_factor_analysis_calls=0, new_registry_factors=0, new_accounts=0, new_benches=0,
        calendar_cagr=None, max_drawdown=None, goal_complete=False,
        new_source_http_requests=capture['attempted'], new_market_requests=0,
        new_dividend_action_requests=0, orders=0, services_changed=False)
    save(HERE / 'results.json', result)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
