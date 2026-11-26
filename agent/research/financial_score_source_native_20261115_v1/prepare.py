"""Native quarterly fields -> existing Registry ratio -> actual factor_analysis."""
from collections import Counter
from copy import deepcopy
from datetime import datetime,timezone
import json,os
from pathlib import Path
import numpy as np
import pandas as pd
import exchange_calendars as xcals
from backtest.loaders.sec_quarterly_cash import quarterly_cash_records,select_quarterly_cash
from research.reported_shares_inputs_20261105_v1.build import filings
from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool
from common import HERE,ROOT,read,save,sha
def panel(p):return pd.read_csv(p,index_col=0,parse_dates=True,float_precision='round_trip')
def main():
    assert not(HERE/'runtime').exists();p=read(HERE/'protocol.json');frozen=read(HERE/'implementation_freeze.json')
    for group in ['owner_hashes','input_hashes','raw_source_hashes']:
        for name,h in frozen[group].items():assert sha(name)==h,name
    out=HERE/'runtime';out.mkdir();issuerout=out/'issuers';issuerout.mkdir()
    baseline=panel(p['inputs']['baseline']['path']);labels=panel(p['inputs']['labels']['path']);dates=baseline.index;symbols=list(baseline.columns)
    members=read(p['inputs']['issuer_members']['path'])['issuer_members'];cal=xcals.get_calendar('XNYS',start='2020-01-01',end='2027-12-31')
    clocks={str(day.date()):(cal.session_close(day)+pd.Timedelta(minutes=5)).isoformat()for day in dates}
    fields={n:baseline*float('nan')for n in ['cash','assets']};sourcehashes={};reasons=Counter();probes=[];metadataerrors=[];records_count=0
    cutoff=pd.Timestamp(clocks[str(dates[21].date())])
    for number,(cik,codes)in enumerate(sorted(members.items()),1):
        folder=HERE.parent/'broad_universe_source_audit_20261105_v1/sec_raw'/cik;metadata=filings(folder,sourcehashes);path=folder/'companyfacts.json';assert sha(path)==frozen['raw_source_hashes'][str(path)];sourcehashes[str(path)]=sha(path)
        facts=read(path);assert str(facts['cik']).zfill(10)==cik
        try:records=quarterly_cash_records(metadata,facts)
        except(ValueError,TypeError)as e:records=[];metadataerrors.append(dict(cik=cik,error=repr(e)))
        records_count+=len(records);snapshots={day:select_quarterly_cash(records,clock)for day,clock in clocks.items()}
        for day,state in snapshots.items():
            reasons[state.get('reason')or state['status']]+=1
            if state['status']!='AVAILABLE':continue
            for symbol in [s+'.US'for s in codes if s+'.US'in symbols]:
                fields['cash'].at[pd.Timestamp(day),symbol]=float(state['cash_investments']);fields['assets'].at[pd.Timestamp(day),symbol]=float(state['assets'])
        future_ids={m['accessionNumber']for m in metadata if m.get('acceptanceDateTime')and pd.Timestamp(m['acceptanceDateTime']).tzinfo is not None and pd.Timestamp(m['acceptanceDateTime'])>cutoff}
        changed=deepcopy(facts);mutated=0
        from backtest.loaders.sec_cash_productivity import TAGS
        for tag in TAGS:
            for rows in changed.get('facts',{}).get('us-gaap',{}).get(tag,{}).get('units',{}).values():
                for row in rows:
                    if row.get('accn')in future_ids:row['val']=999999999999999;mutated+=1
        if not metadataerrors or metadataerrors[-1]['cik']!=cik:
            a=quarterly_cash_records(metadata,changed);b=quarterly_cash_records([m for m in metadata if m['accessionNumber']not in future_ids],facts)
            assert select_quarterly_cash(records,cutoff)==select_quarterly_cash(a,cutoff)==select_quarterly_cash(b,cutoff)
            probes.append(dict(cik=cik,actual_future_fact_rows_changed=mutated,prefix_exact=True))
        save(issuerout/(cik+'.json'),dict(cik=cik,symbols=codes,records=records,snapshots=snapshots))
        if number%100==0:print('NATIVE_CASH_ISSUERS',number,flush=True)
    for name,h in sourcehashes.items():assert h==frozen['raw_source_hashes'][name],name
    for name,frame in fields.items():frame.to_csv(out/(name+'.csv'))
    save(out/'decision_clocks.json',clocks);save(out/'source_hashes.json',sourcehashes);save(out/'prefix_checks.json',probes)
    registry=Registry();raw=registry.compute(p['factor_id'],{'fund:cash':fields['cash'],'fund:total_assets':fields['assets']}).where(baseline.notna());raw.to_csv(out/'raw.csv');matched=baseline.where(raw.notna());matched.to_csv(out/'matched_baseline.csv');save(out/'registry_metadata.json',registry.get(p['factor_id']).meta)
    save(out/'input_admission.json',dict(issuer_count=len(members),quarterly_original_records=records_count,issuer_decision_states=len(members)*len(dates),reasons=dict(reasons),metadata_errors=metadataerrors,actual_prefix_issuer_checks=len(probes),actual_future_fact_rows_mutated=sum(r['actual_future_fact_rows_changed']for r in probes),core_definitions=len(registry.list(zoo='core')),new_Registry_definitions=0,contemporaneous_market_cap_not_required=True,historical_vintage_certified=False))
    catalog=read(p['inputs']['peer_catalog']['path']);names={r['peer']for group in ['compared','skipped']for r in catalog[group]}
    names.update(str(HERE.parent/n)for n in ['cash_productivity_source_native_20261114_v1/runtime/raw.csv','share_issuance_source_native_20261115_v1/runtime/raw.csv','volume_variability_source_native_20261115_v1/runtime/raw.csv']if(HERE.parent/n).exists())
    bundle=HERE.parent/'qlib_xgboost_source_native_20261113_v1/runtime/features/features.npz';axes=panel(bundle.parent/'baseline.csv');compared=[];skipped=[]
    with np.load(bundle)as archive:
        for name in sorted(names):
            if name.startswith('cached_Alpha158_model_input:'):peer=pd.DataFrame(archive[name.split(':',1)[1]],index=axes.index,columns=axes.columns)
            elif Path(name).is_file():peer=panel(name)
            else:skipped.append(dict(peer=name,reason='cache absent'));continue
            if not peer.index.is_unique:skipped.append(dict(peer=name,reason='duplicate dates'));continue
            peer=peer.reindex(index=dates,columns=symbols);support=(raw.notna()&peer.notna()).sum(axis=1);corr=raw.corrwith(peer,axis=1).where(support>=30).dropna()
            if len(corr)<20:skipped.append(dict(peer=name,reason='fewer20dateswith30stocks'));continue
            compared.append(dict(peer=name,dates=len(corr),mean_abs_pearson=float(corr.abs().mean())))
    compared.sort(key=lambda r:-r['mean_abs_pearson']);duplicate=any(r['mean_abs_pearson']>.99 for r in compared);save(out/'deduplication.json',dict(compared=compared,skipped=skipped,duplicate=duplicate,scope='Supported cached panels,not allRegistry;existingratio reuse not new independent definition'))
    store=out/'sdm';store.mkdir();os.environ.update(VIBE_TRADING_HOME=str(store),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(store/'strategy_store.db'),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(ROOT),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    reg=json.loads(SdmRegisterTool().execute(artifact_type='factor',name=HERE.name+'_existing_cash_ratio_quarterly_source',universe='equity_us',source_url=p['source_url'],source_paper='Palazzo2012viaOpenSourceAPCash;paperfulltextunread',formula_latex=registry.get(p['factor_id']).meta['formula_latex'],theme=['quality'],columns_required=['fund:cash','fund:total_assets'],decay_horizon=21,intended_use=p['hypothesis'],limitations=';'.join(p['source_differences'])));save(out/'sdm_registration.json',reg);assert reg['status']=='ok'
    counts=(raw.notna()&labels.notna()).sum(axis=1);coverage=bool(counts.ge(50).all());summaries={};receipts=[]
    if coverage and not duplicate:
        for policy,values in [('raw',raw),('matched_baseline',matched)]:
            summaries[policy]={}
            for split,ds in [('all',dates),('first_half',dates[:21]),('second_half',dates[21:])]:
                dest=out/'diagnostics'/policy/split;dest.mkdir(parents=True);values.loc[ds].to_csv(dest/'factor.csv');labels.loc[ds].to_csv(dest/'returns.csv')
                r=json.loads(FactorAnalysisTool().execute(factor_csv=str(dest/'factor.csv'),return_csv=str(dest/'returns.csv'),output_dir=str(dest/'analysis'),n_groups=5));receipts.append(dict(policy=policy,split=split,result=r));save(out/'factor_receipts.json',receipts);assert r['status']=='ok',r;summaries[policy][split]=read(dest/'analysis/ic_summary.json')
    gate=coverage and not duplicate and len(summaries.get('raw',{}))==3 and all(s['ic_mean']>.03 and s['ir']>.5 and s['ic_positive_ratio']>.55 and s['ic_count']>=(24 if split=='all'else 12)for split,s in summaries.get('raw',{}).items())
    if not gate:
        r=json.loads(SdmStatusTool().execute(action='disable',artifact_id=reg['artifact']['id'],reason='Frozen quarterlyCashsource adaptation failed predictive/input/dedup gates;no window/direction rescue'));save(out/'sdm_disable.json',r);assert r['status']=='ok'
    save(HERE/'screen_results.json',dict(completed_at=datetime.now(timezone.utc).isoformat(),summaries=summaries,coverage_gate=coverage,predictive_gate=bool(gate),duplicate=duplicate,conditional_account_admission=bool(gate),actual_factor_analysis_calls=len(receipts),finite_factor_cells=int(raw.notna().sum().sum()),minimum_stocks=int(counts.min()),maximum_stocks=int(counts.max()),new_Registry_definitions=0,native_accounts=0,native_benches=0,goal_complete=False,independent_OOS=False))
    for group in ['owner_hashes','input_hashes','raw_source_hashes']:
        for name,h in frozen[group].items():assert sha(name)==h,name
    print('NATIVE_QUARTER_CASH_SCREEN',summaries.get('raw'),'admitted',gate,flush=True)
if __name__=='__main__':main()
