"""Inspect actual recorded coverage-case paths;no hypothetical account simulation."""
from pathlib import Path
import json
import pandas as pd
from common import HERE,read,save

def main():
    rows=read(HERE/'runtime/accounts_v1/per_account_audits.json');cases={r['cost']:r for r in rows if r['policy']=='coverage'};paths={k:Path(v['run_dir'])/'artifacts' for k,v in cases.items()}
    def panel(k,name):return pd.read_csv(paths[k]/name,index_col=0,parse_dates=True,float_precision='round_trip')
    p={k:panel(k,'positions.csv') for k in paths};t={k:panel(k,'target_positions.csv') for k in paths};e={k:panel(k,'equity.csv') for k in paths}
    difference=(p['standard']-p['stress']).abs();where=difference.gt(1e-8).any(axis=1);first=where[where].index[0];symbols=list(difference.columns[difference.loc[first].gt(1e-8)])
    target_difference=(t['standard']-t['stress']).abs();td=target_difference.gt(1e-10).any(axis=1);first_target=td[td].index[0] if td.any() else None
    positive=e['stress'].equity.gt(e['standard'].equity);first_higher=positive[positive].index[0] if positive.any() else None
    fills={}
    for k,path in paths.items():
        allfills=[json.loads(line) for line in (path/'fills.jsonl').read_text().splitlines()];fills[k]=[f for f in allfills if f['timestamp'].startswith(str(first.date())) and f['symbol'] in symbols]
    quantity_frames={}
    for k,path in paths.items():
        frame=pd.read_json(path/'fills.jsonl',lines=True)
        quantity_frames[k]=frame.groupby(['timestamp','symbol','reason']).signed_quantity.sum()
    quantities=pd.concat(quantity_frames,axis=1).fillna(0).sort_index();diff=quantities.standard.ne(quantities.stress)
    first_quantity=quantities[diff].index[0]
    first_group=quantities.loc[[index for index in quantities.index if index[0]==first_quantity[0] and index[1]==first_quantity[1]]]
    save(HERE/'cost_path_reconciliation.json',dict(policy='coverage',standard_cagr=cases['standard']['calendar_cagr'],stress_cagr=cases['stress']['calendar_cagr'],standard_fees=cases['standard']['fees'],stress_fees=cases['stress']['fees'],standard_fill_count=cases['standard']['fill_count'],stress_fill_count=cases['stress']['fill_count'],first_position_weight_difference=str(first.date()),first_weight_difference_symbols=symbols,first_position_weights={k:{s:float(p[k].at[first,s]) for s in symbols} for k in paths},first_different_target=str(first_target.date()) if first_target is not None else None,first_target_difference_symbols=list(target_difference.columns[target_difference.loc[first_target].gt(1e-10)]) if first_target is not None else [],first_stress_equity_above_standard=str(first_higher.date()) if first_higher is not None else None,first_difference_recorded_fills=fills,first_recorded_fill_quantity_difference=dict(timestamp=str(first_quantity[0]),symbol=first_quantity[1],reason=first_quantity[2],standard=float(quantities.at[first_quantity,'standard']),stress=float(quantities.at[first_quantity,'stress'])),position_csv_unit='Portfolio weights,not share quantities;initial weight differences can be only different fee-adjusted NAV',independent_cash_and_target_audits_passed=all(r['max_target_error']<1e-10 and r['max_cash_error']<1e-5 for r in cases.values()),interpretation='Separate native fee-stress account changes affordable whole-share quantities and actual holdings;later actual-held selection may also diverge. This is not higher costs applied to an identical fill sequence,so net CAGR need not be monotone. Both cases still fail50/25.'))
    print(str(first.date()),symbols,'first_target',first_target,'first_higher',first_higher,flush=True)

if __name__=='__main__':main()
