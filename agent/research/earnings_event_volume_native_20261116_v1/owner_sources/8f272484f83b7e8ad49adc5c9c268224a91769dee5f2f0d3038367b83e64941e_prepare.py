"""Frozen native daily inputs -> Registry -> actual factor_analysis calls."""
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

from backtest.loaders.earnings_event_volume import earnings_event_volume_inputs
from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool
from freeze import HERE, RESEARCH, read, save, sha


def panel(path):
    return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')


def main():
    assert not (HERE/'runtime').exists()
    protocol = read(HERE/'protocol.json'); frozen = read(HERE/'implementation_freeze.json')
    for path,digest in {**frozen['files'],**frozen['input_hashes']}.items():
        assert sha(path) == digest, path
    paths = {k:Path(v['path']) for k,v in protocol['inputs'].items()}
    out = HERE/'runtime'; out.mkdir()
    baseline = panel(paths['baseline']); labels = panel(paths['labels'])
    assert baseline.shape == (42,495) and labels.index.equals(baseline.index) and labels.columns.equals(baseline.columns)
    volume = panel(paths['volume']).reindex(columns=baseline.columns)
    assert volume.index[0] == pd.Timestamp('2020-01-02')
    decision_source = read(paths['decision_clocks'])
    clocks = pd.Series([decision_source[str(d.date())]['asof'] for d in baseline.index],index=baseline.index)
    selected = read(paths['event_manifest'])
    unit_source = read(paths['unit_events']); events = unit_source['pure_splits']+unit_source['nonordinary']
    prepared = earnings_event_volume_inputs(volume,selected,clocks,events)
    for key,value in prepared['panel'].items():
        value.to_csv(out/(key+'.csv'))
    save(out/'snapshots.json',prepared['ledger'])
    save(out/'input_coverage.json',dict(reasons=dict(Counter(r['reason'] or 'admitted' for r in prepared['ledger'])),
        stock_decisions=len(prepared['ledger']),initial_earnings_release_certified=False,
        reference_observations=56,event_observations=3,original_events_not_reselected=True,
        source_units='reconstructed nominal provider shares;not turnover or original tape',new_data_requests=0))
    registry = Registry(); meta = registry.get(protocol['factor_id']).meta
    save(out/'registry_metadata.json',meta)
    raw = registry.compute(protocol['factor_id'],dict(close=baseline*0+100.,**prepared['panel'])).where(baseline.notna())
    raw.to_csv(out/'raw.csv'); matched = baseline.where(raw.notna()); matched.to_csv(out/'matched_baseline.csv')
    # Real future-only volume changes and actual truncated inputs, before diagnostics.
    cutoff = baseline.index[21]
    altered = volume.copy(); altered.loc[altered.index>cutoff] *= 17
    future = earnings_event_volume_inputs(altered,selected,clocks.loc[:cutoff],events)['panel']
    prefix_events = [r for r in events if pd.Timestamp(r['date']) <= cutoff]
    prefix_selected = {s:[r for r in rows if r['decision'] <= str(cutoff.date())] for s,rows in selected.items()}
    truncated = earnings_event_volume_inputs(volume.loc[:cutoff],prefix_selected,clocks.loc[:cutoff],prefix_events)['panel']
    cells = 0
    for key,values in prepared['panel'].items():
        pd.testing.assert_frame_equal(values.loc[:cutoff],future[key],check_exact=True)
        pd.testing.assert_frame_equal(values.loc[:cutoff],truncated[key],check_exact=True)
        cells += values.loc[:cutoff].size
    save(out/'prefix_checks.json',dict(actual_future_volume_cells_changed=int((volume.index>cutoff).sum()*volume.shape[1]),
        real_native_future_prefix_exact=True,actual_truncated_source_prefix_exact=True,
        input_cells_each_comparison=cells,cutoff=str(cutoff.date()),historical_first_seen_certified=False))
    print('NATIVE_INPUTS_READY',dict(Counter(r['reason'] or 'admitted' for r in prepared['ledger'])),flush=True)
    catalog = read(paths['peer_catalog'])
    peers = {r['peer'] for section in ['compared','skipped'] for r in catalog[section]}
    peers.add(str(RESEARCH/'sales_inventory_growth_native_20261115_v1/runtime/analysis/raw.csv'))
    bundle = RESEARCH/'qlib_xgboost_source_native_20261113_v1/runtime/features/features.npz'
    axes = panel(bundle.parent/'baseline.csv'); compared = []; skipped = []; hashes = {}
    with np.load(bundle) as archive:
        for name in sorted(peers):
            if name.startswith('cached_Alpha158_model_input:'):
                other = pd.DataFrame(archive[name.split(':',1)[1]],index=axes.index,columns=axes.columns)
            elif Path(name).is_file():
                hashes[name] = sha(name); other = panel(name)
            else:
                skipped.append(dict(peer=name,reason='cache_absent')); continue
            if not other.index.is_unique:
                skipped.append(dict(peer=name,reason='duplicate_dates')); continue
            other = other.reindex_like(raw)
            support = (raw.notna()&other.notna()).sum(axis=1)
            corr = raw.corrwith(other,axis=1).where(support>=30).dropna()
            if len(corr)<20:
                skipped.append(dict(peer=name,reason='fewer20dates_with30stocks')); continue
            compared.append(dict(peer=name,dates=len(corr),mean_abs_pearson=float(corr.abs().mean())))
    compared.sort(key=lambda r:-r['mean_abs_pearson'])
    duplicate = any(r['mean_abs_pearson']>.99 for r in compared)
    save(out/'deduplication.json',dict(compared=compared,skipped=skipped,duplicate=duplicate,
        peer_hashes=hashes,bundle_sha256=sha(bundle),axes_sha256=sha(bundle.parent/'baseline.csv'),
        scope='available sufficient-support cached panels;not every Registry definition'))
    store = out/'sdm'; store.mkdir()
    os.environ.update(VIBE_TRADING_HOME=str(store),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(store/'strategy_store.db'),
        VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.strategy_store._shared import get_store
    assert get_store().db_path.resolve() == (store/'strategy_store.db').resolve()
    registered = json.loads(SdmRegisterTool().execute(artifact_type='factor',
        name=protocol['factor_id']+'_'+HERE.name,universe='equity_us',source_url=protocol['source_url'],
        source_paper='Lerman/Livnat/Mendenhall2008 eq4;local SECdate/provider-volume/monthly adaptation',
        formula_latex=meta['formula_latex'],theme=meta['theme'],columns_required=meta['columns_required'],
        decay_horizon=21,intended_use=protocol['hypothesis'],limitations=';'.join(protocol['source_differences'])))
    assert registered['status']=='ok',registered
    save(out/'sdm_registration.json',registered)
    count = (raw.notna()&labels.notna()).sum(axis=1)
    coverage = bool(count.ge(50).all()); summaries = {}; receipts = []
    if coverage:
        for policy,values in [('raw',raw),('matched_baseline',matched)]:
            summaries[policy] = {}
            for split,dates in [('all',raw.index),('first_half',raw.index[:21]),('second_half',raw.index[21:])]:
                folder = out/'diagnostics'/policy/split; folder.mkdir(parents=True)
                values.loc[dates].to_csv(folder/'factor.csv'); labels.loc[dates].to_csv(folder/'returns.csv')
                result = json.loads(FactorAnalysisTool().execute(factor_csv=str(folder/'factor.csv'),
                    return_csv=str(folder/'returns.csv'),output_dir=str(folder/'analysis'),n_groups=5))
                receipts.append(dict(policy=policy,split=split,result=result))
                save(out/'factor_receipts.json',receipts)
                assert result['status']=='ok',result
                summaries[policy][split] = read(folder/'analysis/ic_summary.json')
    predictive = coverage and all(s['ic_mean']>.03 and s['ir']>.5 and s['ic_positive_ratio']>.55
        and s['ic_count'] >= (24 if name=='all' else 12) for name,s in summaries.get('raw',{}).items())
    admitted = bool(predictive and not duplicate)
    if not admitted:
        status = json.loads(SdmStatusTool().execute(action='disable',artifact_id=registered['artifact']['id'],
            reason='Frozen event-volume coverage/predictive/dedup gate rejected;no sign/window rescue'))
        assert status['status']=='ok',status
        save(out/'sdm_disable.json',status)
    for path,digest in {**frozen['files'],**frozen['input_hashes']}.items():
        assert sha(path)==digest,path
    save(HERE/'screen_results.json',dict(completed_at=datetime.now(timezone.utc).isoformat(),
        status='native_event_volume_screen_complete',summaries=summaries,coverage_gate=coverage,
        predictive_gate=bool(predictive),duplicate=duplicate,conditional_account_admission=admitted,
        actual_factor_analysis_calls=len(receipts),minimum_stocks=int(count.min()),maximum_stocks=int(count.max()),
        finite_factor_cells=int(raw.notna().sum().sum()),native_accounts=0,native_benches=0,
        independent_OOS=False,goal_complete=False,orders=0,services_changed=False))
    print('NATIVE_EVENT_VOLUME_SCREEN',summaries.get('raw'),'admitted',admitted,flush=True)


if __name__ == '__main__':
    main()
