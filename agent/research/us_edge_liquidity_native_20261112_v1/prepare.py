"""Native EDGE/Registry diagnostics and exact-string quote staging only."""
from copy import deepcopy
from pathlib import Path
import csv
import importlib.util
import json
import numpy as np
import pandas as pd
import pyarrow.dataset as ds
import yaml
from common import HERE,ROOT,read,save,sha
from backtest.loaders.edge_spread_inputs import rolling_edge_spread
from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool

def panel(path):return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')

def main():
    protocol=read(HERE/'protocol.json')
    assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
    for p,h in protocol['inputs'].items():assert sha(p)==h,p
    parent=HERE.parent/'us_risk_budget_price_return_native_20261111_v1'
    original=read(parent/'runtime/inputs_recent/prepared.json');item=deepcopy(original['markets']['US'])
    for p,h in item['input_hashes'].items():assert sha(p)==h,p
    assert sha(item['bridge'])==item['bridge_sha256'] and sha(item['base_config'])==item['base_config_sha256']
    source_close=HERE.parent/'high52_momentum_native_20261106_v1/inputs/US/total_return.csv'
    close=panel(source_close);dates=pd.DatetimeIndex(item['calendars']['monthly']['decisions']);codes=close.columns
    assert len(codes)==495 and len(dates)==42
    source_nominal=HERE.parent/'broad_price_units_20261105_v1/nominal_price_candidates.parquet'
    columns=['historical_symbol','date']+['nominal_candidate_'+n for n in ['open','high','low','close']]
    table=ds.dataset(source_nominal).to_table(columns=columns,filter=ds.field('historical_symbol').isin([s[:-3] for s in codes])).to_pandas()
    table['date']=pd.to_datetime(table['date'])
    nominal={n:table.pivot(index='date',columns='historical_symbol',values='nominal_candidate_'+n).rename(columns=lambda s:s+'.US').reindex(index=close.index,columns=codes).rename_axis(columns=None).astype(float) for n in ['open','high','low','close']}
    bridge=yaml.safe_load(Path(item['bridge']).read_text());baseline=pd.DataFrame(np.nan,index=dates,columns=codes)
    for entry in bridge['sources']:
        if entry['symbol'] in codes:baseline[entry['symbol']]=panel(entry['path'])['score_monthly_baseline'].reindex(dates)
    events=read(item['base_config'])['us_corporate_actions'];mask=pd.DataFrame(False,index=close.index,columns=codes)
    for e in events:
        if e['kind']!='cash_dividend' and e['symbol'] in codes and pd.Timestamp(e['date']) in mask.index:mask.at[pd.Timestamp(e['date']),e['symbol']]=True
    registry=Registry();metadata={name:registry.get(name).meta for name in protocol['factor_ids']};save(HERE/'registry_metadata.json',metadata)
    owners=[ROOT/'agent/backtest/loaders/edge_spread_inputs.py',ROOT/'agent/src/quantlib/vendor_bidask/edge.py',ROOT/'agent/src/quantlib/vendor_bidask/LICENSE',ROOT/'agent/src/quantlib/vendor_bidask/NOTICE',ROOT/'agent/tests/test_edge_spread_inputs.py',ROOT/'agent/tests/factors/test_core_registry.py',HERE/'prepare.py',HERE/'tests.log']
    owners += [Path(importlib.util.find_spec(registry.get(name).module_path).origin) for name in protocol['factor_ids']]
    save(HERE/'implementation_freeze.json',dict(before_real_factor_calculation=True,protocol_sha256=sha(HERE/'protocol.json'),sources={str(p):sha(p) for p in owners}))
    out=HERE/'runtime/inputs_recent';out.mkdir(parents=True,exist_ok=False)
    scores={'baseline':baseline};raw={};coverage={};pivot=pd.Timestamp('2024-12-31')
    for window,name in zip([21,63],protocol['factor_ids']):
        value=rolling_edge_spread(nominal,dates,window=window,event_mask=mask)
        estimates=value['spread'];raw[name]=registry.compute(name,dict(close=nominal['close'].reindex(dates),**{f'estimated_edge_spread_{window}':estimates})).where(baseline.notna())
        # Refit only the actual historical prefix with future OHLC changed.
        changed={n:f.copy() for n,f in nominal.items()}
        for frame in changed.values():frame.loc[frame.index>pivot]*=11
        perturb=rolling_edge_spread(changed,dates[dates<=pivot],window=window,event_mask=mask)['spread']
        pd.testing.assert_frame_equal(estimates.loc[:pivot],perturb,check_exact=True)
        rank=baseline.rank(axis=1,pct=True);liquidity=raw[name].rank(axis=1,pct=True)
        scores['edge'+str(window)]=(.75*rank+.25*liquidity).where(liquidity.notna(),rank).where(baseline.notna())
        assert scores['edge'+str(window)].notna().equals(baseline.notna())
        estimates.to_csv(out/f'edge_spread_{window}.csv');raw[name].to_csv(out/(name+'.csv'));coverage[str(window)]=value['coverage']
    for name,frame in scores.items():frame.to_csv(out/(name+'.csv'))
    save(out/'coverage.json',dict(windows=coverage,past_estimates_invariant_to_future_ohlc=True,baseline_eligibility_exact_preserved=True,new_market_requests=0,new_dividend_requests=0))
    source_labels=HERE.parent/'equity_residual_volatility_native_20261111_v1/runtime/inputs_v4/US/diagnostics/all/returns.csv';labels=panel(source_labels)
    assert labels.index.equals(dates) and labels.columns.equals(codes)
    receipts=[]
    for split,subset in [('all',dates),('first_half',dates[:21]),('second_half',dates[21:])]:
        folder=out/'diagnostics'/split;folder.mkdir(parents=True);y=labels.reindex(subset);y.to_csv(folder/'returns.csv')
        for name,frame in {**raw,**scores}.items():
            factor=folder/(name+'.csv');frame.reindex(subset).where(y.notna()).to_csv(factor)
            result=json.loads(FactorAnalysisTool().execute(factor_csv=str(factor),return_csv=str(folder/'returns.csv'),output_dir=str(folder/name),n_groups=5))
            assert result['status']=='ok',result
            receipts.append(dict(split=split,factor=name,result=result,factor_csv=str(factor),return_csv=str(folder/'returns.csv')))
    save(out/'factor_receipts.json',receipts)
    budget=pd.read_csv(item['budget_path'],float_precision='round_trip')
    for name in scores:budget[name]=budget['adaptive']
    budget.to_csv(out/'budget_schedule.csv',index=False)
    entries=[]
    for old in bridge['sources']:
        entry=deepcopy(old);symbol=old['symbol'];path=out/(symbol+'.csv')
        with open(old['path'],newline='') as source,path.open('w',newline='') as target:
            reader=csv.DictReader(source);fields=reader.fieldnames+['score_monthly_edge21','score_monthly_edge63'];writer=csv.DictWriter(target,fieldnames=fields);writer.writeheader()
            for row in reader:
                date=pd.Timestamp(row[reader.fieldnames[0]])
                for name in ['edge21','edge63']:
                    value=scores[name].at[date,symbol] if date in dates and symbol in codes else np.nan
                    row['score_monthly_'+name]=repr(float(value)) if pd.notna(value) else ''
                writer.writerow(row)
        # Every pre-existing string field, including actual execution OHLC,
        # is copied verbatim. Existing score_monthly_baseline is retained.
        with open(old['path'],newline='') as a,path.open(newline='') as b:
            for before,after in zip(csv.DictReader(a),csv.DictReader(b),strict=True):assert all(after[k]==v for k,v in before.items())
        entry['path']=str(path);entry['columns'].update(score_monthly_edge21='score_monthly_edge21',score_monthly_edge63='score_monthly_edge63');entries.append(entry)
    target_bridge=out/'data_bridge.yaml';target_bridge.write_text(yaml.safe_dump(dict(sources=entries),sort_keys=False))
    (out/'base_config.json').write_bytes(Path(item['base_config']).read_bytes())
    item.update(bridge=str(target_bridge),bridge_sha256=sha(target_bridge),base_config=str(out/'base_config.json'),base_config_sha256=sha(out/'base_config.json'),
        input_hashes={e['path']:sha(e['path']) for e in entries},budget_path=str(out/'budget_schedule.csv'),budget_sha256=sha(out/'budget_schedule.csv'),score_policy='baseline',
        prior_run=read(parent/'results.json')['primary']['run_dir'])
    deps=dict(protocol['inputs']);deps.update({str(p):sha(p) for p in owners+[source_close,source_labels,HERE/'implementation_freeze.json']})
    (out/'protocol.json').write_bytes((HERE/'protocol.json').read_bytes())
    save(out/'prepared.json',dict(cohort='recent',protocol_sha256=sha(HERE/'protocol.json'),source_and_input_hashes=deps,markets={'US':item}))
    save(HERE/'screen_summary.json',dict(calls=len(receipts),native_input_prices_preserved=True,diagnostic_results=[dict(split=r['split'],factor=r['factor'],**r['result']) for r in receipts],
        note='Gross conditional label diagnostics,not funded returns. All frozen accounts are economic falsification;predictive rejection prevents research promotion.',goal_complete=False,production_eligible=False))
    print('PREPARED',len(receipts),'native diagnostics; original quote strings preserved',flush=True)

if __name__=='__main__':main()
