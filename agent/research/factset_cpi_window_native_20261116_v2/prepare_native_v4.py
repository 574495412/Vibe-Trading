"""Run owning native preview, initial-release and monthly-state input lifecycle."""
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import importlib.util
import json
from pathlib import Path

import numpy as np
import pandas as pd

from backtest.loaders.bls_releases import parse_bls_release
from backtest.loaders.factset_cpi_preview import parse_factset_cpi_preview
from backtest.loaders.macro_surprises import FORECAST_FIELDS, admit_macro_surprises, monthly_macro_surprise_states

HERE = Path(__file__).resolve().parent
AGENT = HERE.parents[1]


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, data):
    with Path(path).open('x') as stream:
        json.dump(data, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write('\n')


def load_prior(name):
    path = HERE / 'prior_owner_sources' / (name + '.py')
    spec = importlib.util.spec_from_file_location('frozen_prior_' + name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    assert not (HERE / 'results_v4.json').exists()
    for name in ['native_states_implementation_freeze.json', 'source_implementation_freeze.json']:
        for path, expected in read(HERE / name)['files'].items():
            archived = HERE / 'owner_before_layout_v2' / Path(path).name
            if Path(path).name in {'factset_cpi_preview.py', 'test_factset_cpi_preview.py'}:
                assert sha(archived) == expected, path
            else:
                assert sha(path) == expected, path
    for path, expected in read(HERE / 'preparation_freeze_v4.json')['files'].items():
        assert sha(path) == expected, path
    for path, expected in read(HERE / 'prior_owner_custody.json')['files'].items():
        assert sha(path) == expected, path
    old = HERE.parent / 'factset_cpi_consensus_native_20261116_v1'
    # Verify closed old experimental files, substituting exact archived versions
    # for native/test/skill owners legitimately extended after the prior study.
    old_manifest = read(old / 'evidence_manifest.json')['files']
    old_internal = {path: expected for path, expected in old_manifest.items() if Path(path).is_relative_to(old)}
    for path, expected in old_internal.items():
        assert sha(path) == expected, path
    out = HERE / 'runtime_v4'
    out.mkdir(exist_ok=False)
    forecasts, source_audits, unknown = [], [], []
    old_parser = load_prior('factset_cpi_preview')
    captures = read(HERE / 'preview_capture_results.json')['receipts']
    prior_comparisons = 0
    for item in captures:
        receipt = item['receipt']
        path = Path(receipt['path'])
        assert sha(path) == receipt['sha256']
        url = item['source_url']
        if receipt.get('status') != 200 or receipt.get('final_url') != url or not receipt.get('complete', True):
            unknown.append(dict(reference_period=item['reference_period'], reason='source_not_admitted'))
            continue
        try:
            result = parse_factset_cpi_preview(path.read_bytes(), url, receipt['sha256'],
                        source_layout='publisher_variants_v2')
            assert all(row['reference_period'] == item['reference_period'] for row in result['forecasts'])
            if item['reused']:
                previous = old_parser.parse_factset_cpi_preview(path.read_bytes(), url, receipt['sha256'])
                assert previous == result
                prior_comparisons += 1
        except (ValueError, AssertionError) as error:
            unknown.append(dict(reference_period=item['reference_period'], reason=str(error)))
            continue
        forecasts.extend(result.pop('forecasts'))
        source_audits.append(dict(reference_period=item['reference_period'], source_url=url,
                                 content_sha256=receipt['sha256'], **result))
    forecasts = pd.DataFrame(forecasts, columns=FORECAST_FIELDS)
    forecasts.to_csv(out / 'forecast_contract.csv', index=False)
    save(out / 'source_audits.json', source_audits)
    save(out / 'source_unknowns.json', unknown)
    prior_forecasts = pd.read_csv(old / 'runtime_v2/forecast_contract.csv')
    pd.testing.assert_frame_equal(prior_forecasts.set_index('release_id').sort_index(),
        forecasts[forecasts.release_id.isin(prior_forecasts.release_id)].set_index('release_id').sort_index(),
        check_dtype=False, check_exact=True)
    actual_path = HERE.parent / 'macro_surprise_admission_native_20261112_v1/runtime/initial_release_contract.csv'
    actuals = pd.read_csv(actual_path)
    assert sha(actual_path) == old_manifest[str(actual_path)]
    receipts = {r['url']: r for r in read(HERE.parent / 'bls_macro_state_repair_native_20261112_v1/capture_progress.json')['receipts'] if r.get('status') == 200}
    selected = actuals[actuals.release_id.isin(forecasts.release_id)]
    saved_receipts = {}
    for url in selected.source_url.unique():
        receipt = receipts[url]
        assert sha(receipt['path']) == receipt['sha256']
        parsed = pd.DataFrame(parse_bls_release(Path(receipt['path']).read_text(), 'cpi', url, receipt['sha256']))
        expected = selected[selected.source_url.eq(url)].set_index('series_id').sort_index()
        parsed = parsed.set_index('series_id').sort_index()
        pd.testing.assert_frame_equal(expected[parsed.columns], parsed, check_dtype=False, check_exact=True)
        period = expected.reference_period.iloc[0]
        audit = next(row for row in source_audits if row['reference_period'] == period)
        assert all(pd.Timestamp(time) == pd.Timestamp(audit['release_clock']) for time in expected.published_at)
        saved_receipts[url] = receipt
    save(out / 'reused_bls_receipts.json', saved_receipts)
    args = dict(forecast_source_id='FactSet', forecast_statistic='median')
    admitted = admit_macro_surprises(actuals, forecasts, as_of='2026-09-30T23:59:59Z', **args)
    previous_owner = load_prior('macro_surprises')
    pd.testing.assert_frame_equal(admitted, previous_owner.admit_macro_surprises(
        actuals, forecasts, as_of='2026-09-30T23:59:59Z', **args), check_exact=True)
    admitted.to_csv(out / 'all_release_admission.csv', index=False)
    admitted[admitted.surprise_known].to_csv(out / 'known_surprises.csv', index=False)
    baseline = HERE.parent / 'us_momrev_native_20261113_v1/runtime/inputs_recent/baseline.csv'
    assert sha(baseline) == '23964239438e721dccc3dc580ea4c578afc802e7ffc95263a65edccef2c88f71'
    decisions = pd.to_datetime(pd.read_csv(baseline, index_col=0).index)
    states = monthly_macro_surprise_states(actuals, forecasts, decisions, series_id='CORE_CPI_YOY', **args)
    states.to_csv(out / 'core_surprise_states.csv', index=False)
    probes = []
    for stop in [6, 17, 28, 41]:
        cutoff = states.decision_at.iloc[stop]
        old_states = states.iloc[:stop+1].copy()
        a, f = actuals.copy(), forecasts.copy()
        future_a = pd.to_datetime(a.available_at, utc=True) > cutoff
        future_f = pd.to_datetime(f.available_at, utc=True) > cutoff
        a.loc[future_a, 'value'] = -999999
        f.loc[future_f, 'value'] = 999999
        mutated = monthly_macro_surprise_states(a, f, decisions[:stop+1], series_id='CORE_CPI_YOY', **args)
        truncated = monthly_macro_surprise_states(actuals[~future_a], forecasts[~future_f],
            decisions[:stop+1], series_id='CORE_CPI_YOY', **args)
        for observed in [mutated, truncated]:
            for frame in [old_states, observed]:
                for name in ['forecast_published_at', 'forecast_available_at']:
                    if frame[name].isna().all():
                        frame[name] = pd.to_datetime(frame[name], utc=True)
            pd.testing.assert_frame_equal(old_states, observed, check_exact=True)
        probes.append(dict(cutoff=str(cutoff), comparisons=len(old_states)*2,
                           future_actuals=int(future_a.sum()), future_forecasts=int(future_f.sum())))
    save(out / 'causal_prefix_probes.json', probes)
    hypothesis = read(HERE / 'economic_hypothesis_prestate.json')
    known = states.state_known.to_numpy()
    hot = states.state_known & states.risk_high.eq(True)
    cool = states.state_known & states.risk_high.eq(False)
    counts = dict(known_decisions=int(known.sum()), hot=int(hot.sum()), cool=int(cool.sum()),
                  unknown_decisions=int((~known).sum()))
    gate = hypothesis['input_minimum_support']
    eligible = counts['known_decisions'] >= gate['known_decisions_gte'] and counts['hot'] >= gate['hot_gte'] and counts['cool'] >= gate['cool_gte']
    result = dict(completed_at=datetime.now(timezone.utc).isoformat(),
        status='native_input_support_passed_accounts_pending' if eligible else 'native_input_support_rejected',
        all_account_decisions=len(decisions), source_admitted_documents=len(source_audits),
        source_unknowns=unknown, forecasts=len(forecasts), admitted_surprise_rows=int(admitted.surprise_known.sum()),
        unprovided_or_unsupported_forecasts=int((~admitted.surprise_known).sum()),
        input_counts=counts, frozen_input_support=gate, account_admission=bool(eligible),
        pilot_documents_exact=prior_comparisons, unchanged_prior_macro_admit_output=True,
        old_closed_pilot_files_verified=len(old_internal), raw_bls_sources_reparsed=len(saved_receipts),
        native_preview_calls=len(captures), native_macro_admit_calls=1,
        native_monthly_state_calls=9, owner_internal_admit_calls=42 + sum((i+1)*2 for i in [6,17,28,41]),
        future_mutation_and_truncation_scenarios=4, prefix_state_comparisons=sum(row['comparisons'] for row in probes),
        new_factor_analysis_calls=0, new_factors=0, new_accounts=0, new_benches=0,
        calendar_cagr=None, max_drawdown=None, goal_complete=False,
        historical_firstseen_certified=False, continuous_news_coverage=False,
        native_original_historical_bytes_certified=False, new_market_requests=0,
        new_dividend_action_requests=0, orders=0, services_changed=False)
    save(HERE / 'results_v4.json', result)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
