"""Native reported-cap admission,Registry scores and actual batch factor_analysis."""
from collections import Counter
from pathlib import Path
import json,os,shutil
import numpy as np
import pandas as pd
import yaml
from common import HERE,ROOT,read,save,sha,panel
from backtest.loaders.industry_peer_inputs import admit_reported_market_proxy
from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool


def peer_panels(p,dates,codes):
    catalog=read(p['inputs']['peer_catalog'])
    names=sorted({r['peer']for k in ['compared','skipped']for r in catalog[k]})
    virtual=[n for n in names if n.startswith('cached_Alpha158_model_input:')]
    real=[n for n in names if n not in virtual and Path(n).is_file()]
    extra=HERE.parent/'sales_yield_source_native_20261116_v1/runtime/analysis/raw.csv'
    real=sorted(set(real+[str(extra)]))
    skipped=[dict(peer=n,reason='prior_derived_peer_not_available')for n in names if n not in real and n not in virtual]
    for path in real:yield path,panel(path),None
    bundle=Path(p['inputs']['feature_bundle']);axes=panel(bundle.parent/'baseline.csv')
    with np.load(bundle)as archive:
        for name in virtual:
            yield name,pd.DataFrame(archive[name.split(':',1)[1]],index=axes.index,columns=axes.columns),None
    for r in skipped:yield r['peer'],None,r['reason']


def main():
    assert not(HERE/'runtime').exists()
    p=read(HERE/'research_protocol.json');frozen=read(HERE/'implementation_freeze.json')
    for path,h in {**frozen['owner_hashes'],**frozen['input_hashes']}.items():assert sha(path)==h,path
    out=HERE/'runtime';out.mkdir();baseline=panel(p['inputs']['baseline']);labels=panel(p['inputs']['labels'])
    dates,codes=baseline.index,baseline.columns
    assert baseline.shape==(42,495)and labels.index.equals(dates)and labels.columns.equals(codes)
    nominal=panel(p['inputs']['nominal']);observed=baseline*np.nan
    prior=read(p['inputs']['parent_prepared'])['markets']['US']
    for source in yaml.safe_load(Path(prior['bridge']).read_text())['sources']:
        if source['symbol']in codes:observed[source['symbol']]=panel(source['path']).close.reindex(dates)
    pd.testing.assert_frame_equal(nominal,observed,check_exact=True)
    cap=baseline*np.nan;clocks=read(p['inputs']['snapshot_clocks']);proxy=read(p['inputs']['reported_proxy'])
    members=read(p['inputs']['issuer_plan'])['issuer_members'];reasons=Counter();states=[]
    for cik,names in sorted(members.items()):
        for name in names:
            symbol=name+'.US'
            if symbol not in codes:continue
            for day in dates:
                label=str(day.date());r=admit_reported_market_proxy(proxy.get(label,{}).get(cik),symbol=name,
                    asof=clocks[label]['asof'],source_date=label,nominal_quote=nominal.at[day,symbol])
                reasons[r['reason']]+=1
                if r['status']=='KNOWN_REPORTED_MARKET_PROXY':cap.at[day,symbol]=float(r['value'])
                states.append(dict(cik=cik,symbol=symbol,decision=label,asof=clocks[label]['asof'],admission=r))
    assert len(states)==20790
    pd.testing.assert_frame_equal(cap,panel(p['inputs']['prior_admitted_proxy']),check_exact=True)
    save(out/'native_input_admissions.json',states);cap.to_csv(out/'market_proxy.csv');nominal.to_csv(out/'nominal_price.csv')
    labels.to_csv(out/'labels.csv')
    mappings={'Size':{'fund:reported_market_proxy':cap},'Price':{'close':nominal.where(np.isfinite(nominal)&nominal.gt(0))}}
    registry=Registry();scores={};prefixes=[]
    for name,rule in p['factors'].items():
        folder=out/name;folder.mkdir();mapping=mappings[name]
        raw=registry.compute(rule['id'],mapping).where(baseline.notna());raw.to_csv(folder/'raw.csv');scores[name]=raw
        save(folder/'registry_metadata.json',registry.get(rule['id']).meta)
        for end in [dates[10],dates[21],dates[34]]:
            future={k:v.copy()for k,v in mapping.items()}
            for frame in future.values():frame.loc[frame.index>end]*=17
            a=registry.compute(rule['id'],future).where(baseline.notna()).loc[:end]
            b=registry.compute(rule['id'],{k:v.loc[:end]for k,v in mapping.items()}).where(baseline.loc[:end].notna())
            pd.testing.assert_frame_equal(raw.loc[:end],a,check_exact=True);pd.testing.assert_frame_equal(a,b,check_exact=True)
            prefixes.append(dict(factor=name,cutoff=str(end.date()),future_and_truncation_exact=True))
    save(HERE/'input_verification.json',dict(primary_native_admission_states=len(states),proxy_reasons=dict(reasons),
        all_nominal_quote_cells_bound_to_original_bridge=20790,prior_native_cap_panel_exact=True,
        known_market_proxy_cells=int(cap.notna().sum().sum()),registry_prefix_checks=prefixes,
        finite_scores={name:int(raw.notna().sum().sum())for name,raw in scores.items()},
        coverage={name:{str(d.date()):int(raw.loc[d].notna().sum())for d in dates}for name,raw in scores.items()},
        current_market_equity_and_historical_firstseen_certified=False,new_data_requests=0))
    # Reuse common peer reads for the two factors;all definitions/thresholds frozen.
    dedup={name:dict(compared=[],skipped=[])for name in scores}
    for peer,frame,reason in peer_panels(p,dates,codes):
        if reason or not frame.index.is_unique:
            for value in dedup.values():value['skipped'].append(dict(peer=peer,reason=reason or'duplicate_index'))
            continue
        frame=frame.reindex(index=dates,columns=codes).apply(pd.to_numeric,errors='coerce')
        for name,raw in scores.items():
            common=(raw.notna()&frame.notna()).sum(axis=1)
            corr=raw.corrwith(frame,axis=1,method='pearson').where(common>=30).dropna()
            if len(corr)<20:dedup[name]['skipped'].append(dict(peer=peer,reason='fewer_than20dates_with30matchedstocks'))
            else:dedup[name]['compared'].append(dict(peer=peer,dates=len(corr),mean_abs_pearson=float(corr.abs().mean())))
    for name,value in dedup.items():
        value['compared'].sort(key=lambda row:-row['mean_abs_pearson'])
        value['duplicate']=any(row['mean_abs_pearson']>.99 for row in value['compared'])
        value['scope']='Available scoped cache,not allRegistry';save(out/name/'deduplication.json',value)
    pair=scores['Size'].corrwith(scores['Price'],axis=1,method='pearson')
    save(out/'pair_correlation.json',dict(mean_abs_pearson=float(pair.abs().mean()),dates=int(pair.notna().sum())))
    store=out/'sdm';store.mkdir();os.environ.update(VIBE_TRADING_HOME=str(store),
        VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(store/'strategy_store.db'),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),
        VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.strategy_store._shared import get_store
    assert get_store().db_path.resolve()==(store/'strategy_store.db').resolve()
    screens={}
    for name,rule in p['factors'].items():
        folder=out/name;raw=scores[name];meta=registry.get(rule['id']).meta
        registration=json.loads(SdmRegisterTool().execute(artifact_type='factor',name=rule['id']+'_'+HERE.name,
            universe='equity_us',source_url=rule['source'],source_paper=rule['source_paper'],formula_latex=meta['formula_latex'],
            theme=meta['theme'],columns_required=meta['columns_required'],decay_horizon=meta['decay_horizon'],
            intended_use='SourceSizeOrNominalPriceResearch',limitations=';'.join(p['source_differences']),
            developer='LocalVibeResearch',model_version=HERE.name))
        assert registration['status']=='ok';save(folder/'sdm_registration.json',registration)
        coverage=bool((raw.notna()&labels.notna()).sum(axis=1).ge(50).all());receipts=[];summaries={}
        if coverage:
            for split,subset in [('all',dates),('first_half',dates[:21]),('second_half',dates[21:])]:
                target=folder/'diagnostics'/split;target.mkdir(parents=True)
                raw.loc[subset].to_csv(target/'factor.csv');labels.loc[subset].to_csv(target/'returns.csv')
                result=json.loads(FactorAnalysisTool().execute(factor_csv=str(target/'factor.csv'),return_csv=str(target/'returns.csv'),output_dir=str(target/'analysis'),n_groups=5))
                receipts.append(dict(split=split,result=result));save(folder/'factor_receipts.json',receipts)
                assert result['status']=='ok';summaries[split]=read(target/'analysis/ic_summary.json')
        gate=bool(coverage and len(summaries)==3 and all(s['ic_mean']>.03 and s['ir']>.5 and s['ic_positive_ratio']>.55 and s['ic_count']>=(24 if split=='all'else 12)for split,s in summaries.items()))
        admitted=gate and not dedup[name]['duplicate']
        if not admitted:
            result=json.loads(SdmStatusTool().execute(action='disable',artifact_id=registration['artifact']['id'],reason='FrozenSizePriceCandidateFailsInputPredictiveOrDedupGate;no sign,priceunit,proxy,windoworperiodrescue'))
            assert result['status']=='ok';save(folder/'sdm_disable.json',result)
        detail=json.loads(SdmStatusTool().execute(action='detail',artifact_id=registration['artifact']['id']));assert detail['status']=='ok';save(folder/'sdm_detail.json',detail)
        screens[name]=dict(factor_id=rule['id'],summaries=summaries,input_coverage_gate=coverage,predictive_gate=gate,
            duplicate=dedup[name]['duplicate'],conditional_account_admission=bool(admitted),actual_FA_calls=len(receipts),new_accounts=0,new_benches=0)
        save(HERE/'screen_results.json',screens)
        print('NATIVE_SIZE_PRICE_SCREEN',name,summaries,'admitted',admitted,flush=True)
    for path,h in {**frozen['owner_hashes'],**frozen['input_hashes']}.items():assert sha(path)==h,path
    save(out/'completion.json',dict(status='complete_native_admission_Registry_FA',actual_FA_calls=sum(s['actual_FA_calls']for s in screens.values()),
        new_accounts=0,new_benches=0,primary_rules_retuned=False))


if __name__=='__main__':main()
