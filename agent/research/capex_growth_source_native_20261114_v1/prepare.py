"""Owning SEC input admission, Registry and actual native diagnostics."""
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
import hashlib,json,os,shutil

import numpy as np
import pandas as pd

from common import HERE,ROOT,read,sha,save
from backtest.loaders.sec_capex_growth import index_reported_capex_facts,admit_annual_capex_growth
from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool


def panel(path):return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')


def main():
    p=read(HERE/'protocol.json');assert sha(p['source_dependencies_path'])==p['source_dependencies_sha256']
    for path,h in p['input_hashes'].items():assert sha(path)==h,path
    for r in read(HERE/'source_receipts.json'):assert r['status']==200 and sha(r['path'])==r['sha256']
    tests=read(HERE/'test_receipt.json');assert tests['passed']==28 and sha(HERE/'tests.log')==tests['log_sha256']
    for path,h in tests['source_hashes'].items():assert sha(path)==h,path
    owners=[ROOT/name for name in ['agent/backtest/loaders/sec_capex_growth.py','agent/backtest/loaders/sec_capex_growth.md',
        'agent/src/factors/zoo/core/neg_capex_growth_2y.py','agent/tests/test_sec_capex_growth.py',
        'agent/tests/factors/test_core_registry.py','agent/backtest/loaders/annual_filing_inputs.py',
        'agent/src/factors/registry.py','agent/src/factors/factor_analysis_core.py','agent/src/tools/factor_analysis_tool.py',
        'agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md']]
    owners+=list(HERE.glob('*.py'))+[HERE/n for n in ['protocol.json','source_metadata.json','source_receipts.json','native_document_receipts.json','test_receipt.json','tests.log','references/LICENSE']]
    hashes={str(path):sha(path)for path in owners}
    save(HERE/'implementation_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),owner_hashes=hashes,
        input_hashes=p['input_hashes'],source_sign=-1,new_scores_or_outcomes_seen=False))
    for path in owners:
        dest=HERE/'owner_sources'/path.relative_to(ROOT);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,dest)
    out=HERE/'runtime/analysis';out.mkdir(parents=True,exist_ok=False);snapshots=out/'snapshots';snapshots.mkdir()
    baseline=panel(p['inputs']['baseline']);labels=panel(p['inputs']['labels']);dates,codes=baseline.index,baseline.columns
    assert len(dates)==42 and len(codes)==495 and dates.equals(labels.index)and codes.equals(labels.columns)
    clocks=read(p['inputs']['snapshot_clocks']);members=read(p['inputs']['issuer_plan'])['issuer_members']
    fields={name:pd.DataFrame(np.nan,index=dates,columns=codes)for name in ['current','lag1','lag2']}
    counts=Counter();records=known=future_checks=future_rows=0
    for number,(cik,names)in enumerate(sorted(members.items()),1):
        stocks=[name+'.US'for name in names if name+'.US'in codes]
        if not stocks:continue
        source=read(Path(p['inputs']['financial_source_root'])/(cik+'.json'))
        fact_paths=[path for path in source['sources']if path.endswith('/companyfacts.json')];assert len(fact_paths)==1
        index=index_reported_capex_facts(read(fact_paths[0]));rows=[];proofs={}
        for day in dates:
            label=str(day.date());state=source['states'].get(label,{})
            annual=source['annual_records'].get(state.get('accession'))if state.get('status')=='DISCLOSURE_CHECKED_NOT_SECURITY_ADMITTED'else None
            result=admit_annual_capex_growth(annual,index,asof=clocks[label]['asof'])
            digest=hashlib.sha256(json.dumps(result,sort_keys=True,allow_nan=False).encode()).hexdigest()
            proofs[digest]=result;rows.append(dict(decision=label,symbols=stocks,selected_state=state,proof_sha256=digest))
            counts[result['reason']]+=1;records+=1
            if result['status']=='KNOWN_REPORTED_CAPEX':
                known+=1
                for name in fields:
                    for symbol in stocks:fields[name].at[day,symbol]=float(result['fields'][name]['value'])
        # Real raw future-file perturbation and truncation on the same selected state.
        label=str(dates[21].date());state=source['states'].get(label,{})
        annual=source['annual_records'].get(state.get('accession'))if state.get('status')=='DISCLOSURE_CHECKED_NOT_SECURITY_ADMITTED'else None
        original=admit_annual_capex_growth(annual,index,asof=clocks[label]['asof'])
        nfuture=sum(r.get('filed','9999')>label for rr in index.values()for r in rr);future_rows+=nfuture
        truncated={k:[r for r in rr if r.get('filed','9999')<=label]for k,rr in index.items()}
        perturbed={k:[dict(r,val=999999999999999)if r.get('filed','9999')>label else r for r in rr]for k,rr in index.items()}
        assert admit_annual_capex_growth(annual,truncated,asof=clocks[label]['asof'])==original
        assert admit_annual_capex_growth(annual,perturbed,asof=clocks[label]['asof'])==original;future_checks+=1
        save(snapshots/(cik+'.json'),dict(states=rows,proofs=proofs,raw_future_rows=nfuture))
        if shutil.disk_usage(HERE).free<1024**3 or sum(q.stat().st_size for q in snapshots.glob('*.json'))>128*1024**2:
            raise RuntimeError('Bounded1GiBfree/128MiBown-input budget;preserve partial evidence,no diagnostics')
        if number%100==0:print('CAPEX_NATIVE_ISSUERS',number,flush=True)
    for name,frame in fields.items():frame.to_csv(out/(name+'.csv'))
    registry=Registry();raw=registry.compute(p['factor_id'],{'fund:annual_reported_capex':fields['current'],
        'fund:reported_capex_lag2y':fields['lag2']}).where(baseline.notna())
    raw.to_csv(out/'raw.csv');labels.to_csv(out/'labels.csv');save(HERE/'registry_metadata.json',registry.get(p['factor_id']).meta)
    catalog=read(p['inputs']['peer_catalog']);names=sorted({r['peer']for k in ['compared','skipped']for r in catalog[k]})
    virtual=[n for n in names if n.startswith('cached_Alpha158_model_input:')]
    real=[n for n in names if n not in virtual and Path(n).is_file()]
    derived=[n for n in names if n not in virtual and n not in real]
    real+= [str(HERE.parent/'vix_beta_source_native_20261114_v1/runtime/analysis/raw.csv'),
        str(HERE.parent/'us_inventory_change_native_20261113_v1/runtime/raw_inventory_change.csv'),
        str(HERE.parent/'us_inventory_change_native_20261113_v1/runtime/existing_asset_growth.csv')]
    real=sorted(set(real));bundle=HERE.parent/'qlib_xgboost_source_native_20261113_v1/runtime/features/features.npz';axes_path=bundle.parent/'baseline.csv'
    extra={path:sha(path)for path in real+[str(bundle),str(axes_path)]};compared=[]
    skipped=[dict(peer=name,reason='previous_derived_peer_not_recomputed')for name in derived]
    def peers():
        for path in real:yield path,panel(path)
        axes=panel(axes_path)
        with np.load(bundle)as archive:
            for name in virtual:yield name,pd.DataFrame(archive[name.split(':',1)[1]],index=axes.index,columns=axes.columns)
    for name,frame in peers():
        if not frame.index.is_unique:skipped.append(dict(peer=name,reason='duplicate_index'));continue
        frame=frame.reindex(index=dates,columns=codes).apply(pd.to_numeric,errors='coerce');shared=(raw.notna()&frame.notna()).sum(axis=1)
        corr=raw.corrwith(frame,axis=1,method='pearson').where(shared>=30).dropna()
        if len(corr)<20:skipped.append(dict(peer=name,reason='fewer_than20dates_with30stocks'));continue
        compared.append(dict(peer=name,matched_dates=len(corr),mean_abs_pearson=float(corr.abs().mean())))
    compared.sort(key=lambda r:-r['mean_abs_pearson']);duplicate=any(r['mean_abs_pearson']>.99 for r in compared)
    save(out/'deduplication.json',dict(compared=compared,skipped=skipped,duplicate=duplicate,scope='AvailablecachedpanelsplusnewVIX/oldinventory/assetgrowth,not allRegistry'))
    save(out/'additional_input_hashes.json',extra)
    store=out/'sdm';store.mkdir();os.environ.update(VIBE_TRADING_HOME=str(store),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(store/'strategy_store.db'),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.strategy_store._shared import get_store
    assert get_store().db_path.resolve()==(store/'strategy_store.db').resolve()
    meta=registry.get(p['factor_id']).meta
    registration=json.loads(SdmRegisterTool().execute(artifact_type='factor',name=p['factor_id']+'_'+HERE.name,universe='equity_us',source_url=p['source'],source_paper='AndersonGarciaFeijoo2006viaOpenSourceAP',formula_latex=meta['formula_latex'],theme=meta['theme'],columns_required=meta['columns_required']+meta['extras_required'],intended_use='StrictreportedtwofiscalyearCAPEXgrowth',limitations=';'.join(p['source_differences']),developer='LocalVibeResearch',model_version=HERE.name))
    save(out/'sdm_registration.json',registration);assert registration['status']=='ok'
    coverage=bool(raw.notna().sum(axis=1).ge(50).all());receipts=[];summaries={}
    if coverage:
        for split,subset in [('all',dates),('first_half',dates[:21]),('second_half',dates[21:])]:
            folder=out/'diagnostics'/split;folder.mkdir(parents=True);raw.loc[subset].to_csv(folder/'factor.csv');labels.loc[subset].to_csv(folder/'returns.csv')
            result=json.loads(FactorAnalysisTool().execute(factor_csv=str(folder/'factor.csv'),return_csv=str(folder/'returns.csv'),output_dir=str(folder/'analysis'),n_groups=5))
            receipts.append(dict(split=split,result=result));save(out/'factor_receipts.json',receipts);assert result['status']=='ok',result
            summaries[split]=read(folder/'analysis/ic_summary.json')
    gate=coverage and len(summaries)==3 and all(s['ic_mean']>.03 and s['ir']>.5 and s['ic_positive_ratio']>.55 and s['ic_count']>=(24 if key=='all'else 12)for key,s in summaries.items())
    if not(gate and not duplicate):
        r=json.loads(SdmStatusTool().execute(action='disable',artifact_id=registration['artifact']['id'],reason='Frozenstrictreportedtwo-yearcapex failsinput,predictiveordedupgates;noPPE/sign/horizonrescue'));save(out/'sdm_disable.json',r);assert r['status']=='ok'
    save(HERE/'screen_results.json',dict(summaries=summaries,input_coverage_gate=coverage,predictive_gate=bool(gate),duplicate=duplicate,conditional_account_admission=bool(gate and not duplicate),actual_factor_analysis_calls=len(receipts),raw_finite_cells=int(raw.notna().sum().sum()),known_by_decision={str(d.date()):int(raw.loc[d].notna().sum())for d in dates},issuer_month_states=records,known_issuer_months=known,reason_counts=dict(counts),actual_issuer_future_checks=future_checks,actual_raw_future_rows=future_rows,new_accounts=0,new_benches=0,goal_complete=False))
    for path,h in {**hashes,**p['input_hashes'],**extra}.items():assert sha(path)==h,path
    save(out/'completion.json',dict(status='complete',actual_FA=len(receipts),accounts=0,benches=0,owners_sources_unchanged=True))
    print('CAPEX_NATIVE_SCREEN',summaries,'coverage',coverage,'duplicate',duplicate,flush=True)


if __name__=='__main__':main()
