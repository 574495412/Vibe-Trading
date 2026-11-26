"""Native DEI admission/lag inputs/Registry/factor_analysis, not account math."""
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
import copy,os

import exchange_calendars as xcals
import numpy as np
import pandas as pd

from backtest.loaders.sec_share_issuance import index_dei_share_facts,select_reported_dei_shares,share_issuance_endpoints
from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool
from research.reported_shares_inputs_20261105_v1.build import filings
from common import HERE,ROOT,PARENT,read,save,sha


def panel(p):return pd.read_csv(p,index_col=0,parse_dates=True,float_precision='round_trip')


def main():
    assert not(HERE/'runtime').exists()
    p=read(HERE/'protocol.json');frozen=read(HERE/'implementation_freeze.json')
    for group in ['owner_hashes','input_hashes']:
        for name,digest in frozen[group].items():assert sha(name)==digest,name
    for group in ['raw_companyfacts_and_filings','old_snapshots']:
        for name,digest in p['source_inputs'][group].items():assert sha(name)==digest,name
    out=HERE/'runtime';out.mkdir()
    baseline,labels=[panel(p['inputs'][k]['path'])for k in ['baseline','labels']]
    assert baseline.shape==(42,495)and labels.index.equals(baseline.index)and labels.columns.equals(baseline.columns)
    oldshares=panel(p['inputs']['issuer_shares_csv']['path']);months=oldshares.index
    assert len(months)==81
    cal=xcals.get_calendar('XNYS',start='2019-01-01',end='2027-12-31')
    originals={};native={};events={};sources={};reasons=Counter();comparison=Counter();ticker_by_cik={}
    selected_checks=0
    for name in sorted(p['source_inputs']['old_snapshots']):
        path=Path(name);cik=path.stem;old=read(path);symbol=old['symbol']+'.US';ticker_by_cik[cik]=symbol
        if symbol not in baseline.columns:continue
        folder=HERE.parent/'broad_universe_source_audit_20261105_v1/sec_raw'/cik
        fs=filings(folder,sources);factpath=folder/'companyfacts.json';index=index_dei_share_facts(read(factpath));sources[str(factpath)]=sha(factpath)
        originals[symbol]=old['snapshots'];events[symbol]=old['unit_events'];native[symbol]={}
        for day in months:
            label=str(day.date());clock=cal.session_close(day)+pd.Timedelta(minutes=5)
            record=select_reported_dei_shares(fs,index,asof=clock.isoformat());native[symbol][label]=record
            reasons[record['reason'] or 'admitted']+=1;selected_checks+=1
            previous=old['snapshots'][label]
            if record['status']=='AVAILABLE_REPORTED_SHARES':
                assert previous['status']=='AVAILABLE_REPORTED_SHARES',('New selector relaxed unknown',symbol,label)
                for key in ['accession','form','report_date','filed_date','observation_date','value','unit','tag']:
                    assert record[key]==previous[key],(symbol,label,key)
                assert pd.Timestamp(record['available_at'])==pd.Timestamp(previous['available_at'])
                comparison['native_known_matches_old_value_and_identity']+=1
            elif previous['status']=='AVAILABLE_REPORTED_SHARES':comparison['new_strict_filing_binding_unknown']+=1
            else:comparison['both_unknown']+=1
    for name,digest in sources.items():assert p['source_inputs']['raw_companyfacts_and_filings'].get(name)==digest,name
    save(out/'native_snapshots.json',native);save(out/'ticker_by_cik.json',ticker_by_cik)
    inputs=share_issuance_endpoints(native,events,months=months,symbols=list(baseline.columns))
    inputs['older'].to_csv(out/'older.csv');inputs['newer'].to_csv(out/'newer.csv');save(out/'endpoint_ledger.json',inputs['ledger'])
    save(out/'input_admission.json',dict(native_monthly_source_selections=selected_checks,native_selected_symbols=len(native),
        original_target_symbols=495,source_missing_or_multiple_class_symbols=sorted(set(baseline.columns)-set(native)),
        source_reasons=dict(reasons),old_snapshot_comparison=dict(comparison),
        endpoint_reasons=dict(Counter(r['reason'] or 'admitted'for r in inputs['ledger'])),
        new_issuer_or_financial_GETs=0,historical_vintage_certified=False,CRSP_equivalence=False))
    # Real source records are changed/truncated after a fixed middle cutoff;
    # the primary native endpoint calculation is rerun,not asserted by design.
    cutoff=pd.Timestamp('2024-12-31');changed=copy.deepcopy(native);mutated=0
    for states in changed.values():
        for day,record in states.items():
            if pd.Timestamp(day)>cutoff and record['status']=='AVAILABLE_REPORTED_SHARES':record['value']='999999999999';mutated+=1
    future=share_issuance_endpoints(changed,events,months=months,symbols=list(baseline.columns))
    short=months[months<=cutoff]
    prefix=share_issuance_endpoints({s:{d:r for d,r in v.items()if pd.Timestamp(d)<=cutoff}for s,v in native.items()},
        {s:[e for e in es if e['session']<=str(cutoff.date())]for s,es in events.items()},months=short,symbols=list(baseline.columns))
    for field in ['older','newer']:
        pd.testing.assert_frame_equal(inputs[field].loc[:cutoff],future[field].loc[:cutoff],check_exact=True)
        pd.testing.assert_frame_equal(inputs[field].loc[:cutoff],prefix[field],check_exact=True)
    save(out/'native_prefix_checks.json',dict(mutated_future_snapshots=mutated,prefix_cells_checked=int(prefix['older'].size*2),
        actual_future_perturbation_exact=True,actual_truncation_exact=True,cutoff=str(cutoff.date())))
    registry=Registry();meta=registry.get(p['factor_id']).meta;save(out/'registry_metadata.json',meta)
    raw=registry.compute(p['factor_id'],{'fund:share_issue_older':inputs['older'].reindex(baseline.index),
        'fund:share_issue_newer':inputs['newer'].reindex(baseline.index)}).where(baseline.notna())
    raw.to_csv(out/'raw.csv');matched=baseline.where(raw.notna());matched.to_csv(out/'matched_baseline.csv')
    oldnpy=panel(p['inputs']['old_NPY']['path']).rename(columns=ticker_by_cik)
    catalog=read(p['inputs']['peer_catalog']['path']);names=sorted({r['peer']for group in ['compared','skipped']for r in catalog[group]})
    compared=[];skipped=[];bundle=HERE.parent/'qlib_xgboost_source_native_20261113_v1/runtime/features/features.npz';axes=panel(bundle.parent/'baseline.csv')
    def compare(name,frame):
        if not frame.index.is_unique:skipped.append(dict(peer=name,reason='duplicate_dates'));return
        frame=frame.reindex(index=raw.index,columns=raw.columns);n=(frame.notna()&raw.notna()).sum(axis=1)
        c=raw.corrwith(frame,axis=1,method='pearson').where(n>=30).dropna()
        if len(c)<20:skipped.append(dict(peer=name,reason='fewer20dateswith30stocks'));return
        compared.append(dict(peer=name,dates=len(c),mean_abs_Pearson=float(c.abs().mean())))
    compare('old_NPY24m_explicit_CIK_to_single_ticker_mapping',oldnpy)
    with np.load(bundle)as archive:
        for name in names:
            if name.startswith('cached_Alpha158_model_input:'):frame=pd.DataFrame(archive[name.split(':',1)[1]],index=axes.index,columns=axes.columns)
            elif Path(name).is_file():frame=panel(name)
            else:skipped.append(dict(peer=name,reason='missing_cache'));continue
            compare(name,frame)
    compared.sort(key=lambda r:-r['mean_abs_Pearson']);duplicate=any(r['mean_abs_Pearson']>.99 for r in compared)
    save(out/'deduplication.json',dict(compared=compared,skipped=skipped,duplicate=duplicate,all_Registry_coverage=False))
    store=out/'sdm';store.mkdir();os.environ.update(VIBE_TRADING_HOME=str(store),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(store/'strategy_store.db'),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.strategy_store._shared import get_store
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    import json
    assert get_store().db_path.resolve()==(store/'strategy_store.db').resolve()
    reg=json.loads(SdmRegisterTool().execute(artifact_type='factor',name=p['factor_id']+'_'+HERE.name,universe='equity_us',source_url=p['source_url'],
        source_paper='PinnedOpenSourceAPShareIss1Y/PontiffWoodgate2008;fullpaperunread;localSECadaptation',formula_latex=meta['formula_latex'],
        columns_required=meta['columns_required'],theme=meta['theme'],decay_horizon=21,intended_use=p['source_definition'],limitations=';'.join(p['deviations'])))
    save(out/'sdm_registration.json',reg);assert reg['status']=='ok'and reg['artifact']['decay_horizon']==21
    summaries={};receipts=[];counts=(raw.notna()&labels.notna()).sum(axis=1);coverage=bool(counts.ge(50).all())
    if coverage and not duplicate:
        for policy,frame in [('raw',raw),('matched_baseline',matched)]:
            summaries[policy]={}
            for split,dates in [('all',raw.index),('first_half',raw.index[:21]),('second_half',raw.index[21:])]:
                folder=out/'diagnostics'/policy/split;folder.mkdir(parents=True);frame.loc[dates].to_csv(folder/'factor.csv');labels.loc[dates].to_csv(folder/'returns.csv')
                receipt=json.loads(FactorAnalysisTool().execute(factor_csv=str(folder/'factor.csv'),return_csv=str(folder/'returns.csv'),output_dir=str(folder/'analysis'),n_groups=5))
                receipts.append(dict(policy=policy,split=split,result=receipt));save(out/'factor_receipts.json',receipts);assert receipt['status']=='ok',receipt
                summaries[policy][split]=read(folder/'analysis/ic_summary.json')
    gate=coverage and not duplicate and len(summaries.get('raw',{}))==3 and all(s['ic_mean']>.03 and s['ir']>.5 and s['ic_positive_ratio']>.55
        and s['ic_count']>=(24 if key=='all'else 12)for key,s in summaries.get('raw',{}).items())
    if not gate:
        receipt=json.loads(SdmStatusTool().execute(action='disable',artifact_id=reg['artifact']['id'],reason='Frozen source6/18month share-issuance adaptation failed input/predictive/dedup gate;no sign/lag rescue'))
        save(out/'sdm_disable.json',receipt);assert receipt['status']=='ok'
    for group in ['owner_hashes','input_hashes']:
        for name,digest in frozen[group].items():assert sha(name)==digest,name
    save(HERE/'screen_results.json',dict(completed_at=datetime.now(timezone.utc).isoformat(),summaries=summaries,
        coverage_gate=coverage,predictive_gate=bool(gate),duplicate=duplicate,conditional_account_admission=bool(gate),
        actual_factor_analysis_calls=len(receipts),minimum_stocks=int(counts.min()),maximum_stocks=int(counts.max()),
        finite_factor_cells=int(raw.notna().sum().sum()),native_accounts=0,native_benches=0,goal_complete=False,independent_OOS=False))
    print('NATIVE_SHARE_ISSUANCE_SCREEN',summaries.get('raw'),'admitted',gate,flush=True)


if __name__=='__main__':main()
