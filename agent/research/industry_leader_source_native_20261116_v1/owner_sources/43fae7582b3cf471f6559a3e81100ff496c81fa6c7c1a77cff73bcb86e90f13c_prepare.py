"""Actual native source inputs, Registry calculation and predictive diagnostics."""
from collections import Counter
from datetime import datetime,timezone
from copy import deepcopy
import json,os
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.dataset as ds

from backtest.loaders.industry_peer_inputs import prepare_industry_leader_inputs,completed_leader_price_months
from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool
from freeze import HERE,RESEARCH,read,save,sha

def panel(path):return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')

def main():
    assert not(HERE/'runtime').exists()
    p=read(HERE/'protocol.json');frozen=read(HERE/'implementation_freeze.json')
    for path,h in {**frozen['files'],**frozen['input_hashes']}.items():assert sha(path)==h,path
    paths={k:Path(v['path'])for k,v in p['inputs'].items()};out=HERE/'runtime';out.mkdir()
    baseline=panel(paths['baseline']);labels=panel(paths['labels']);dates=baseline.index;codes=baseline.columns
    assert baseline.shape==(42,495)and labels.index.equals(dates)and labels.columns.equals(codes)
    prices=panel(paths['price']);blocked=panel(paths['nonordinary'])
    source=read(paths['decision_clocks']);clocks=pd.Series([source[str(d.date())]['asof']for d in dates],index=dates)
    formation=completed_leader_price_months(prices,clocks,event_mask=blocked)
    save(out/'formation_windows.json',formation['windows']);formation['returns'].to_csv(out/'formation_return.csv')
    # Input extraction only. Same cached nominal quote source as native old industry admission.
    data=ds.dataset(paths['nominal_source']).to_table(columns=['historical_symbol','date','nominal_candidate_close'],
        filter=ds.field('historical_symbol').isin([s[:-3]for s in codes])).to_pandas()
    data['date']=pd.to_datetime(data['date']);data=data[data['date'].isin(dates)]
    nominal=data.pivot(index='date',columns='historical_symbol',values='nominal_candidate_close').rename(columns=lambda s:s+'.US').reindex(index=dates,columns=codes).rename_axis(index=None,columns=None)
    nominal.to_csv(out/'nominal_close.csv')
    anchor=read(paths['members']);members={s+'.US':dict(cik=r['issuer_cik'],historical_symbol=s)for s,r in anchor['members'].items()if r['issuer_cik']}
    assert set(codes)<=set(members),'Unmapped original price identity remains unsupported'
    headers=read(paths['header_classifications']);snapshots=read(paths['share_snapshots']);mapping=read(paths['ff48_mapping'])
    header_receipt=read(paths['header_verification'])
    assert sha(paths['header_classifications'])==header_receipt['classifications_sha256']
    for path,h in header_receipt['files'].items():assert sha(path)==h,path
    save(out/'additional_input_hashes.json',header_receipt['files'])
    inputs,audit=prepare_industry_leader_inputs(nominal,formation['returns'],decision_clocks=clocks,
        security_members=members,classifications=headers,market_value_snapshots=snapshots,ff48_mapping=mapping)
    save(out/'input_audit.json',audit)
    for name,value in inputs.items():value.to_csv(out/(name+'.csv'))
    reg=Registry();save(out/'registry_metadata.json',reg.get(p['factor_id']).meta)
    raw=reg.compute(p['factor_id'],inputs).where(baseline.notna());raw.to_csv(out/'raw.csv')
    matched=baseline.where(raw.notna());matched.to_csv(out/'matched_baseline.csv')
    counts=(raw.notna()&labels.notna()).sum(axis=1)
    save(out/'coverage.json',dict(raw_cells=int(raw.notna().sum().sum()),minimum_matched_stocks=int(counts.min()),
        maximum_matched_stocks=int(counts.max()),native_input_states=len(audit),
        cap_unknown_reasons=dict(Counter(r.get('strict_market_proxy_reason')or r['proxy_unknown_reason']or'admitted'for r in audit)),
        classified_stock_months=int(inputs['industry_ff48'].notna().sum().sum()),
        admitted_market_cap_cells=int(inputs['market_value_proxy'].notna().sum().sum()),
        source_classification='FF48 from anchored2022SEC4digitSIC/pinned5054source facts;not sourceCRSPuniverse'))
    cutoff=dates[21];changed_prices=prices.copy();changed_prices.loc[changed_prices.index>cutoff]*=37
    changed_snapshots=deepcopy(snapshots);changed_states=0
    for day,rows in changed_snapshots.items():
        if pd.Timestamp(day)>cutoff:
            for row in rows.values():
                # Future snapshot availability becomes later; no past input changes.
                row['asof']=(pd.Timestamp(row['asof'])+pd.Timedelta(days=2)).isoformat();changed_states+=1
    prefix_clocks=clocks.loc[:cutoff]
    future_formation=completed_leader_price_months(changed_prices,prefix_clocks,event_mask=blocked)
    future,_=prepare_industry_leader_inputs(nominal.loc[:cutoff],future_formation['returns'],decision_clocks=prefix_clocks,
        security_members=members,classifications=headers,market_value_snapshots=changed_snapshots,ff48_mapping=mapping)
    short_formation=completed_leader_price_months(prices.loc[:cutoff],prefix_clocks,event_mask=blocked.loc[:cutoff])
    short,_=prepare_industry_leader_inputs(nominal.loc[:cutoff],short_formation['returns'],decision_clocks=prefix_clocks,
        security_members=members,classifications=headers,market_value_snapshots={d:r for d,r in snapshots.items()if pd.Timestamp(d)<=cutoff},ff48_mapping=mapping)
    for name in inputs:
        pd.testing.assert_frame_equal(inputs[name].loc[:cutoff],future[name],check_exact=True)
        pd.testing.assert_frame_equal(inputs[name].loc[:cutoff],short[name],check_exact=True)
    for other in [future,short]:
        expected=reg.compute(p['factor_id'],other).where(baseline.loc[:cutoff].notna())
        pd.testing.assert_frame_equal(raw.loc[:cutoff],expected,check_exact=True)
    save(out/'prefix_checks.json',dict(actual_future_price_cells_changed=int((prices.index>cutoff).sum()*len(codes)),
        future_share_snapshots_changed=changed_states,input_cells_each_comparison=4*len(prefix_clocks)*len(codes),
        Registry_cells_each_comparison=raw.loc[:cutoff].size,actual_truncation_exact=True,future_perturbation_exact=True))
    print('NATIVE_LEADER_INPUTS_READY',int(counts.min()),int(counts.max()),flush=True)
    catalog=read(paths['peer_catalog']);names={r['peer']for section in['compared','skipped']for r in catalog[section]}
    names.add(str(RESEARCH/'earnings_event_volume_native_20261116_v1/runtime/raw.csv'))
    bundle=RESEARCH/'qlib_xgboost_source_native_20261113_v1/runtime/features/features.npz';axes=panel(bundle.parent/'baseline.csv')
    compared=[];skipped=[];hashes={}
    with np.load(bundle)as archive:
        for name in sorted(names):
            if name.startswith('cached_Alpha158_model_input:'):other=pd.DataFrame(archive[name.split(':',1)[1]],index=axes.index,columns=axes.columns)
            elif Path(name).is_file():hashes[name]=sha(name);other=panel(name)
            else:skipped.append(dict(peer=name,reason='cache_absent'));continue
            if not other.index.is_unique:skipped.append(dict(peer=name,reason='duplicate_dates'));continue
            other=other.reindex_like(raw);support=(raw.notna()&other.notna()).sum(axis=1)
            corr=raw.corrwith(other,axis=1).where(support>=30).dropna()
            if len(corr)<20:skipped.append(dict(peer=name,reason='fewer20dates_with30stocks'));continue
            compared.append(dict(peer=name,dates=len(corr),mean_abs_pearson=float(corr.abs().mean())))
    compared.sort(key=lambda r:-r['mean_abs_pearson']);duplicate=any(r['mean_abs_pearson']>.99 for r in compared)
    save(out/'deduplication.json',dict(compared=compared,skipped=skipped,duplicate=duplicate,peer_hashes=hashes,
        bundle_sha256=sha(bundle),axes_sha256=sha(bundle.parent/'baseline.csv'),scope='available cached peers,not full Registry'))
    store=out/'sdm';store.mkdir();os.environ.update(VIBE_TRADING_HOME=str(store),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(store/'strategy_store.db'),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.strategy_store._shared import get_store
    assert get_store().db_path.resolve()==(store/'strategy_store.db').resolve()
    meta=reg.get(p['factor_id']).meta
    registered=json.loads(SdmRegisterTool().execute(artifact_type='factor',name=p['factor_id']+'_'+HERE.name,
        universe='equity_us',source_url=p['source_url'],source_paper='Hou2007 Table6 via pinned PythonIndRetBig;local input adaptation',
        formula_latex=meta['formula_latex'],theme=meta['theme'],columns_required=meta['columns_required'],decay_horizon=21,
        intended_use=p['hypothesis'],limitations=';'.join(p['source_differences'])))
    assert registered['status']=='ok',registered
    save(out/'sdm_registration.json',registered);receipts=[];summaries={};coverage=bool(counts.ge(50).all())
    if coverage:
        for policy,values in[('raw',raw),('matched_baseline',matched)]:
            summaries[policy]={}
            for split,subset in[('all',dates),('first_half',dates[:21]),('second_half',dates[21:])]:
                folder=out/'diagnostics'/policy/split;folder.mkdir(parents=True)
                values.loc[subset].to_csv(folder/'factor.csv');labels.loc[subset].to_csv(folder/'returns.csv')
                result=json.loads(FactorAnalysisTool().execute(factor_csv=str(folder/'factor.csv'),return_csv=str(folder/'returns.csv'),output_dir=str(folder/'analysis'),n_groups=5))
                receipts.append(dict(policy=policy,split=split,result=result));save(out/'factor_receipts.json',receipts)
                assert result['status']=='ok',result
                summaries[policy][split]=read(folder/'analysis/ic_summary.json')
    predictive=coverage and all(s['ic_mean']>.03 and s['ir']>.5 and s['ic_positive_ratio']>.55 and s['ic_count']>=(24 if k=='all'else 12)for k,s in summaries.get('raw',{}).items())
    admitted=bool(predictive and not duplicate)
    if not admitted:
        status=json.loads(SdmStatusTool().execute(action='disable',artifact_id=registered['artifact']['id'],reason='Frozen industry-leader coverage/prediction/dedup rejected;no source boundary or sign rescue'))
        assert status['status']=='ok';save(out/'sdm_disable.json',status)
    for path,h in {**frozen['files'],**frozen['input_hashes']}.items():assert sha(path)==h,path
    save(HERE/'screen_results.json',dict(completed_at=datetime.now(timezone.utc).isoformat(),status='native_industry_leader_screen_complete',summaries=summaries,
        coverage_gate=coverage,predictive_gate=bool(predictive),duplicate=duplicate,conditional_account_admission=admitted,
        actual_factor_analysis_calls=len(receipts),minimum_stocks=int(counts.min()),maximum_stocks=int(counts.max()),finite_factor_cells=int(raw.notna().sum().sum()),native_accounts=0,native_benches=0,independent_OOS=False,goal_complete=False,orders=0,services_changed=False))
    print('NATIVE_LEADER_SCREEN',summaries.get('raw'),'admitted',admitted,flush=True)

if __name__=='__main__':main()
