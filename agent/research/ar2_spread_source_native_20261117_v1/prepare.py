"""Real native input/Registry/factor_analysis admission before funded accounts."""
from datetime import datetime, timezone
from pathlib import Path
import json, os, sqlite3
import numpy as np
import pandas as pd
import pyarrow.dataset as ds
from common import HERE, ROOT, read, save, sha
from backtest.loaders.ar2_spread import monthly_ar2_spread
from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool


def panel(path):
    return pd.read_csv(path, index_col=0, parse_dates=True, float_precision='round_trip')


def main():
    assert not (HERE/'screen_results.json').exists()
    p = read(HERE/'protocol.json')
    tests = read(HERE/'test_receipt.json')
    assert tests['actual_exit_code'] == 0
    assert tests['counts']['failures'] == tests['counts']['errors'] == tests['counts']['skipped'] == 0
    for path, digest in tests['owner_sha256'].items():
        assert sha(path) == digest
    for source in p['inputs'].values():
        assert sha(source['path']) == source['sha256']
    for source in read(HERE/'source_receipts.json'):
        assert source['status'] == 200 and sha(source['path']) == source['sha256']
    catalog = read(p['inputs']['peer_catalog']['path'])
    names = sorted({r['peer'] for key in ['compared', 'skipped'] for r in catalog[key]})
    virtual = [name for name in names if name.startswith('cached_Alpha158_model_input:')]
    real = [name for name in names if name not in virtual and Path(name).is_file()]
    additions = [
        'cs_spread_source_native_20261115_v1/runtime/raw.csv',
        'us_edge_liquidity_native_20261112_v1/runtime/inputs_recent/core_equity_neg_edge_spread_21.csv',
        'us_edge_liquidity_native_20261112_v1/runtime/inputs_recent/core_equity_neg_edge_spread_63.csv',
        'dollar_volume_source_native_20261115_v1/runtime_v3/raw.csv',
        'operating_indicators_source_native_20261114_v1/runtime/analysis/raw.csv',
        'market_leverage_source_native_20261114_v1/runtime/analysis/raw.csv',
        'ppe_inventory_investment_native_20261117_v1/runtime/analysis/raw.csv']
    real = sorted(set(real+[str(HERE.parent/name) for name in additions if (HERE.parent/name).is_file()]))
    bundle = HERE.parent/'qlib_xgboost_source_native_20261113_v1/runtime/features/features.npz'
    axes = bundle.parent/'baseline.csv'
    owners = [ROOT/name for name in [
        'agent/backtest/loaders/ar2_spread.py', 'agent/backtest/loaders/ar2_spread.md',
        'agent/src/factors/zoo/core/equity_neg_ar2_spread_month.py', 'agent/src/factors/registry.py',
        'agent/src/factors/factor_analysis_core.py', 'agent/src/tools/factor_analysis_tool.py',
        'agent/src/tools/sdm_register_tool.py', 'agent/src/tools/sdm_status_tool.py',
        'agent/src/skills/factor-research/SKILL.md', 'agent/src/skills/strategy-dev-manager/SKILL.md']]
    owners += [Path(q) for q in tests['owner_sha256']]
    owners += [HERE/name for name in ['prepare.py', 'common.py', 'protocol.json', 'test_receipt.json',
                                      'source_receipts.json', 'native_document_readback.json']]
    frozen = {str(q): sha(q) for q in owners+[Path(q) for q in real]+[bundle, axes]}
    save(HERE/'implementation_freeze.json', dict(frozen_at=datetime.now(timezone.utc).isoformat(),
        before_actual_new_AR2_features_or_diagnostics=True, owner_and_peer_hashes=frozen,
        inputs=p['inputs'], source_files=p['source_files']))
    out = HERE/'runtime'
    out.mkdir(exist_ok=False)
    baseline = panel(p['inputs']['baseline']['path'])
    labels = panel(p['inputs']['labels']['path'])
    assert baseline.shape == labels.shape == (42, 495)
    assert baseline.index.equals(labels.index) and baseline.columns.equals(labels.columns)
    dates, codes = baseline.index, baseline.columns
    blocked = panel(p['inputs']['blocked']['path'])
    source_volume = panel(p['inputs']['volume']['path'])
    volume = source_volume.reindex(index=blocked.index, columns=codes)
    assert blocked.index.equals(volume.index) and blocked.columns.equals(codes)
    # The existing nonordinary matrix omits pure splits. Nominal cross-day
    # prices additionally need all already-known unit-changing actions guarded.
    original_blocked_cells = int(blocked.sum().sum())
    action_flags = []
    for event in read(p['inputs']['base_config']['path'])['us_corporate_actions']:
        if event['kind'] in {'dividend', 'cash_dividend'} or event['symbol'] not in codes:
            continue
        day = pd.Timestamp(min(event['date'], event.get('legal_date', event['date'])))
        if volume.index[0] <= day <= volume.index[-1]:
            session = volume.index[volume.index.searchsorted(day)]
            blocked.at[session, event['symbol']] = True
            action_flags.append(dict(symbol=event['symbol'], kind=event['kind'],
                                     event_date=str(day.date()), source_session=str(session.date())))
    cols = ['historical_symbol', 'date']+['nominal_candidate_'+key for key in ['high', 'low', 'close']]
    table = ds.dataset(p['inputs']['nominal']['path']).to_table(columns=cols,
        filter=ds.field('historical_symbol').isin([s[:-3] for s in codes])).to_pandas()
    table['date'] = pd.to_datetime(table['date'])
    assert not table.duplicated(['historical_symbol', 'date']).any()
    ohlc = {key: table.pivot(index='date', columns='historical_symbol', values='nominal_candidate_'+key)
        .rename(columns=lambda s: s+'.US').reindex(index=volume.index, columns=codes)
        .rename_axis(columns=None).astype(float) for key in ['high', 'low', 'close']}
    result = monthly_ar2_spread(ohlc, volume, dates, event_mask=blocked)
    spread = result['spread']
    registry = Registry()
    metadata = registry.get(p['factor_id']).meta
    raw = registry.compute(p['factor_id'], dict(close=ohlc['close'].reindex(dates),
        ar2_highlowclose_spread_month=spread)).where(baseline.notna())
    assert len(registry.list(zoo='core')) == 121 and registry.health()['failed'] == 0
    save(out/'metadata.json', metadata)
    spread.to_csv(out/'spreads.csv')
    raw.to_csv(out/'raw.csv')
    result['daily_squared_spread'].to_csv(out/'daily_squared_spread.csv')
    result['daily_spread'].to_csv(out/'daily_spread.csv')
    volume.to_csv(out/'volume.csv')
    blocked.to_csv(out/'event_mask.csv')
    for key, value in ohlc.items():
        value.to_csv(out/f'ohlc_{key}.csv')
    save(out/'input_coverage.json', dict(monthly=result['coverage'],
        matched_stock_labels=[dict(date=str(d.date()), stocks=int(n))
                      for d,n in (raw.notna() & labels.notna()).sum(axis=1).items()],
        raw_finite_cells=int(raw.notna().sum().sum()),
        zero_raw_cells=int(raw.eq(0).sum().sum()), nonordinary_flags=int(blocked.sum().sum())))
    save(out/'event_mask_provenance.json', dict(original_nonordinary_cells=original_blocked_cells,
        union_known_action_cells=int(blocked.sum().sum()), source_actions=action_flags,
        source_config_sha256=p['inputs']['base_config']['sha256'],
        original_mask_sha256=p['inputs']['blocked']['sha256'],
        new_corporate_action_requests=0, complete_historical_action_certification=False))
    save(out/'axis_provenance.json', dict(source_volume_rows=len(source_volume),
        admitted_source_rows=len(volume), admitted_start=str(volume.index[0].date()),
        admitted_end=str(volume.index[-1].date()),
        unused_source_volume_rows=int((~source_volume.index.isin(blocked.index)).sum()),
        source_volume_rows_missing_on_admitted_axis=int((~blocked.index.isin(source_volume.index)).sum()),
        missing_volume_values_remain_unknown=True, source_calendar_not_compressed=True))
    probes = []
    for cutoff in ['2023-03-31', '2024-12-31', '2026-08-31']:
        observed = dates[dates <= cutoff]
        changed = {key: value.copy() for key, value in ohlc.items()}
        changed_volume = volume.copy()
        for value in changed.values():
            value.loc[value.index > cutoff] *= 1.137
        changed_volume.loc[changed_volume.index > cutoff] *= 1.131
        future = monthly_ar2_spread(changed, changed_volume, observed, event_mask=blocked)['spread']
        prefix = monthly_ar2_spread({key:value.loc[:cutoff] for key,value in ohlc.items()},
            volume.loc[:cutoff], observed, event_mask=blocked.loc[:cutoff])['spread']
        pd.testing.assert_frame_equal(spread.loc[observed], future, check_exact=True)
        pd.testing.assert_frame_equal(spread.loc[observed], prefix, check_exact=True)
        probes.append(dict(cutoff=cutoff, checked_cells=int(len(observed)*len(codes)),
                           actual_future_perturbation_exact=True, actual_prefix_exact=True))
    save(out/'causal_probes.json', dict(probes=probes, actual_native_loader_calls=7,
                                      no_funded_account_math=True))
    compared, skipped = [], []

    def peers():
        for name in real:
            yield name, panel(name)
        axis = panel(axes)
        with np.load(bundle) as archive:
            for name in virtual:
                yield name, pd.DataFrame(archive[name.split(':',1)[1]], index=axis.index, columns=axis.columns)

    for name, frame in peers():
        if not frame.index.is_unique:
            skipped.append(dict(peer=name, reason='duplicate_index'))
            continue
        frame = frame.reindex(index=dates, columns=codes).apply(pd.to_numeric, errors='coerce')
        common = (raw.notna() & frame.notna()).sum(axis=1)
        corr = raw.corrwith(frame, axis=1, method='pearson').where(common >= p['gate']['dedup_min_stocks']).dropna()
        if len(corr) < p['gate']['dedup_min_dates']:
            skipped.append(dict(peer=name, reason='insufficient_common_dates_or_stocks'))
        else:
            compared.append(dict(peer=name, dates=len(corr), mean_abs_pearson=float(corr.abs().mean())))
    compared.sort(key=lambda row: -row['mean_abs_pearson'])
    duplicate = any(row['mean_abs_pearson'] > p['gate']['dedup_mean_abs_pearson_gt'] for row in compared)
    save(out/'deduplication.json', dict(compared=compared, skipped=skipped, duplicate=duplicate,
        scope='Available listed cached peers including CS/EDGE21/63;not all Registry'))
    store = out/'sdm'
    store.mkdir()
    os.environ.update(VIBE_TRADING_HOME=str(store),
        VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(store/'strategy_store.db'),
        VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE), VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.strategy_store._shared import get_store
    assert get_store().db_path.resolve() == (store/'strategy_store.db').resolve()
    registration = json.loads(SdmRegisterTool().execute(artifact_type='factor',
        name=p['factor_id']+'_'+HERE.name, universe='equity_us',
        source_url=p['source_files']['ar.R']['url'],
        source_paper='AbdiRanaldo2017 spread measurement;negative return sign is local hypothesis',
        formula_latex=metadata['formula_latex'], theme=metadata['theme'],
        columns_required=metadata['columns_required']+metadata['extras_required'], decay_horizon=21,
        intended_use='Frozen local negative AR2 monthly characteristic', limitations=';'.join(p['limitations'])))
    save(out/'sdm_registration.json', registration)
    assert registration['status'] == 'ok' and registration['artifact']['decay_horizon'] == 21
    coverage = bool((raw.notna() & labels.notna()).sum(axis=1).ge(p['gate']['minimum_stocks_each_date']).all())
    summaries, fa = {}, []
    if coverage and not duplicate:
        for split, subset in [('all',dates), ('first_half',dates[:21]), ('second_half',dates[21:])]:
            folder = out/'diagnostics'/split
            folder.mkdir(parents=True)
            raw.loc[subset].to_csv(folder/'factor.csv')
            labels.loc[subset].to_csv(folder/'returns.csv')
            response = json.loads(FactorAnalysisTool().execute(factor_csv=str(folder/'factor.csv'),
                return_csv=str(folder/'returns.csv'), output_dir=str(folder/'analysis'), n_groups=5))
            fa.append(dict(split=split, result=response))
            save(out/'factor_receipts.json', fa)
            assert response['status'] == 'ok', response
            summaries[split] = read(folder/'analysis/ic_summary.json')
    else:
        save(out/'factor_receipts.json', [])
    gate = coverage and len(summaries) == 3 and all(
        summary['ic_mean'] > p['gate']['ic_mean_gt'] and summary['ir'] > p['gate']['ir_gt']
        and summary['ic_positive_ratio'] > p['gate']['positive_ratio_gt']
        and summary['ic_count'] >= p['gate']['valid_dates_all_first_second'][0 if split == 'all' else 1]
        for split, summary in summaries.items())
    admitted = bool(gate and not duplicate)
    if not admitted:
        disabled = json.loads(SdmStatusTool().execute(action='disable', artifact_id=registration['artifact']['id'],
            reason='Frozen negativeAR2 fails coverage/dedup/predictive gates;retain failure without postresult changes'))
        assert disabled['status'] == 'ok'
        save(out/'sdm_disable.json', disabled)
    for path, digest in frozen.items():
        assert sha(path) == digest, path
    for path, digest in p['original14financial_files_exact'].items():
        assert sha(path) == digest
    save(HERE/'screen_results.json', dict(status='native_AR2_screen_complete', summaries=summaries,
        input_coverage_gate=coverage, predictive_gate=bool(gate), duplicate=duplicate,
        conditional_account_admission=admitted, actual_factor_analysis_calls=len(fa),
        minimum_stocks_per_date=int((raw.notna() & labels.notna()).sum(axis=1).min()),
        new_Registry_definitions=1, core_total=121, core_research=112, accepted_new_stock_alphas=0,
        new_accounts=0, actual_benches=0, goal_complete=False, independent_OOS=False))
    print('NATIVE_AR2_SCREEN_TERMINAL', summaries, 'duplicate', duplicate, 'account_admitted', admitted, flush=True)


if __name__ == '__main__':
    main()
