"""Fixed source-clock probes; no financial account or return selection."""
import numpy as np
import pandas as pd
from common import HERE, ROOT, read, save, sha
from backtest.loaders.hrp_inputs import load_hrp_history
from backtest.loaders.anticor_inputs import anticorrelation_relative_history
from src.quantlib.anticor_stable_allocation import anticorrelation_stable_allocation


def main():
    assert not (HERE / 'preflight_results.json').exists()
    p = read(HERE / 'protocol.json')
    receipt = read(HERE / 'test_receipt.json')
    assert receipt['actual_exit_code'] == receipt['failed'] == receipt['errors'] == receipt['skipped'] == 0
    for file, digest in receipt['owner_sha256'].items():
        assert sha(file) == digest
    for row in read(HERE / 'source_receipts.json'):
        assert sha(row['path']) == row['sha256']
    price, events = load_hrp_history(
        p['inputs']['price']['path'], p['inputs']['price']['sha256'],
        p['inputs']['blocked']['path'], p['inputs']['blocked']['sha256'])
    baseline = pd.read_csv(ROOT / 'agent/research/us_momrev_native_20261113_v1/runtime/inputs_recent/baseline.csv',
                           index_col=0, parse_dates=True, float_precision='round_trip')
    probes = []
    for day in ['2023-03-31', '2024-12-31', '2026-08-31']:
        scores = baseline.loc[day].dropna()
        selected = sorted(sorted(scores.index, key=lambda s: (-scores[s], s))[:10])
        history = anticorrelation_relative_history(price, events, selected, as_of=day)
        weights, diagnostic = anticorrelation_stable_allocation(history)
        changed = price.copy()
        changed.loc[changed.index > day] *= 1.173
        future = anticorrelation_relative_history(changed, events, selected, as_of=day)
        truncated = anticorrelation_relative_history(price.loc[:day], events.loc[:day], selected, as_of=day)
        pd.testing.assert_frame_equal(history, future, check_exact=True)
        pd.testing.assert_frame_equal(history, truncated, check_exact=True)
        for alternative in [future, truncated]:
            check, replay = anticorrelation_stable_allocation(alternative)
            pd.testing.assert_series_equal(weights, check, check_exact=True)
            assert replay == diagnostic
        assert np.isfinite(weights).all() and weights.ge(0).all() and weights.sum() <= 1+1e-10
        probes.append(dict(decision=day, selected=selected, history_rows=len(history),
                           weights=weights.to_dict(), diagnostic=diagnostic,
                           future_invariance=True, prefix_invariance=True))
    save(HERE / 'preflight_results.json', dict(status='passed',
         source_clock_probes=probes, actual_native_math_calls=9,
         selection='Three predeclared anchors,original score top10 only,not actual ANTICOR membership path',
         accounts=0, actual_initial_benches=0, no_account_returns=True,
         source_price_shape=list(price.shape), source_event_shape=list(events.shape),
         original_baseline_score_sha256=sha(ROOT / 'agent/research/us_momrev_native_20261113_v1/runtime/inputs_recent/baseline.csv')))
    print('ANTICOR_PREFLIGHT_PASSED', len(probes), 9, flush=True)


if __name__ == '__main__':
    main()
