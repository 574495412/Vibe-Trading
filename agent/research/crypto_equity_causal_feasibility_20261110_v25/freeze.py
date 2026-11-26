"""Freeze known lot-feasibility rules under corrected causal inputs before outcomes."""
from copy import deepcopy
from datetime import datetime,timezone
from pathlib import Path
import ast
import importlib.util
import os
from common import HERE,ROOT,read,save,sha

assert not (HERE/'protocol.json').exists()
v24=HERE.parent/'crypto_equity_entry_buffer_20261110_v24'; last=read(v24/'completion.json')
protected={**last['protected_hashes'],**last['evidence_hashes'],str(v24/'completion.json'):sha(v24/'completion.json')}
for f,d in protected.items(): assert sha(f)==d,f
save(HERE/'initial_state.json',{'previous_turn':'PROGRESS:176source contracts,causal native features,50+14native corrected runs,HK joint gates rejected;US prior historical8paired pass,independent unproven','protected_hashes':protected})
v23=HERE.parent/'crypto_equity_causal_dividend_features_20261110_v23'; parent=read(v23/'protocol.json'); frames=read(v23/'features_prepared.json')
inputs=HERE/'runtime/inputs_v1';inputs.mkdir(parents=True,exist_ok=False);paths={}
for symbol,file in frames['native_paths'].items():
    target=inputs/(symbol+'.csv');os.link(file,target);assert sha(file)==sha(target);paths[symbol]=str(target)
owner=HERE.parent/'crypto_equity_rank_buffer_20261110_v14/build_signal.py'
spec=importlib.util.spec_from_file_location('fixed_rank_buffer_owner',owner);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
origin=Path(read(v23/'feature_protocol.json')['parent_run_dir'])/'code/signal_engine.py';text=origin.read_text();assert "ENTRY_QUALITY = 'off'" in text
signals=HERE/'signals';signals.mkdir()
codes={'off':text,'feasible':mod.build_signal(text,'feasible',.8),'feasible_buffer':mod.build_signal(text,'combined',.8)}
for name,code in codes.items(): ast.parse(code);(signals/(name+'.py')).write_text(code)
cases=[]
for old in parent['cases']:
    if old['policy']!='off' or old['claim']!='gross': continue
    for method in ['feasible','feasible_buffer']:
        c=deepcopy(old); c.update(key=old['key'].replace('_off_','_'+method+'_'),policy=method,kind='known_mechanism_corrected_retest',signal_path=str(signals/(method+'.py')))
        c['config'].update(entry_feasibility=True,entry_feasibility_slot_weight=.8/3)
        for s in c['bridge']['sources']:s['path']=paths[s['symbol']]
        cases.append(c)
for window in ['full','replay']:
    old=next(c for c in parent['cases'] if c['window']==window and c['policy']=='off' and c['cost']=='standard' and c['tax']==0 and c['claim']=='gross')
    c=deepcopy(old); c.update(key=old['key']+'_replication',kind='corrected_parent_replication',control_for=old['key'],signal_path=str(signals/'off.py'))
    for s in c['bridge']['sources']: s['path']=paths[s['symbol']]
    cases.append(c)
assert len(cases)==26
known=[r for r in read(v23/'verified_accounts.json') if r['claim']=='gross']+[r for r in read(v24/'verified_accounts.json') if r['policy']=='combined']
assert len(known)==60
v11=HERE.parent/'crypto_equity_feasibility_20261110_v11';source_learning=read(v11/'protocol.json')['source_learning']
sample=read(HERE.parent/'crypto_equity_rank_buffer_20261110_v14/source_audit.json')['crypto_owner']; source_learning[sample['source']]=sample['sha256']
for f,d in source_learning.items(): assert sha(f)==d,f
files=[HERE/s for s in ['common.py','freeze.py','preflight.py','run_native.py','verify_native.py','target_audit.py','legacy_target_audit.py','retry_audit.py','campaign_audit.py']]+list(signals.glob('*.py'))+[owner,v11/'protocol.json',v11/'source_audit.json',HERE.parent/'crypto_equity_rank_buffer_20261110_v14/source_audit.json']
owners=[Path(f) for f in parent['source_hashes'] if f.startswith(str(ROOT/'agent/backtest')) or f.startswith(str(ROOT/'agent/src/'))]+[ROOT/'agent/backtest/engines/entry_feasibility.py']
save(HERE/'protocol.json',{'schema':'causal-native-feasibility.v25','frozen_at_utc':datetime.now(timezone.utc).isoformat(),'owner_version':'0.1.18 with local extensions,not upstream','cases':cases,'expected_native_runs':26,
    'new_account_outcomes_seen':0,'new_policy_candidates':0,'known_fixed_policy_retests':2,'new_alpha_factors':0,'new_factor_analysis_calls':0,'prior_factor_calls_reused':8,'prior_factor_stability_failures':8,
    'conditional_hypotheses':'Unchanged v11/v14 native minimum-lot feasibility and its buffer combination under v23 causal data contract. Previous-close rank; at actual session open,unheld names with no native _plan_open_order(.8/3*open-equity) plan cannot consume selection slots;eligible held exempt.3fixedslots80%,fewer names leave cash,no notional redistribution,no ADX. Feasible-only monthlydrop1; feasible_buffer topK new entry/rank2K held exit,max1 elective replacement. Native lots/fees/slip/capacity/T2/TTL5/actions continue binding.',
    'source_semantics':'Freqtrade minimum stake rejection does not consume free trade slots;separate enter/exit routines. Equity board-lot adaptation is local,not inherited crypto alpha/profit validation;Freqtrade30percent top-up is not transplanted.',
    'rationale':'Repairing economic data can alter rankings/whole-lot portfolio paths;retest fixed known execution adaptations against all60 corrected known native cases. Previous independent and native failures retained. No new thresholds,sign,lookback or budget selection.',
    'all_v23_v24_outcomes_seen':True,'previously_observed_history':True,'windows':parent['windows'],'costs':parent['costs'],'tax_scenarios':parent['tax_scenarios'],'campaign_gate':parent['campaign_gate'],'monthly_gate':parent['monthly_gate'],
    'admission':'Conditional historical research only;no independent OOS;prior8factor stability failures remain. Keep all new artifacts disabled.',
    'old_legacy_accounts':parent['old_legacy_accounts'],'US_scope':parent['US_scope'],'corrected_parent_accounts':known,'financial_parity_files':parent['financial_parity_files'],
    'source_learning':source_learning,'source_hashes':{str(f):sha(f) for f in files+owners},'input_hashes':{str(f):sha(f) for f in inputs.iterdir()},'protected_hashes':protected,
    'parent_completion_sha256':sha(v24/'completion.json'),'orders':0,'services_changed':0})
print('FROZEN26 native cases:24 fixed-policy retests+2 parent replications;0newoutcomes')
