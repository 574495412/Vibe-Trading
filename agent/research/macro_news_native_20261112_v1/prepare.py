"""Official macro-event input preparation and native diagnostic calls only."""
from copy import deepcopy
from pathlib import Path
import csv
import numpy as np
import pandas as pd
import yaml
from common import HERE,ROOT,read,save,sha
from backtest.loaders.historical_events import score_historical_events
from src.quantlib.eventstudy import event_study

def main():
    protocol=read(HERE/'protocol.json');assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
    for p,h in protocol['inputs'].items():assert sha(p)==h,p
    parent=HERE.parent/'us_risk_budget_price_return_native_20261111_v1';original=read(parent/'runtime/inputs_recent/prepared.json');item=deepcopy(original['markets']['US'])
    for p,h in item['input_hashes'].items():assert sha(p)==h,p
    assert sha(item['bridge'])==item['bridge_sha256'] and sha(item['base_config'])==item['base_config_sha256']
    facts=pd.read_csv(HERE/'runtime/fed_rate_facts.csv');facts=facts.sort_values('published_at');event_rows=[]
    for previous,current in zip(facts.to_dict('records'),facts.to_dict('records')[1:]):
        published=pd.Timestamp(current['published_at']);available=published+pd.Timedelta(hours=protocol['event_parameters']['availability_latency_hours'])
        change=current['upper']-previous['upper'];score=float(np.clip(-change/.25,-1,1))
        event_rows.append(dict(event_id='FOMC:'+str(published.date()),version_id='official_archive_v1',published_at=published.isoformat(),available_at=available.isoformat(),
            symbol='*',event_type='macro_policy',score=score,source_url=current['url'],content_sha256=current['sha256'],target_upper=current['upper'],target_change_pp=change))
    events=pd.DataFrame(event_rows);assert len(events)==30
    out=HERE/'runtime/inputs_recent';out.mkdir(parents=True,exist_ok=False);events.to_csv(out/'events.csv',index=False)
    coverage=pd.DataFrame([dict(symbol='*',start_at='2023-01-01T00:00:00Z',end_at='2026-09-30T23:59:59Z')]);coverage.to_csv(out/'coverage.csv',index=False)
    dates=pd.DatetimeIndex(item['calendars']['monthly']['decisions']);params={k:protocol['event_parameters'][k] for k in ['decay_lambda','min_score_threshold','lookback_days']}
    scored=score_historical_events(events,dates,coverage=coverage,**params)
    assert scored.coverage_complete.all() and scored.score.notna().all()
    scored.to_csv(out/'macro_scores.csv')
    pivot=dates[21];cutoff=scored.at[pivot,'decision_close'];changed=events.copy();future=pd.to_datetime(changed.available_at,utc=True)>cutoff
    changed.loc[future,'score']*=-1
    audited=score_historical_events(changed,dates[dates<=pivot],coverage=coverage,**params)
    pd.testing.assert_frame_equal(scored.loc[:pivot],audited,check_exact=True)
    schedule=pd.read_csv(item['budget_path'],float_precision='round_trip');schedule['baseline']=schedule['adaptive']
    gate=scored.score.lt(protocol['event_parameters']['negative_gate_threshold']).to_numpy()
    schedule['fomc']=np.where(gate,np.minimum(schedule.adaptive,protocol['event_parameters']['exposure_cap']),schedule.adaptive)
    assert schedule.fomc.between(.5,1).all() and (schedule.fomc<=schedule.adaptive).all()
    schedule.to_csv(out/'budget_schedule.csv',index=False)
    save(out/'timing_verification.json',dict(event_count=30,decision_count=len(dates),covered_decisions=int(scored.coverage_complete.sum()),risk_cap_decisions=int(gate.sum()),
        future_policy_scores_perturbed_prefix_invariant=True,actual_exchange_closes_used=True,first_seen_feed_certified=False,stock_scores_changed=False))
    spy_path=HERE.parent/'source_strategy_rd_20261106_v1/inputs/SPY.US.csv'
    spy=pd.read_csv(spy_path,index_col=0,parse_dates=True,float_precision='round_trip').close.loc[:'2026-09-30'];returns=spy.pct_change(fill_method=None)
    diagnostics=[]
    for direction in ['hike','hold','cut']:
        group=events.loc[events.target_change_pp.gt(0) if direction=='hike' else events.target_change_pp.lt(0) if direction=='cut' else events.target_change_pp.eq(0)]
        event_dates=[('SPY.US',pd.Timestamp(pd.Timestamp(t).date())) for t in group.available_at]
        result=event_study(returns.to_frame('SPY.US'),returns,event_dates,event_window=(1,5),estimation_window=120,estimation_gap=10,model='mean_adjusted')
        folder=out/'eventstudy'/direction;folder.mkdir(parents=True);result.aar.to_csv(folder/'aar.csv');result.caar.to_csv(folder/'caar.csv')
        scalar=lambda x:float(x) if np.isfinite(x) else None
        diagnostics.append(dict(direction=direction,input_events=len(event_dates),measured=len(result.events),dropped=[(s,str(d),reason) for s,d,reason in result.dropped],
            caar_total=scalar(result.caar_total),bmp_z=scalar(result.bmp_z),bmp_p_value=scalar(result.bmp_p_value),t_statistic=scalar(result.t_statistic),t_p_value=scalar(result.t_p_value),
            model='mean_adjusted',event_window=[1,5],native_owner='src.quantlib.eventstudy',note='Post-release SPY return relative to prior mean,not trading profit or495independent stock observations'))
    save(out/'eventstudy_receipts.json',diagnostics);save(out/'factor_receipts.json',[])
    bridge=yaml.safe_load(Path(item['bridge']).read_text());entries=[]
    for old in bridge['sources']:
        entry=deepcopy(old);path=out/(old['symbol']+'.csv')
        with open(old['path'],newline='') as source,path.open('w',newline='') as target:
            reader=csv.DictReader(source);writer=csv.DictWriter(target,fieldnames=reader.fieldnames+['score_monthly_fomc']);writer.writeheader()
            for row in reader:
                row['score_monthly_fomc']=row['score_monthly_baseline'];writer.writerow(row)
        with open(old['path'],newline='') as a,path.open(newline='') as b:
            for before,after in zip(csv.DictReader(a),csv.DictReader(b),strict=True):assert all(after[k]==v for k,v in before.items())
        entry['path']=str(path);entry['columns']['score_monthly_fomc']='score_monthly_fomc';entries.append(entry)
    target_bridge=out/'data_bridge.yaml';target_bridge.write_text(yaml.safe_dump(dict(sources=entries),sort_keys=False));(out/'base_config.json').write_bytes(Path(item['base_config']).read_bytes())
    item.update(bridge=str(target_bridge),bridge_sha256=sha(target_bridge),base_config=str(out/'base_config.json'),base_config_sha256=sha(out/'base_config.json'),
        input_hashes={e['path']:sha(e['path']) for e in entries},budget_path=str(out/'budget_schedule.csv'),budget_sha256=sha(out/'budget_schedule.csv'),score_policy='baseline',prior_run=read(parent/'results.json')['primary']['run_dir'])
    deps=dict(protocol['inputs']);deps.update({str(p):sha(p) for p in [Path(__file__),spy_path,out/'events.csv',out/'coverage.csv',out/'macro_scores.csv',out/'eventstudy_receipts.json']})
    for receipt in read(HERE/'fed_source_receipts.json'):deps[receipt['path']]=receipt['sha256']
    (out/'protocol.json').write_bytes((HERE/'protocol.json').read_bytes());save(out/'prepared.json',dict(cohort='recent',protocol_sha256=sha(HERE/'protocol.json'),source_and_input_hashes=deps,markets={'US':item}))
    save(HERE/'screen_summary.json',dict(eventstudy=diagnostics,cross_sectional_factor_analysis='INAPPLICABLE_TO_COMMON_MACRO_SIGNAL',stock_scores_and_execution_quote_strings_unchanged=True,first_seen_feed_certified=False,goal_complete=False))
    print('PREPARED_MACRO',len(events),'events',int(gate.sum()),'risk-cap decisions',flush=True)

if __name__=='__main__':main()
