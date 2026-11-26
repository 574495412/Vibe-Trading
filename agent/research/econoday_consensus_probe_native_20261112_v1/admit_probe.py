"""Complete a source-input pilot through the existing native admission owner.

Missing adjustment basis stays UNKNOWN. No factor, trading rule or account.
"""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import pandas as pd

from backtest.loaders.econoday_weekly_consensus import parse_weekly_cpi_candidates
from backtest.loaders.macro_surprises import admit_macro_surprises, FORECAST_FIELDS

HERE = Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')


def main():
    if (HERE / 'results.json').exists():
        raise RuntimeError('Completed pilot cannot be overwritten')
    source = json.loads((HERE / 'source_receipt.json').read_text())
    body = HERE / 'runtime/article.raw.html'
    assert source['status_code'] == 200 and source['complete'] and source['url'] == source['returned_url']
    assert sha(body) == source['captured_bytes_sha256']
    parsed = parse_weekly_cpi_candidates(body.read_bytes(), source_url=source['url'])
    assert parsed == json.loads((HERE / 'parsed_candidates.json').read_text())
    references = json.loads((HERE / 'reference_receipts.json').read_text())
    method_capture = next(r for r in references if r['name'] == 'methodology')
    # Provider-authored 2019 declaration was read through the public web before
    # the later direct HTTP403. Keep both observations;never call403 a document.
    method = dict(
        url='https://www.einnews.com/pr_news/484769640/econoday-delivers-live-and-historical-economic-data-to-ai-and-algorithmic-trading-firms',
        declared_publisher='Econoday', printed_publication_day='2019-05-10',
        evidence_kind='provider-authored public declaration read via web tool before direct HTTP capture',
        declared_statistic='median', declared_panel_size=20,
        direct_http_status=method_capture['status_code'],
        direct_methodology_document_captured=False, retry_or_identity_rotation=False,
        annual_adjustment_basis_resolved=False)
    save(HERE / 'methodology_review.json', method)
    actual_path = HERE.parent / 'macro_surprise_admission_native_20261112_v1/runtime/initial_release_contract.csv'
    source_owner = HERE.parents[1] / 'backtest/loaders/econoday_weekly_consensus.py'
    admission_owner = HERE.parents[1] / 'backtest/loaders/macro_surprises.py'
    plan = dict(at=datetime.now(timezone.utc).isoformat(), scope='native input admission only',
        statistic_resolution='explicit provider median declaration reviewed via web;direct403 preserved',
        adjustment_resolution='UNKNOWN remains UNKNOWN;no NSA inference',
        as_of='2026-09-30T23:59:59Z', forecast_source_id='econoday_consensus', forecast_statistic='median',
        dependencies={str(p):sha(p) for p in [actual_path,body,source_owner,admission_owner,
            HERE/'protocol.json',HERE/'source_receipt.json',HERE/'parsed_candidates.json',
            HERE/'methodology_review.json',Path(__file__)]})
    save(HERE / 'admission_plan.json', plan)
    actuals = pd.read_csv(actual_path)
    forecasts = pd.DataFrame(parsed['candidates'])
    try:
        admit_macro_surprises(actuals, forecasts.loc[:,FORECAST_FIELDS], as_of=plan['as_of'],
                              forecast_source_id='econoday_consensus', forecast_statistic='median')
    except ValueError as error:
        missing_statistic_rejection = str(error)
    else:
        raise AssertionError('Raw missing statistic must not silently become median')
    forecasts['forecast_statistic'] = method['declared_statistic']
    for row in forecasts.itertuples(index=False):
        actual, = actuals.loc[actuals.release_id.eq(row.release_id)].itertuples(index=False)
        assert pd.Timestamp(actual.published_at) == pd.Timestamp(row.expected_actual_publication)
        assert row.seasonal_adjustment == 'UNKNOWN'
    forecasts.loc[:,FORECAST_FIELDS].to_csv(HERE/'runtime/candidate_forecast_contract.csv',index=False)
    output = admit_macro_surprises(actuals, forecasts.loc[:,FORECAST_FIELDS], as_of=plan['as_of'],
                                   forecast_source_id='econoday_consensus', forecast_statistic='median')
    output.to_csv(HERE/'runtime/native_admission.csv',index=False)
    targeted = output[output.release_id.isin(forecasts.release_id)]
    assert len(targeted) == 2 and targeted.status.eq('unknown_measurement_mismatch:seasonal_adjustment').all()
    assert not output.surprise_known.any() and output.surprise.isna().all()
    assert len(output) == 168
    for path,digest in plan['dependencies'].items():
        assert sha(Path(path)) == digest
    result = dict(status='source_pilot_complete_inputs_not_qualified',
        candidate_forecasts=len(forecasts), known_surprises=int(output.surprise_known.sum()),
        initial_actual_measurements=len(output), statuses=output.status.value_counts().to_dict(),
        raw_missing_statistic_rejected=missing_statistic_rejection,
        annual_adjustment_metadata_unresolved=True, historical_first_seen_certified=False,
        target_release_ids=forecasts.release_id.tolist(),
        new_factor_definitions=0, factor_analysis_calls=0, native_accounts=0, benches=0,
        existing_zero_consensus_study_unchanged=True, current_text_pipeline_unchanged=True,
        goal_complete=False)
    save(HERE/'results.json',result)
    print(json.dumps(result),flush=True)


if __name__ == '__main__':
    main()
