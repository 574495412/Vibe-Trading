"""Native financial/proxy admission,Registry and actual factor analysis."""
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
import hashlib,json,os,shutil
import numpy as np
import pandas as pd
from common import HERE,ROOT,read,save,sha
from backtest.loaders.sec_cash_productivity import index_cash_productivity_facts,admit_annual_cash_productivity
from backtest.loaders.industry_peer_inputs import admit_reported_market_proxy
from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool

def panel(p):return pd.read_csv(p,index_col=0,parse_dates=True,float_precision='round_trip')
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,allow_nan=False).encode()).hexdigest()

def main():
    assert not(HERE/'runtime').exists()
    p=read(HERE/'protocol.json');deps=read(HERE/'input_dependencies.json')
    for path,h in deps.items():assert sha(path)==h,path
    test=read(HERE/'test_receipt.json');assert test['passed']==54 and sha(HERE/'tests_final.log')==test['log_sha256']
    for path,h in test['source_hashes'].items():assert sha(path)==h,path
    owners=[ROOT/x for x in ['agent/backtest/loaders/sec_cash_productivity.py','agent/backtest/loaders/sec_cash_productivity.md','agent/backtest/loaders/industry_peer_inputs.py','agent/backtest/loaders/annual_filing_inputs.py','agent/src/factors/zoo/core/cash_productivity_market_proxy.py','agent/src/factors/registry.py','agent/src/factors/factor_analysis_core.py','agent/src/tools/factor_analysis_tool.py','agent/tests/test_sec_cash_productivity.py','agent/tests/test_annual_rd_market_proxy.py','agent/tests/factors/test_core_registry.py','agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md']]
    owners+=list(HERE.glob('*.py'))+[HERE/n for n in ['protocol.json','source_metadata.json','source_receipts.json','native_document_receipts.json','test_receipt.json','tests_final.log','references/LICENSE']]
    frozen={str(path):sha(path)for path in owners}
    save(HERE/'implementation_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),owner_hashes=frozen,input_hashes=deps,new_scores_or_local_economic_outcomes_seen=False))
    for path in owners:
        dest=HERE/'owner_sources'/path.relative_to(ROOT);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,dest)
    out=HERE/'runtime/analysis';out.mkdir(parents=True);(out/'snapshots').mkdir()
    baseline=panel(p['inputs']['baseline']);labels=panel(p['inputs']['labels']);dates,codes=baseline.index,baseline.columns
    assert baseline.shape==(42,495)and dates.equals(labels.index)and codes.equals(labels.columns)
    nominal=panel(p['inputs']['nominal']);assert nominal.index.equals(dates)and nominal.columns.equals(codes)
    proxy=read(p['inputs']['reported_proxy']);clocks=read(p['inputs']['snapshot_clocks']);members=read(p['inputs']['issuer_plan'])['issuer_members']
    fields={name:baseline*np.nan for name in ['assets','cash','cap']};reasons=Counter();proxy_reasons=Counter();records=future_checks=future_rows=0
    for number,(cik,names)in enumerate(sorted(members.items()),1):
        symbols=[name+'.US'for name in names if name+'.US'in codes]
        if not symbols:continue
        source=read(Path(p['inputs']['financial_source_root'])/(cik+'.json'))
        facts=read(next(f for f in source['sources']if f.endswith('/companyfacts.json')));index=index_cash_productivity_facts(facts)
        proofs={};rows=[]
        for day in dates:
            label=str(day.date());state=source['states'].get(label,{})
            annual=source['annual_records'].get(state.get('accession'))if state.get('status')=='DISCLOSURE_CHECKED_NOT_SECURITY_ADMITTED'else None
            value=admit_annual_cash_productivity(annual,index,asof=clocks[label]['asof']);h=digest(value);proofs[h]=value;reasons[value['reason']]+=1
            for symbol in symbols:
                cap=admit_reported_market_proxy(proxy.get(label,{}).get(cik),symbol=symbol[:-3],asof=clocks[label]['asof'],source_date=label,nominal_quote=nominal.at[day,symbol]);proxy_reasons[cap['reason']]+=1;records+=1
                if value['status']=='KNOWN_REPORTED_CASH_PRODUCTIVITY_INPUTS':
                    fields['assets'].at[day,symbol]=float(value['assets_value']);fields['cash'].at[day,symbol]=float(value['cash_investments_value'])
                if cap['status']=='KNOWN_REPORTED_MARKET_PROXY':fields['cap'].at[day,symbol]=float(cap['value'])
                rows.append(dict(decision=label,symbol=symbol,selected_state=state,proof_sha256=h,market_proxy=cap))
        cutoff=str(dates[21].date());state=source['states'].get(cutoff,{})
        annual=source['annual_records'].get(state.get('accession'))if state.get('status')=='DISCLOSURE_CHECKED_NOT_SECURITY_ADMITTED'else None
        original=admit_annual_cash_productivity(annual,index,asof=clocks[cutoff]['asof'])
        nfuture=sum(r.get('filed','9999')>cutoff for rr in index.values()for r in rr);future_rows+=nfuture
        truncated={k:[r for r in rr if r.get('filed','9999')<=cutoff]for k,rr in index.items()}
        changed={k:[dict(r,val=999999999999999)if r.get('filed','9999')>cutoff else r for r in rr]for k,rr in index.items()}
        assert admit_annual_cash_productivity(annual,truncated,asof=clocks[cutoff]['asof'])==original
        assert admit_annual_cash_productivity(annual,changed,asof=clocks[cutoff]['asof'])==original;future_checks+=1
        save(out/'snapshots'/(cik+'.json'),dict(states=rows,proofs=proofs,raw_future_rows=nfuture))
        if shutil.disk_usage(HERE).free<p['storage']['minimum_free_bytes']:raise RuntimeError('Preserve evidence;need1GiB free')
        if number%100==0:
            if sum(f.stat().st_size for f in HERE.rglob('*')if f.is_file())>p['storage']['maximum_study_bytes']:raise RuntimeError('Study256MiB bound;preserve partial evidence')
            print('CASH_NATIVE_ISSUERS',number,flush=True)
    for name,frame in fields.items():frame.to_csv(out/(name+'.csv'))
    registry=Registry();mapping=dict(zip(['fund:annual_total_assets','fund:annual_cash_shortterm_investments','fund:reported_market_proxy'],fields.values(),strict=True))
    raw=registry.compute(p['factor_id'],mapping).where(baseline.notna());raw.to_csv(out/'raw.csv');labels.to_csv(out/'labels.csv')
    save(HERE/'registry_metadata.json',registry.get(p['factor_id']).meta)
    for end in [dates[10],dates[21],dates[34]]:
        changed={k:f.copy()for k,f in mapping.items()}
        for f in changed.values():f.loc[f.index>end]*=17
        a=registry.compute(p['factor_id'],changed).where(baseline.notna()).loc[:end]
        b=registry.compute(p['factor_id'],{k:f.loc[:end]for k,f in mapping.items()}).where(baseline.loc[:end].notna())
        pd.testing.assert_frame_equal(raw.loc[:end],a,check_exact=True);pd.testing.assert_frame_equal(a,b,check_exact=True)
    save(HERE/'input_verification.json',dict(stock_month_states=records,cash_reasons=dict(reasons),proxy_reasons=dict(proxy_reasons),raw_finite_cells=int(raw.notna().sum().sum()),known_by_decision={str(d.date()):int(raw.loc[d].notna().sum())for d in dates},actual_raw_future_checks=future_checks,actual_raw_future_rows=future_rows,registry_prefixes=3,exact_contemporaneous_market_equity_certified=False,new_data_requests=0))
    # Predictive and dedup stages continue through the owning native tool.
    finish(p,fields,raw,labels,dates,codes,registry,out)
    for path,h in {**deps,**frozen,**read(out/'additional_input_hashes.json')}.items():assert sha(path)==h,path
    save(out/'completion.json',dict(status='complete',new_accounts=0,new_benches=0,owners_inputs_unchanged=True))

def finish(p,fields,raw,labels,dates,codes,registry,out):
    catalog=read(p['inputs']['peer_catalog']);names=sorted({r['peer']for k in ['compared','skipped']for r in catalog[k]})
    virtual=[n for n in names if n.startswith('cached_Alpha158_model_input:')]
    real=[n for n in names if n not in virtual and Path(n).is_file()]
    skipped=[dict(peer=n,reason='previous_derived_peer_not_recomputed')for n in names if n not in virtual and n not in real]
    real=sorted(set(real+[str(HERE.parent/'capex_growth_source_native_20261114_v1/runtime/analysis/raw.csv'),str(HERE.parent/'intangible_source_native_20261113_v1/runtime/raw_rd_market_proxy.csv')]))
    bundle=HERE.parent/'qlib_xgboost_source_native_20261113_v1/runtime/features/features.npz';axes_path=bundle.parent/'baseline.csv'
    extra={path:sha(path)for path in real+[str(bundle),str(axes_path)]};compared=[]
    def peers():
        for path in real:yield path,panel(path)
        axes=panel(axes_path)
        with np.load(bundle)as archive:
            for name in virtual:yield name,pd.DataFrame(archive[name.split(':',1)[1]],index=axes.index,columns=axes.columns)
    for name,frame in peers():
        if not frame.index.is_unique:skipped.append(dict(peer=name,reason='duplicate_index'));continue
        frame=frame.reindex(index=dates,columns=codes).apply(pd.to_numeric,errors='coerce');common=(raw.notna()&frame.notna()).sum(axis=1)
        corr=raw.corrwith(frame,axis=1,method='pearson').where(common>=30).dropna()
        if len(corr)<20:skipped.append(dict(peer=name,reason='fewer_than20dates_with30matchedstocks'));continue
        compared.append(dict(peer=name,dates=len(corr),mean_abs_pearson=float(corr.abs().mean())))
    compared.sort(key=lambda r:-r['mean_abs_pearson']);duplicate=any(r['mean_abs_pearson']>.99 for r in compared)
    save(out/'deduplication.json',dict(compared=compared,skipped=skipped,duplicate=duplicate,scope='Available scoped cached peers,not allRegistry'));save(out/'additional_input_hashes.json',extra)
    store=out/'sdm';store.mkdir();os.environ.update(VIBE_TRADING_HOME=str(store),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(store/'strategy_store.db'),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.strategy_store._shared import get_store
    assert get_store().db_path.resolve()==(store/'strategy_store.db').resolve()
    meta=registry.get(p['factor_id']).meta
    registration=json.loads(SdmRegisterTool().execute(artifact_type='factor',name=p['factor_id']+'_'+HERE.name,universe='equity_us',source_url=p['source'],source_paper='ChandrashekarRao2009viaOpenSourceAP;fullpaperunread',formula_latex=meta['formula_latex'],theme=meta['theme'],columns_required=meta['columns_required'],intended_use='Cashproductivitystrictreportedmarketproxyresearch',limitations=';'.join(p['source_differences']),developer='LocalVibeResearch',model_version=HERE.name))
    save(out/'sdm_registration.json',registration);assert registration['status']=='ok'
    coverage=bool(raw.notna().sum(axis=1).ge(50).all());receipts=[];summaries={}
    if coverage:
        for split,subset in [('all',dates),('first_half',dates[:21]),('second_half',dates[21:])]:
            folder=out/'diagnostics'/split;folder.mkdir(parents=True);raw.loc[subset].to_csv(folder/'factor.csv');labels.loc[subset].to_csv(folder/'returns.csv')
            result=json.loads(FactorAnalysisTool().execute(factor_csv=str(folder/'factor.csv'),return_csv=str(folder/'returns.csv'),output_dir=str(folder/'analysis'),n_groups=5))
            receipts.append(dict(split=split,result=result));save(out/'factor_receipts.json',receipts);assert result['status']=='ok';summaries[split]=read(folder/'analysis/ic_summary.json')
    gate=coverage and len(summaries)==3 and all(s['ic_mean']>.03 and s['ir']>.5 and s['ic_positive_ratio']>.55 and s['ic_count']>=(24 if k=='all'else 12)for k,s in summaries.items())
    if not(gate and not duplicate):
        disabled=json.loads(SdmStatusTool().execute(action='disable',artifact_id=registration['artifact']['id'],reason='FrozenCashProdstrictproxy failsinput,predictiveordedupgate;no sign,field,pricebindingorwindowrescue'));save(out/'sdm_disable.json',disabled);assert disabled['status']=='ok'
    save(HERE/'screen_results.json',dict(summaries=summaries,input_coverage_gate=coverage,predictive_gate=bool(gate),duplicate=duplicate,conditional_account_admission=bool(gate and not duplicate),actual_factor_analysis_calls=len(receipts),new_accounts=0,new_benches=0,goal_complete=False))
    print('CASH_NATIVE_SCREEN',summaries,'coverage',coverage,'duplicate',duplicate,flush=True)

if __name__=='__main__':main()
