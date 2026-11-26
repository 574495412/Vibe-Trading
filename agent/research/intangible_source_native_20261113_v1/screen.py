"""Native annualR&D/proxy admission,Registry and actual factor_analysis;no NAV."""
from collections import Counter
from datetime import datetime,timezone
from decimal import Decimal
from pathlib import Path
import json
import os
import shutil
import numpy as np
import pandas as pd
import yaml
from common import HERE,ROOT,read,save,sha,payload_sha
from backtest.loaders.annual_filing_inputs import index_annual_rnd_facts,admit_annual_rnd
from backtest.loaders.industry_peer_inputs import admit_reported_market_proxy
from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool


def panel(path):return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')


def main():
    protocol=read(HERE/'protocol.json');assert not (HERE/'evidence_manifest.json').exists()
    assert shutil.disk_usage(HERE).free>=protocol['storage']['minimum_free_bytes']
    out=HERE/'runtime';out.mkdir(exist_ok=False);(out/'snapshots').mkdir()
    paths={k:ROOT/v for k,v in protocol['inputs'].items()}
    baseline=panel(paths['baseline']);labels=panel(paths['labels'])
    assert baseline.shape==(42,495) and labels.index.equals(baseline.index) and labels.columns.equals(baseline.columns)
    dates,codes=baseline.index,baseline.columns
    prep=read(paths['parent_prepared'])['markets']['US'];clocks=read(paths['snapshot_clocks'])
    members=read(paths['issuer_plan'])['issuer_members'];proxy_rows=read(paths['reported_proxy'])
    deps={str(p):sha(p) for p in paths.values() if p.is_file()}
    for r in read(HERE/'source_receipts.json'):assert sha(r['path'])==r['sha256'];deps[r['path']]=r['sha256']
    meta=read(HERE/'source_metadata.json');assert sha(meta['source'])==meta['sha256'];deps[meta['source']]=meta['sha256']
    nominal=pd.DataFrame(np.nan,index=dates,columns=codes)
    for source in yaml.safe_load(Path(prep['bridge']).read_text())['sources']:
        if source['symbol'] in codes:
            nominal[source['symbol']]=panel(source['path']).close.reindex(dates)
            deps[source['path']]=sha(source['path'])
    deps[prep['bridge']]=sha(prep['bridge'])
    previous_peers=HERE.parent/'pca_residual_source_native_20261113_v1/runtime/deduplication.json'
    peer_catalog=read(previous_peers);peer_names=sorted({r['peer'] for group in ['compared','skipped'] for r in peer_catalog[group]})
    actual_peers=[p for p in peer_names if not p.startswith('cached_Alpha158_model_input:')]
    virtual_peers=[p for p in peer_names if p.startswith('cached_Alpha158_model_input:')]
    for p in actual_peers:deps[p]=sha(p)
    feature_root=HERE.parent/'qlib_xgboost_source_native_20261113_v1/runtime/features'
    for p in [feature_root/'features.npz',feature_root/'baseline.csv',previous_peers]:deps[str(p)]=sha(p)
    owners=[ROOT/p for p in ['agent/backtest/loaders/annual_filing_inputs.py','agent/backtest/loaders/industry_peer_inputs.py',
        'agent/src/factors/zoo/core/annual_rd_market_proxy.py','agent/src/factors/registry.py','agent/src/factors/factor_analysis_core.py',
        'agent/src/tools/factor_analysis_tool.py','agent/tests/test_annual_rd_market_proxy.py','agent/tests/factors/test_core_registry.py']]
    owners+=list(HERE.glob('*.py'))+[HERE/'protocol.json',HERE/'source_metadata.json',HERE/'source_receipts.json']
    frozen={str(p):sha(p) for p in owners}
    for p in owners:
        dest=HERE/'owner_sources'/p.relative_to(ROOT);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,dest)
    save(HERE/'implementation_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),owner_hashes=frozen,
        initial_inputs=deps,financial_outcomes_observed=False))
    rd_panel=nominal*np.nan;cap_panel=nominal*np.nan;records=known=0
    reasons=Counter();rd_counts=Counter();proxy_counts=Counter();future=[]
    for n,(cik,names) in enumerate(sorted(members.items()),1):
        symbols=[name+'.US' for name in names if name+'.US' in codes]
        if not symbols:continue
        file=paths['financial_source_root']/(cik+'.json');source=read(file);deps[str(file)]=sha(file)
        for p,digest in source['sources'].items():assert sha(p)==digest,p;deps[p]=digest
        fact_paths=[p for p in source['sources'] if p.endswith('/companyfacts.json')]
        assert len(fact_paths)==1
        facts=read(fact_paths[0]);index=index_annual_rnd_facts(facts)
        proofs={};states=[]
        for day in dates:
            label=str(day.date());asof=clocks[label]['asof'];state=source['states'].get(label,{})
            annual=source['annual_records'].get(state.get('accession')) if state.get('status')=='DISCLOSURE_CHECKED_NOT_SECURITY_ADMITTED' else None
            admitted=admit_annual_rnd(annual,index,asof=asof)
            proof=payload_sha(admitted);proofs[proof]=admitted;rd_counts[admitted['reason']]+=1
            row=proxy_rows.get(label,{}).get(cik)
            for symbol in symbols:
                cap=admit_reported_market_proxy(row,symbol=symbol[:-3],asof=asof,source_date=label,nominal_quote=nominal.at[day,symbol])
                proxy_counts[cap['reason']]+=1;records+=1
                if admitted['status']=='KNOWN_REPORTED_RND':rd_panel.at[day,symbol]=float(admitted['value'])
                if cap['status']=='KNOWN_REPORTED_MARKET_PROXY':cap_panel.at[day,symbol]=float(cap['value'])
                valid=admitted['status']=='KNOWN_REPORTED_RND' and cap['status']=='KNOWN_REPORTED_MARKET_PROXY'
                reason='known_rd_and_proxy' if valid else 'unknown_rd_or_proxy'
                known+=valid;reasons[reason]+=1
                states.append(dict(decision=label,symbol=symbol,selected_state=state,rd_proof_sha256=proof,
                    market_proxy_source_sha256=payload_sha(row),market_proxy=cap,nominal_close=None if pd.isna(nominal.at[day,symbol]) else str(nominal.at[day,symbol])))
        pivot=str(dates[21].date());state=source['states'].get(pivot,{})
        annual=source['annual_records'].get(state.get('accession')) if state.get('status')=='DISCLOSURE_CHECKED_NOT_SECURITY_ADMITTED' else None
        asof=clocks[pivot]['asof'];original=admit_annual_rnd(annual,index,asof=asof)
        truncated={k:[r for r in rows if r.get('filed','9999')<=pivot] for k,rows in index.items()}
        changed={k:[dict(r,val=999999999999999) if r.get('filed','9999')>pivot else r for r in rows] for k,rows in index.items()}
        assert admit_annual_rnd(annual,truncated,asof=asof)==original
        assert admit_annual_rnd(annual,changed,asof=asof)==original
        future.append(dict(cik=cik,future_source_rows_removed_or_changed=sum(r.get('filed','9999')>pivot for rows in index.values() for r in rows),exact=True))
        save(out/'snapshots'/(cik+'.json'),dict(cik=cik,states=states,rd_proofs=proofs))
        if n%100==0:print('RD_ISSUERS',n,flush=True)
        assert shutil.disk_usage(HERE).free>=protocol['storage']['minimum_free_bytes']
    rd_panel.to_csv(out/'annual_rd.csv');cap_panel.to_csv(out/'reported_market_proxy.csv');nominal.to_csv(out/'nominal_decision_close.csv')
    registry=Registry();raw=registry.compute(protocol['factor_id'],{'fund:annual_rd':rd_panel,'fund:reported_market_proxy':cap_panel}).where(baseline.notna())
    raw.to_csv(out/'raw_rd_market_proxy.csv');save(HERE/'registry_metadata.json',registry.get(protocol['factor_id']).meta)
    save(out/'source_dependencies.json',deps)
    counts={str(d.date()):int(raw.loc[d].notna().sum()) for d in dates}
    save(HERE/'input_verification.json',dict(issuer_security_months=records,known_joint_input_cells=known,eligible_finite_factor_cells=int(raw.notna().sum().sum()),
        known_by_decision=counts,rd_reasons=dict(rd_counts),proxy_reasons=dict(proxy_counts),actual_future_source_checks=future,
        exact_current_market_equity_certified=False,new_data_requests=0))
    if min(counts.values())<50:
        save(HERE/'screen_results.json',dict(stage='input_coverage_rejected',actual_factor_analysis_calls=0,accounts=0,benches=0,monthly_gate=False))
        save(out/'completion.json',dict(status='complete_input_rejection',factor_analysis_calls=0));return
    compared=[];skipped=[]
    def peers():
        for p in actual_peers:yield p,panel(p)
        axes=panel(feature_root/'baseline.csv')
        with np.load(feature_root/'features.npz') as features:
            for name in virtual_peers:yield name,pd.DataFrame(features[name.split(':',1)[1]],index=axes.index,columns=axes.columns)
        # Direct old cashflow valuation fields have the same proxy denominator.
        for key in ['OCFY','FCFY']:
            frame=raw*np.nan
            for cik,names in members.items():
                for name in names:
                    symbol=name+'.US'
                    if symbol not in codes:continue
                    for day in dates:
                        value=proxy_rows.get(str(day.date()),{}).get(cik,{}).get('values',{}).get(key)
                        if value is not None:frame.at[day,symbol]=float(value)
            yield 'existing_reported_share_'+key,frame.where(baseline.notna())
    for name,frame in peers():
        if not frame.index.is_unique:skipped.append(dict(peer=name,reason='duplicate_index'));continue
        frame=frame.reindex(index=dates,columns=codes).apply(pd.to_numeric,errors='coerce')
        common=(raw.notna()&frame.notna()).sum(axis=1)
        corr=raw.corrwith(frame,axis=1,method='pearson').where(common>=30).dropna()
        if len(corr)<20:skipped.append(dict(peer=name,reason='fewer_than20dates_with30matchedstocks'));continue
        compared.append(dict(peer=name,dates=len(corr),mean_abs_pearson=float(corr.abs().mean())))
    compared.sort(key=lambda x:-x['mean_abs_pearson']);duplicate=any(r['mean_abs_pearson']>.99 for r in compared)
    save(out/'deduplication.json',dict(compared=compared,skipped=skipped,duplicate=duplicate,before_accounts=True,scope='cached input/peer panels andoldcashflowvaluation;not allRegistry'))
    store=out/'sdm';store.mkdir()
    os.environ.update(VIBE_TRADING_HOME=str(store),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(store/'strategy_store.db'),
        VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.strategy_store._shared import get_store
    assert get_store().db_path.resolve()==(store/'strategy_store.db').resolve()
    meta=registry.get(protocol['factor_id']).meta
    registration=json.loads(SdmRegisterTool().execute(artifact_type='factor',name=protocol['factor_id']+'_'+HERE.name,universe='equity_us',
        source_url=protocol['source'],source_paper='Chan Lakonishok Sougiannis2001;OpenSourceAP RD input adaptation',formula_latex=meta['formula_latex'],
        theme=meta['theme'],columns_required=meta['columns_required'],developer='Local Vibe research',model_version=HERE.name,
        intended_use='Conditional historical research',limitations=';'.join(protocol['source_differences'])))
    save(out/'sdm_registration.json',registration);assert registration['status']=='ok'
    summaries={};receipts=[]
    for name,subset in [('all',dates),('first_half',dates[:21]),('second_half',dates[21:])]:
        dest=out/'diagnostics'/name;dest.mkdir(parents=True)
        raw.loc[subset].to_csv(dest/'factor.csv');labels.loc[subset].to_csv(dest/'returns.csv')
        result=json.loads(FactorAnalysisTool().execute(factor_csv=str(dest/'factor.csv'),return_csv=str(dest/'returns.csv'),output_dir=str(dest/'analysis'),n_groups=5))
        receipts.append(dict(split=name,result=result));save(out/'factor_receipts.json',receipts);assert result['status']=='ok'
        summaries[name]=read(dest/'analysis/ic_summary.json')
    gate=all(s['ic_mean']>.03 and s['ir']>.5 and s['ic_positive_ratio']>.55 and s['ic_count']>=(24 if n=='all' else 12) for n,s in summaries.items())
    save(HERE/'screen_results.json',dict(stage='predictive_complete',summaries=summaries,monthly_gate=gate,duplicate=duplicate,
        conditional_account_admission=gate and not duplicate,actual_factor_analysis_calls=3,accounts=0,benches=0,goal_complete=False))
    disabled=json.loads(SdmStatusTool().execute(action='disable',artifact_id=registration['artifact']['id'],reason='Frozen research diagnostic;no strategy/promotion admission'))
    save(out/'sdm_disable.json',disabled);assert disabled['status']=='ok'
    assert all(sha(p)==d for p,d in {**deps,**frozen}.items()),'Input/owner drift'
    save(out/'completion.json',dict(status='complete',factor_analysis_calls=3,accounts=0,benches=0))
    print('RD_SCREEN_DONE',summaries,'gate',gate,'duplicate',duplicate,flush=True)


if __name__=='__main__':main()
