"""Original-release macro state, Registry features and native diagnostics only."""
from copy import deepcopy
from pathlib import Path
import csv
import json
import numpy as np
import pandas as pd
import yaml
from common import HERE,ROOT,read,save,sha
from backtest.loaders.bls_releases import parse_bls_release,macro_release_snapshots
from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool

def panel(path):return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')

def main():
    protocol=read(HERE/'protocol.json');assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
    for p,h in protocol['inputs'].items():assert sha(p)==h,p
    captured=read(HERE/'capture_progress.json');assert captured['source_capture_complete'] and captured['successful']==captured['expected']==112
    sources={r['url']:r for r in captured['receipts'] if r['status']==200};assert len(sources)==112
    source_hashes={r['path']:r['sha256'] for r in sources.values()}
    rows=[]
    for receipt in sources.values():
        assert sha(receipt['path'])==receipt['sha256']
        rows.extend(parse_bls_release(Path(receipt['path']).read_text(),receipt['kind'],receipt['url'],receipt['sha256'],latency_hours=protocol['macro_state_parameters']['availability_latency_hours']))
    releases=pd.DataFrame(rows);assert len(releases)==168 and not releases.duplicated(['series_id','reference_period']).any()
    parent=HERE.parent/'us_risk_budget_price_return_native_20261111_v1';original=read(parent/'runtime/inputs_recent/prepared.json');item=deepcopy(original['markets']['US'])
    for p,h in item['input_hashes'].items():assert sha(p)==h,p
    assert sha(item['bridge'])==item['bridge_sha256'] and sha(item['base_config'])==item['base_config_sha256']
    dates=pd.DatetimeIndex(item['calendars']['monthly']['decisions']);rules=protocol['macro_state_parameters']
    args=dict(series_ids=['CORE_CPI_YOY','UNRATE'],lag_months=rules['lag_months'],max_reference_age_days=rules['max_reference_age_days'])
    snapshots=macro_release_snapshots(releases,dates,**args)
    pivot=dates[21];cutoff=snapshots.loc[snapshots.decision.eq(pivot),'decision_close'].iloc[0]
    changed=releases.copy();changed.loc[pd.to_datetime(changed.available_at,utc=True)>cutoff,'value']*=-7
    verified=macro_release_snapshots(changed,dates[dates<=pivot],**args)
    expected=snapshots.loc[snapshots.decision<=pivot].reset_index(drop=True)
    pd.testing.assert_frame_equal(expected,verified,check_exact=True)
    truncated=macro_release_snapshots(releases.loc[pd.to_datetime(releases.available_at,utc=True)<=cutoff],dates[dates<=pivot],**args)
    pd.testing.assert_frame_equal(expected,truncated,check_exact=True)
    status=snapshots.pivot(index='decision',columns='series_id',values='status');delta=snapshots.pivot(index='decision',columns='series_id',values='delta')
    inflation=status.CORE_CPI_YOY.eq('known')&delta.CORE_CPI_YOY.gt(rules['rising_threshold_pp'])
    joint=inflation&status.UNRATE.eq('known')&delta.UNRATE.gt(rules['rising_threshold_pp'])
    out=HERE/'runtime/inputs_recent';out.mkdir(parents=True,exist_ok=False);releases.to_csv(out/'original_release_values.csv',index=False);snapshots.to_csv(out/'macro_snapshots.csv',index=False)
    pd.DataFrame(dict(inflation_rising=inflation,joint_rising=joint)).to_csv(out/'macro_states.csv')
    close_path=HERE.parent/'high52_momentum_native_20261106_v1/inputs/US/total_return.csv';close=panel(close_path);codes=close.columns
    bridge=yaml.safe_load(Path(item['bridge']).read_text());baseline=pd.DataFrame(np.nan,index=dates,columns=codes)
    for entry in bridge['sources']:
        if entry['symbol'] in codes:baseline[entry['symbol']]=panel(entry['path'])['score_monthly_baseline'].reindex(dates)
    registry=Registry();name=protocol['factor_ids'][0];save(HERE/'registry_metadata.json',{name:registry.get(name).meta})
    lowvol=registry.compute(name,dict(close=close)).reindex(dates).where(baseline.notna())
    changed_close=close.copy();changed_close.loc[changed_close.index>pivot]*=9
    other=registry.compute(name,dict(close=changed_close)).reindex(dates).where(baseline.notna())
    pd.testing.assert_frame_equal(lowvol.loc[:pivot],other.loc[:pivot],check_exact=True)
    base_rank=baseline.rank(axis=1,pct=True);risk_rank=lowvol.rank(axis=1,pct=True)
    static=(rules['baseline_style_weight']*base_rank+rules['lowvol_style_weight']*risk_rank).where(risk_rank.notna(),base_rank).where(baseline.notna())
    style=baseline.copy();style.loc[joint]=static.loc[joint]
    assert style.notna().equals(baseline.notna()) and static.notna().equals(baseline.notna())
    scores=dict(baseline=baseline,inflation_cap=baseline,stagflation_cap=baseline,stagflation_style=style,lowvol_static=static)
    for key,frame in scores.items():frame.to_csv(out/(key+'.csv'))
    lowvol.to_csv(out/(name+'.csv'))
    budget=pd.read_csv(item['budget_path'],float_precision='round_trip')
    for key in scores:budget[key]=budget['adaptive']
    budget['inflation_cap']=np.where(inflation,np.minimum(budget.adaptive,rules['exposure_cap']),budget.adaptive)
    budget['stagflation_cap']=np.where(joint,np.minimum(budget.adaptive,rules['exposure_cap']),budget.adaptive)
    budget.to_csv(out/'budget_schedule.csv',index=False)
    save(out/'timing_verification.json',dict(source_releases=112,macro_observations=168,decisions=len(dates),inflation_rising_decisions=int(inflation.sum()),joint_rising_decisions=int(joint.sum()),
        unknown_core_decisions=int(status.CORE_CPI_YOY.ne('known').sum()),unknown_labor_decisions=int(status.UNRATE.ne('known').sum()),unknown_rows=snapshots.loc[snapshots.status.ne('known'),['decision','series_id','status','reference_period']].astype(str).to_dict('records'),
        future_values_perturbed_prefix_invariant=True,truncated_source_history_prefix_invariant=True,future_prices_perturbed_past_lowvol_invariant=True,stock_eligibility_unchanged=True,
        publication_clock_from_original_embargo=True,cpi_narrative_and_annual_table_crosschecked=True,source_feed_vintage_certified=False))
    labels_path=HERE.parent/'equity_residual_volatility_native_20261111_v1/runtime/inputs_v4/US/diagnostics/all/returns.csv';labels=panel(labels_path);receipts=[]
    assert labels.index.equals(dates) and labels.columns.equals(codes)
    for split,subset in [('all',dates),('first_half',dates[:21]),('second_half',dates[21:])]:
        folder=out/'diagnostics'/split;folder.mkdir(parents=True);y=labels.reindex(subset);y.to_csv(folder/'returns.csv')
        for key,frame in {name:lowvol,'baseline':baseline,'stagflation_style':style,'lowvol_static':static}.items():
            factor=folder/(key+'.csv');frame.reindex(subset).where(y.notna()).to_csv(factor)
            result=json.loads(FactorAnalysisTool().execute(factor_csv=str(factor),return_csv=str(folder/'returns.csv'),output_dir=str(folder/key),n_groups=5))
            assert result['status']=='ok',result;receipts.append(dict(split=split,factor=key,result=result,factor_csv=str(factor),return_csv=str(folder/'returns.csv')))
    save(out/'factor_receipts.json',receipts)
    entries=[]
    additions=['inflation_cap','stagflation_cap','stagflation_style','lowvol_static']
    for old in bridge['sources']:
        entry=deepcopy(old);symbol=old['symbol'];path=out/(symbol+'.csv')
        with open(old['path'],newline='') as source,path.open('w',newline='') as target:
            reader=csv.DictReader(source);writer=csv.DictWriter(target,fieldnames=reader.fieldnames+['score_monthly_'+k for k in additions]);writer.writeheader()
            for row in reader:
                date=pd.Timestamp(row[reader.fieldnames[0]])
                for key in additions:
                    if key in ['inflation_cap','stagflation_cap']:row['score_monthly_'+key]=row['score_monthly_baseline']
                    else:
                        value=scores[key].at[date,symbol] if date in dates and symbol in codes else np.nan
                        row['score_monthly_'+key]=repr(float(value)) if pd.notna(value) else ''
                writer.writerow(row)
        with open(old['path'],newline='') as a,path.open(newline='') as b:
            for before,after in zip(csv.DictReader(a),csv.DictReader(b),strict=True):assert all(after[k]==v for k,v in before.items())
        entry['path']=str(path);entry['columns'].update({f'score_monthly_{k}':f'score_monthly_{k}' for k in additions});entries.append(entry)
    target_bridge=out/'data_bridge.yaml';target_bridge.write_text(yaml.safe_dump(dict(sources=entries),sort_keys=False));(out/'base_config.json').write_bytes(Path(item['base_config']).read_bytes())
    item.update(bridge=str(target_bridge),bridge_sha256=sha(target_bridge),base_config=str(out/'base_config.json'),base_config_sha256=sha(out/'base_config.json'),input_hashes={e['path']:sha(e['path']) for e in entries},
        budget_path=str(out/'budget_schedule.csv'),budget_sha256=sha(out/'budget_schedule.csv'),score_policy='baseline',prior_run=read(parent/'results.json')['primary']['run_dir'])
    deps={**protocol['inputs'],**source_hashes};deps.update({str(p):sha(p) for p in [Path(__file__),HERE/'capture_progress.json',labels_path,out/'original_release_values.csv',out/'macro_snapshots.csv',out/'macro_states.csv',out/'budget_schedule.csv',out/'timing_verification.json']})
    (out/'protocol.json').write_bytes((HERE/'protocol.json').read_bytes());save(out/'prepared.json',dict(cohort='recent',protocol_sha256=sha(HERE/'protocol.json'),source_and_input_hashes=deps,markets={'US':item}))
    save(HERE/'screen_summary.json',dict(calls=len(receipts),diagnostic_results=[dict(split=r['split'],factor=r['factor'],**r['result']) for r in receipts],macro_state_cross_sectional_ic='INAPPLICABLE',new_factor_discovery_claim=False,goal_complete=False))
    print('PREPARED_BLS',int(inflation.sum()),'inflation',int(joint.sum()),'joint-rising decisions;',len(receipts),'native diagnostics',flush=True)

if __name__=='__main__':main()
