"""Native monthly history/lag binding/Registry/FA; LR kept as duplicate input."""
import shutil
import numpy as np
import pandas as pd
from common import HERE, read, save, sha, panel
from backtest.loaders.lagged_reversal_inputs import medium_run_reversal_inputs
from src.factors.registry import Registry
from screen_stage import finish


def main():
    assert not (HERE / 'runtime').exists()
    p = read(HERE / 'research_protocol.json')
    frozen = read(HERE / 'implementation_freeze.json')
    for path, expected in {**frozen['owner_hashes'], **frozen['input_hashes']}.items():
        assert sha(path) == expected, path
    assert shutil.disk_usage(HERE).free >= p['storage']['minimum_free_bytes']
    price, blocked, baseline, labels = [panel(p['inputs'][key]) for key in ['price', 'nonordinary', 'baseline', 'labels']]
    dates, codes = baseline.index, baseline.columns
    assert baseline.shape == (42, 495) and labels.index.equals(dates) and labels.columns.equals(codes)
    assert price.columns.equals(codes) and blocked.columns.equals(codes)
    native = medium_run_reversal_inputs(price, blocked, dates, baseline.notna())
    out = HERE / 'runtime/analysis'
    out.mkdir(parents=True)
    for name, frame in native['panel'].items():
        frame.to_csv(out / (name + '.csv'))
    for name in ['monthly_close', 'monthly_return', 'monthly_events', 'existing_old_momentum', 'event_free']:
        native[name].to_csv(out / (name + '.csv'))
    pd.testing.assert_frame_equal(native['existing_old_momentum'], panel(p['inputs']['existing_old_momentum']), check_exact=True)
    # Source LR kernel is algebraically the existing old-return component.
    returns = native['monthly_return']
    source_lr = pd.DataFrame(1., index=returns.index, columns=returns.columns)
    for lag in range(13, 37):
        source_lr *= 1 + returns.shift(lag)
    source_lr = source_lr - 1
    reference = source_lr.reindex(dates.to_period('M'))
    reference.index = dates
    difference = (reference - native['existing_old_momentum']).abs()
    assert reference.notna().equals(native['existing_old_momentum'].notna())
    assert float(difference.max().max()) < 1e-12
    lr = -reference.where(native['panel']['selection_eligible'])
    lr.to_csv(out / 'duplicate_LR_source.csv')
    corr = lr.corrwith(native['existing_old_momentum'].where(native['panel']['selection_eligible']), axis=1).dropna()
    assert len(corr) == 42 and float(corr.abs().mean()) > .99
    save(out / 'LR_duplicate_admission.json', dict(status='existing_MomRev_continuous_component_duplicate',
        compared_finite_cells=int(reference.notna().sum().sum()), existing_cached_input_byte_value_parity=True,
        max_product_order_roundoff=float(difference.max().max()), mean_abs_pearson=float(corr.abs().mean()),
        dates=len(corr), new_Registry_definitions=0, new_FA_calls=0, native_accounts=0,
        no_missing_zero_branch_claim=True))
    registry = Registry()
    fields = native['panel']
    raw = registry.compute(p['factor_id'], fields).where(baseline.notna())
    raw.to_csv(out / 'raw.csv')
    labels.to_csv(out / 'labels.csv')
    save(HERE / 'registry_metadata.json', registry.get(p['factor_id']).meta)
    checks = []
    for end in [dates[10], dates[21], dates[34]]:
        changed = price.copy()
        changed.loc[changed.index > end] *= 7
        future_events = blocked.copy()
        future_events.loc[future_events.index > end] = True
        perturbed = medium_run_reversal_inputs(changed, future_events, dates, baseline.notna())['panel']
        subset = dates[dates <= end]
        truncated = medium_run_reversal_inputs(price.loc[:end], blocked.loc[:end], subset, baseline.loc[subset].notna())['panel']
        for name, frame in fields.items():
            pd.testing.assert_frame_equal(frame.loc[:end], perturbed[name].loc[:end], check_exact=True)
            pd.testing.assert_frame_equal(frame.loc[:end], truncated[name], check_exact=True)
        left = registry.compute(p['factor_id'], perturbed).loc[:end]
        right = registry.compute(p['factor_id'], truncated)
        pd.testing.assert_frame_equal(raw.loc[:end], left, check_exact=True)
        pd.testing.assert_frame_equal(left, right, check_exact=True)
        checks.append(dict(cutoff=str(end.date()), actual_future_price_and_events_perturbed=True,
                           native_inputs_and_Registry_prefix_exact=True))
    coverage = (raw.notna() & labels.notna()).sum(axis=1)
    save(HERE / 'input_verification.json', dict(months=len(returns), daily_rows=len(price),
        finite_scores=int(raw.notna().sum().sum()),
        known_by_decision={str(day.date()): int(coverage.loc[day]) for day in dates},
        exact_lag_input_cells=6 * 42 * 495, Registry_prefix_checks=checks,
        actual_native_input_rebuilds=7, actual_Registry_primary_calls=1,
        actual_Registry_prefix_recomputations=6, existing_MomRev_old_input_exact=True,
        metadata_error_issuers=0, new_market_financial_dividend_action_requests=0))
    finish(p, fields, raw, labels, dates, codes, registry, out)
    for path, expected in {**frozen['owner_hashes'], **frozen['input_hashes'],
                          **read(out / 'additional_input_hashes.json')}.items():
        assert sha(path) == expected, path
    save(out / 'completion.json', dict(status='complete_native_monthly_lag_Registry_FA', new_accounts=0, new_benches=0))


if __name__ == '__main__':
    main()
