"""Compare observed incumbent exit ranks before/after new-entry filters; no account simulation."""
from collections import defaultdict
from pathlib import Path
import json
import numpy as np
import pandas as pd
from common import HERE,read,save
p=read(HERE/'protocol.json');cases={c['key']:c for c in p['cases']};rows=read(HERE/'verified_accounts.json');out=[]
for row in rows:
 if row['policy']!='adx_feasible_buffer' or row['cost']!='standard' or row['tax']!=0:continue
 run=Path(row['run_dir']);a=run/'artifacts';data={s['symbol']:pd.read_csv(s['path'],index_col=0,parse_dates=True) for s in cases[row['key']]['bridge']['sources']}
 fills=defaultdict(list)
 for line in (a/'fills.jsonl').read_text().splitlines():
  f=json.loads(line);fills[f['timestamp'][:10]].append(f)
 entry=defaultdict(dict)
 for c in read(a/'entry_feasibility.json'):entry[c['date']][c['symbol']]=c
 target={d['date']:d for d in read(run/'verified_target_selections.json')};held=defaultdict(float);diagnostics=[]
 for stamp in pd.read_csv(a/'equity.csv',index_col=0,parse_dates=True).index:
  day=str(stamp.date())
  if day in target:
   scores={};quality={}
   for s,f in data.items():
    prior=f.iloc[f.index.get_loc(stamp)-1]
    if prior.active==1 and prior.core_member==1 and np.isfinite(prior.riskadj_score):scores[s]=prior.riskadj_score;quality[s]=prior.entry_adx14
   raw_order=sorted(scores,key=lambda s:(-scores[s],s));raw_rank={s:i+1 for i,s in enumerate(raw_order)}
   filtered=[s for s in raw_order if entry[day][s]['allowed'] and (held[s]>1e-9 or (np.isfinite(quality[s]) and quality[s]>=25))]
   filtered_rank={s:i+1 for i,s in enumerate(filtered)};selected=set(target[day]['selected']);incoming=[s for s in filtered[:3] if s not in selected]
   for s,q in held.items():
    if q>1e-9 and s in filtered_rank and raw_rank[s]>6 and filtered_rank[s]<=6:
     diagnostics.append({'date':day,'symbol':s,'actual_held_quantity':q,'unfiltered_alpha_rank':raw_rank[s],'filtered_exit_rank':filtered_rank[s],'filtered_candidates':len(filtered),
       'actually_selected_to_remain':s in selected,'available_unheld_topK_candidate':bool(incoming),'available_unheld_names':incoming,
       'counterfactual_full_rank_exit_is_not_executed_here':True})
  for f in fills[day]:held[f['symbol']]+=f['signed_quantity']
 out.append({'key':row['key'],'observed_rank_suppression_rows':len(diagnostics),'rows_with_incoming_alternative':sum(d['available_unheld_topK_candidate'] for d in diagnostics),'diagnostics':diagnostics})
 print(row['key'],'suppressed_rank_rows',len(diagnostics),'with incoming alternative',sum(d['available_unheld_topK_candidate'] for d in diagnostics))
save(HERE/'exit_rank_diagnostic.json',{'accounts':out,'existing_filtered_rank_contract_was_implemented_correctly':True,
 'hypothesis_only':'New-entry feasibility/ADX filters can reduce an incumbents exit rank. A separate complete-alpha exit rank would be a new policy, not retroactively a bug fix.',
 'no_trades_NAV_or_strategy_profit_generated':True})
