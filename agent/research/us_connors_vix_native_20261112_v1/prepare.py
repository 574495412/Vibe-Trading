"""Native source inputs/Registry/diagnostics; never computes funded returns."""
from copy import deepcopy
import csv
import json
from pathlib import Path
import shutil

import numpy as np
import pandas as pd
import pyarrow.dataset as ds
import yaml

from common import HERE, ROOT, read, save, sha
from backtest.loaders.connors_inputs import connors_daily_inputs, source_ema_rsi2
from backtest.loaders.cboe_vix import cboe_vix_session_inputs
from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool


def main():
    protocol = read(HERE/'protocol.json')
    for path, digest in protocol['inputs'].items(): assert sha(path) == digest, path
    out = HERE/'runtime/inputs_full_history'; out.mkdir(exist_ok=False)
    parent = HERE.parent/'us_trend_factor_native_20261112_v1/runtime/inputs_full_history'
    item = deepcopy(read(parent/'prepared.json')['markets']['US'])
    for path,digest in item['input_hashes'].items(): assert sha(path)==digest,path
    for field,key in [('bridge','bridge_sha256'),('base_config','base_config_sha256'),('budget_path','budget_sha256')]: assert sha(item[field])==item[key]
    grid = pd.read_csv(HERE.parent/'high52_momentum_native_20261106_v1/inputs/US/total_return.csv',index_col=0,parse_dates=True)
    dates, codes = grid.index, grid.columns; assert len(codes)==495
    source = HERE.parent/'broad_price_units_20261105_v1/nominal_price_candidates.parquet'
    raw = ds.dataset(source).to_table(columns=['historical_symbol','date','nominal_candidate_close'],filter=ds.field('historical_symbol').isin([s[:-3] for s in codes])).to_pandas()
    raw['date']=pd.to_datetime(raw.date);raw['value']=pd.to_numeric(raw.nominal_candidate_close)
    nominal=raw.pivot(index='date',columns='historical_symbol',values='value').rename(columns=lambda s:s+'.US').reindex(index=dates,columns=codes).rename_axis(index=None,columns=None)
    events=read(parent/'unit_events.json')
    loaded=connors_daily_inputs(nominal,events['pure_splits'],events['nonordinary'])
    receipt=next(r for r in read(HERE/'source_receipts.json') if Path(r['path']).name=='VIX_History.csv')
    vix=cboe_vix_session_inputs(Path(receipt['path']).read_bytes(),dates,source_sha256=receipt['sha256'])
    assert vix['audit']['known_sessions']==len(dates)
    macro=vix['data']; vrsi,_=source_ema_rsi2(macro[['vix_close']])
    macro['vix_rsi2']=vrsi.iloc[:,0]
    inputs=dict(close=nominal,source_rsi2=loaded['source_rsi2'],source_previous_rsi2=loaded['source_previous_rsi2'])
    registry=Registry(); scores={name:registry.compute(name,inputs) for name in protocol['factor_ids']}
    for key,value in loaded.items(): value.to_csv(out/(key+'.csv'))
    for key,value in scores.items(): value.to_csv(out/(key+'.csv'))
    macro.to_csv(out/'macro_inputs.csv')
    pd.Series(codes).to_csv(out/'source_symbols.csv',index=False,header=['symbol'])
    start=pd.Timestamp('2023-03-31'); end=pd.Timestamp('2026-09-30')
    decisions=dates[(dates>=start)&(dates<end)];executions=dates[dates.get_indexer(decisions)+1]
    item['calendars']['daily']=dict(decisions=[str(d.date()) for d in decisions],executions=[str(d.date()) for d in executions])
    assert str(executions[0].date())=='2023-04-03' and str(executions[-1].date())=='2026-09-30'
    entry=loaded['entry_eligible'] & loaded['above_ma200'].eq(True)
    rsi,prev=loaded['source_rsi2'],loaded['source_previous_rsi2']
    macro_gate=(macro.vix_rsi2>90)&(macro.vix_open>macro.vix_previous_close)
    source_entries=dict(cumulative_rsi=entry&(rsi+prev<35),rsi30_control=entry&(rsi<30),vix_rsi=(entry&(rsi<30)).mul(macro_gate,axis=0).astype(bool))
    entry_counts={k:dict(stock_entry_states=int(f.reindex(decisions).sum().sum()),decisions_with_entries=int(f.reindex(decisions).any(axis=1).sum())) for k,f in source_entries.items()}
    for key,value in source_entries.items():value.to_csv(out/(key+'_entry_conditions.csv'))
    receipts=[]; diagnostic_counts=[]
    price=loaded['price'];blocked=loaded['nonordinary']
    for horizon in (1,5,21):
        sample=decisions[::horizon];target=price.shift(-horizon)/price-1
        # Entire future interval,not only endpoints,needs observed prices and
        # no crossed nonordinary event. Diagnostic labels never enter inputs.
        valid=pd.DataFrame(True,index=dates,columns=codes)
        for lag in range(horizon+1):valid &= price.shift(-lag).notna()
        for lag in range(1,horizon+1):valid &= ~blocked.shift(-lag,fill_value=True)
        target=target.where(valid & loaded['entry_eligible'])
        for split,index in [('all',sample),('first_half',sample[sample<'2025-01-01']),('second_half',sample[sample>='2025-01-01'])]:
            folder=out/'diagnostics'/f'{horizon}_{split}';folder.mkdir(parents=True)
            target.reindex(index).to_csv(folder/'returns.csv')
            for name,value in scores.items():
                selected=value.where(entry).reindex(index).where(target.reindex(index).notna())
                selected.to_csv(folder/(name+'.csv'))
                result=json.loads(FactorAnalysisTool().execute(factor_csv=str(folder/(name+'.csv')),return_csv=str(folder/'returns.csv'),output_dir=str(folder/name),n_groups=5))
                assert result['status']=='ok',result
                receipts.append(dict(horizon=horizon,split=split,factor=name,result=result))
            diagnostic_counts.append(dict(horizon=horizon,split=split,observations=len(index)))
    save(out/'factor_receipts.json',receipts)
    # Future mutations/truncation cannot affect the completed decision prefix.
    cutoff=pd.Timestamp('2024-12-31');short=connors_daily_inputs(nominal.loc[:cutoff],events['pure_splits'],events['nonordinary'])
    changed=nominal.copy();changed.loc[changed.index>cutoff]*=17
    future=connors_daily_inputs(changed,events['pure_splits'],events['nonordinary'])
    for key in ['source_rsi2','source_previous_rsi2','sma200','above_ma200']:
        pd.testing.assert_frame_equal(loaded[key].loc[:cutoff],short[key],check_exact=True)
        pd.testing.assert_frame_equal(loaded[key].loc[:cutoff],future[key].loc[:cutoff],check_exact=True)
    bridge=yaml.safe_load(Path(item['bridge']).read_text());entries=[];overlap=0
    fields={'connors_rsi2':'source_rsi2','connors_previous_rsi2':'source_previous_rsi2','connors_above_ma200':'above_ma200','connors_entry_eligible':'entry_eligible'}
    macro_fields=['vix_rsi2','vix_open','vix_previous_close']
    for old in bridge['sources']:
        new=deepcopy(old);symbol=old['symbol'];dest=out/(symbol+'.csv')
        with open(old['path'],newline='') as a,dest.open('w',newline='') as b:
            reader=csv.DictReader(a);extra=list(fields)+['connors_'+s for s in macro_fields]
            assert not set(extra)&set(reader.fieldnames)
            writer=csv.DictWriter(b,fieldnames=reader.fieldnames+extra);writer.writeheader()
            for row in reader:
                day=pd.Timestamp(row[reader.fieldnames[0]])
                if symbol in codes and day in dates and row['close']:
                    assert abs(float(row['close'])/nominal.at[day,symbol]-1)<1e-10;overlap+=1
                for field,key in fields.items():
                    v=loaded[key].at[day,symbol] if symbol in codes and day in dates else np.nan
                    row[field]=repr(float(v)) if pd.notna(v) else ''
                for key in macro_fields:
                    v=macro.at[day,key] if day in dates else np.nan
                    row['connors_'+key]=repr(float(v)) if pd.notna(v) else ''
                writer.writerow(row)
        with open(old['path'],newline='') as a,dest.open(newline='') as b:
            for before,after in zip(csv.DictReader(a),csv.DictReader(b),strict=True):assert all(after[k]==v for k,v in before.items())
        new['path']=str(dest);new['columns'].update({f:f for f in extra});entries.append(new)
    (out/'data_bridge.yaml').write_text(yaml.safe_dump(dict(sources=entries),sort_keys=False))
    shutil.copyfile(item['base_config'],out/'base_config.json')
    budget=pd.read_csv(item['budget_path'],float_precision='round_trip');budget['full']=1.
    budget.to_csv(out/'budget_schedule.csv',index=False)
    for field,name,key in [('bridge','data_bridge.yaml','bridge_sha256'),('base_config','base_config.json','base_config_sha256'),('budget_path','budget_schedule.csv','budget_sha256')]:
        path=out/name;item[field]=str(path);item[key]=sha(path)
    item['input_hashes']={e['path']:sha(e['path']) for e in entries};item['score_policy']='baseline'
    deps=dict(protocol['inputs'])
    for p in [HERE/'prepare.py',ROOT/'agent/backtest/loaders/connors_inputs.py',ROOT/'agent/src/quantlib/connors_allocation.py',ROOT/'agent/backtest/loaders/cboe_vix.py']:
        deps[str(p)]=sha(p)
    save(out/'prepared.json',dict(cohort='recent',protocol_sha256=sha(HERE/'protocol.json'),source_and_input_hashes=deps,markets={'US':item}))
    shutil.copyfile(HERE/'protocol.json',out/'protocol.json')
    save(HERE/'screen_summary.json',dict(native_diagnostic_calls=len(receipts),diagnostic_counts=diagnostic_counts,entry_condition_counts=entry_counts,macro_gate_days=int(macro_gate.reindex(decisions).sum()),price_overlap_cells=overlap,source_prefix_exact=True,previous_quote_and_score_strings_exact=True,goal_complete=False))
    print('PREPARED_CONNORS',len(receipts),'native diagnostics',entry_counts,flush=True)


if __name__=='__main__':main()
