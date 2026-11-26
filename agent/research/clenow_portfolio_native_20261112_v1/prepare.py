"""Native source features/Registry diagnostics and unchanged-price quote staging."""
from pathlib import Path
from copy import deepcopy
import csv,json
import numpy as np
import pandas as pd
import pyarrow.dataset as ds
import yaml
from common import HERE,ROOT,read,save,sha
from backtest.loaders.clenow_inputs import clenow_completed_inputs,clenow_weekly_calendar
from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool

def panel(p):return pd.read_csv(p,index_col=0,parse_dates=True,float_precision='round_trip')

def main():
    protocol=read(HERE/'protocol.json');assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
    for p,h in {**protocol['inputs'],**read(HERE/'implementation_freeze.json')['source_hashes']}.items():assert sha(p)==h,p
    parent=HERE.parent/'us_risk_budget_price_return_native_20261111_v1';item=deepcopy(read(parent/'runtime/inputs_recent/prepared.json')['markets']['US'])
    for p,h in item['input_hashes'].items():assert sha(p)==h,p
    for k in ['bridge','base_config','budget_path']:assert sha(item[k])==item[{'bridge':'bridge_sha256','base_config':'base_config_sha256','budget_path':'budget_sha256'}[k]]
    close=panel(HERE.parent/'high52_momentum_native_20261106_v1/inputs/US/total_return.csv');codes=close.columns;index=close.index
    source=HERE.parent/'broad_price_units_20261105_v1/nominal_price_candidates.parquet';names=['nominal_candidate_'+k for k in ['open','high','low','close']]
    table=ds.dataset(source).to_table(columns=['historical_symbol','date']+names,filter=ds.field('historical_symbol').isin([s[:-3] for s in codes])).to_pandas();table['date']=pd.to_datetime(table.date)
    ohlc={key:table.pivot(index='date',columns='historical_symbol',values='nominal_candidate_'+key).rename(columns=lambda s:s+'.US').reindex(index=index,columns=codes).rename_axis(columns=None).astype(float) for key in ['open','high','low','close']}
    market=panel(HERE.parent/'source_strategy_rd_20261106_v1/inputs/SPY.US.csv')['close'].reindex(index)
    feature=clenow_completed_inputs(ohlc,close,market);name=protocol['factor_ids'][0];registry=Registry();score=registry.compute(name,feature['panel'])
    weekly=clenow_weekly_calendar(index,'2023-04-03','2026-09-30');dates=pd.DatetimeIndex([p['decision'] for p in weekly]);executions=[p['execution'] for p in weekly]
    assert len(weekly)>175 and all(p['decision']<p['execution'] for p in weekly)
    pivot=pd.Timestamp('2024-12-31');changed_close=close.copy();changed_market=market.copy();changed_ohlc={k:v.copy() for k,v in ohlc.items()}
    changed_close.loc[index>pivot]*=7;changed_market.loc[index>pivot]*=7
    for f in changed_ohlc.values():f.loc[index>pivot]*=7
    changed=clenow_completed_inputs(changed_ohlc,changed_close,changed_market);other=registry.compute(name,changed['panel'])
    pd.testing.assert_frame_equal(score.loc[:pivot],other.loc[:pivot],check_exact=True)
    for key in ['atr20','max_abs_move90','above_ma100']:pd.testing.assert_frame_equal(feature[key].loc[:pivot],changed[key].loc[:pivot],check_exact=True)
    pd.testing.assert_series_equal(feature['entry_allowed'].loc[:pivot],changed['entry_allowed'].loc[:pivot],check_exact=True)
    out=HERE/'runtime/inputs_recent';out.mkdir();score.reindex(dates).to_csv(out/'source_scores.csv');save(out/'weekly_calendar.json',weekly);save(HERE/'registry_metadata.json',{name:registry.get(name).meta})
    for key in ['close','atr20','max_abs_move90','above_ma100']:feature[key].reindex(dates).to_csv(out/(key+'.csv'))
    source_market=pd.DataFrame(dict(entry_allowed=feature['entry_allowed'].reindex(dates),sma10=feature['market_ma10'].reindex(dates),sma200=feature['market_ma200'].reindex(dates)));source_market.to_csv(out/'market_gate.csv')
    labels=feature['close'].shift(-5).div(feature['close']).sub(1).reindex(dates);raw=score.reindex(dates)
    receipts=[]
    for split,subset in [('all',dates),('first_half',dates[:len(dates)//2]),('second_half',dates[len(dates)//2:])]:
        folder=out/'diagnostics'/split;folder.mkdir(parents=True);raw.reindex(subset).where(labels.reindex(subset).notna()).to_csv(folder/'factor.csv');labels.reindex(subset).to_csv(folder/'returns.csv')
        result=json.loads(FactorAnalysisTool().execute(factor_csv=str(folder/'factor.csv'),return_csv=str(folder/'returns.csv'),output_dir=str(folder/'output'),n_groups=5));assert result['status']=='ok',result
        receipts.append(dict(split=split,factor=name,result=result,factor_csv=str(folder/'factor.csv'),return_csv=str(folder/'returns.csv')))
    save(out/'factor_receipts.json',receipts)
    bridge=yaml.safe_load(Path(item['bridge']).read_text());entries=[];newfields=['score_monthly_full_control','decision_weekly','score_weekly_source','feature_close_weekly','atr20_weekly','above_ma100_weekly','max_move90_weekly','market_entry_weekly']
    for old in bridge['sources']:
        entry=deepcopy(old);symbol=old['symbol'];path=out/(symbol+'.csv')
        with open(old['path'],newline='') as source,path.open('w',newline='') as target:
            reader=csv.DictReader(source);writer=csv.DictWriter(target,fieldnames=reader.fieldnames+newfields);writer.writeheader()
            for row in reader:
                day=pd.Timestamp(row[reader.fieldnames[0]]);row.update({k:'' for k in newfields});row['score_monthly_full_control']=row['score_monthly_baseline'];row['decision_weekly']='1' if day in dates else '0'
                if day in dates and symbol in codes:
                    for field,value in [('score_weekly_source',score.at[day,symbol]),('feature_close_weekly',feature['close'].at[day,symbol]),('atr20_weekly',feature['atr20'].at[day,symbol]),('above_ma100_weekly',feature['above_ma100'].at[day,symbol]),('max_move90_weekly',feature['max_abs_move90'].at[day,symbol]),('market_entry_weekly',feature['entry_allowed'].at[day])]:
                        row[field]=repr(float(value)) if pd.notna(value) else ''
                writer.writerow(row)
        with open(old['path'],newline='') as a,path.open(newline='') as b:
            for before,after in zip(csv.DictReader(a),csv.DictReader(b),strict=True):assert all(after[k]==v for k,v in before.items())
        entry['path']=str(path);entry['columns'].update({f:f for f in newfields});entries.append(entry)
    target_bridge=out/'data_bridge.yaml';target_bridge.write_text(yaml.safe_dump(dict(sources=entries),sort_keys=False));(out/'base_config.json').write_bytes(Path(item['base_config']).read_bytes())
    budget=pd.read_csv(item['budget_path'],float_precision='round_trip');budget['baseline']=budget.adaptive;budget['full_control']=1.;budget.to_csv(out/'budget_schedule.csv',index=False)
    item['calendars']['weekly']=dict(decisions=[str(d.date()) for d in dates],executions=executions)
    item.update(bridge=str(target_bridge),bridge_sha256=sha(target_bridge),base_config=str(out/'base_config.json'),base_config_sha256=sha(out/'base_config.json'),budget_path=str(out/'budget_schedule.csv'),budget_sha256=sha(out/'budget_schedule.csv'),input_hashes={e['path']:sha(e['path']) for e in entries},score_policy='baseline',prior_run=read(parent/'results.json')['primary']['run_dir'])
    verify=dict(weekly_decisions=len(weekly),market_gate_off_decisions=int(source_market.entry_allowed.eq(False).sum()),market_gate_unknown_decisions=int(source_market.entry_allowed.isna().sum()),future_OHLC_and_market_prefix_invariant=True,original_quote_strings_preserved=True,old_monthly_baseline_preserved=True,source_order_state_is_native_actual_open=True,source_prices_and_OHLC_units_conditional=True,prior_factor_rejection_unchanged=True)
    save(out/'timing_verification.json',verify);deps={**protocol['inputs'],**read(HERE/'implementation_freeze.json')['source_hashes']};deps.update({str(p):sha(p) for p in [Path(__file__),out/'weekly_calendar.json',out/'source_scores.csv',out/'market_gate.csv',out/'timing_verification.json',out/'budget_schedule.csv']})
    (out/'protocol.json').write_bytes((HERE/'protocol.json').read_bytes());save(out/'prepared.json',dict(cohort='recent',protocol_sha256=sha(HERE/'protocol.json'),source_and_input_hashes=deps,markets={'US':item}))
    save(HERE/'screen_summary.json',dict(calls=3,diagnostic_results=[dict(split=r['split'],factor=r['factor'],**r['result']) for r in receipts],input_verification=verify,new_factor_discovery=False,prior_factor_rejection_unchanged=True,goal_complete=False))
    print('PREPARED_WEEKLY_PORTFOLIO',len(weekly),'decisions;3native diagnostics',flush=True)

if __name__=='__main__':main()
