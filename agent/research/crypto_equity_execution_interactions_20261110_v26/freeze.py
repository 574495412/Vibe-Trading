"""Freeze the final two cells of a fixed ADX/lot-feasibility/buffer interaction study."""
from copy import deepcopy
from datetime import datetime,timezone
from pathlib import Path
import ast
import importlib.util
import os
from common import HERE,ROOT,read,save,sha
assert not (HERE/'protocol.json').exists()
v25=HERE.parent/'crypto_equity_causal_feasibility_20261110_v25';last=read(v25/'completion.json');protected={**last['protected_hashes'],**last['evidence_hashes'],str(v25/'completion.json'):sha(v25/'completion.json')}
for f,d in protected.items():assert sha(f)==d,f
save(HERE/'initial_state.json',{'previous_phase':'PROGRESS:v25 completed26native runs,both feasibility retests rejected,all prior failures retained,goalACTIVE','protected_hashes':protected})
parent=read(v25/'protocol.json');known=parent['corrected_parent_accounts']+[r for r in read(v25/'verified_accounts.json') if r['policy'] in {'feasible','feasible_buffer'}];assert len(known)==84
inputs=HERE/'runtime/inputs_v1';inputs.mkdir(parents=True,exist_ok=False);paths={}
for source in parent['cases'][0]['bridge']['sources']:
    target=inputs/(source['symbol']+'.csv');os.link(source['path'],target);assert sha(target)==sha(source['path']);paths[source['symbol']]=str(target)
owner=HERE.parent/'crypto_equity_rank_buffer_20261110_v14/build_signal.py';spec=importlib.util.spec_from_file_location('native_buffer_owner',owner);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
text=(v25/'signals/off.py').read_text();assert text.count("ENTRY_QUALITY = 'off'")==1
on=text.replace("ENTRY_QUALITY = 'off'","ENTRY_QUALITY = 'on'")
signals=HERE/'signals';signals.mkdir();codes={'off':text,'adx_feasible':mod.build_signal(on,'feasible',.8),'adx_feasible_buffer':mod.build_signal(on,'combined',.8)}
for method,code in codes.items():ast.parse(code);(signals/(method+'.py')).write_text(code)
cases=[]
for old in parent['cases']:
    if old['policy']!='feasible':continue
    for method in ['adx_feasible','adx_feasible_buffer']:
        c=deepcopy(old);c.update(key=old['key'].replace('_feasible_','_'+method+'_'),policy=method,kind='fixed_interaction_completion',signal_path=str(signals/(method+'.py')))
        assert c['config']['entry_feasibility'] and c['config']['entry_feasibility_slot_weight']==.8/3
        for s in c['bridge']['sources']:s['path']=paths[s['symbol']]
        cases.append(c)
for window in ['full','replay']:
    old=next(c for c in parent['cases'] if c['policy']=='off' and c['window']==window)
    c=deepcopy(old);c.update(key=c['key']+'_v26',signal_path=str(signals/'off.py'))
    for s in c['bridge']['sources']:s['path']=paths[s['symbol']]
    cases.append(c)
assert len(cases)==26
source_learning=dict(parent['source_learning']);source_learning.update(read(HERE.parent/'crypto_equity_entry_buffer_20261110_v24/protocol.json')['source_learning'])
for f,d in source_learning.items():assert sha(f)==d,f
files=[HERE/s for s in ['common.py','freeze.py','preflight.py','run_native.py','verify_native.py','verify_feasibility_context.py','target_audit.py','retry_audit.py','campaign_audit.py']]+list(signals.glob('*.py'))+[owner]
owners=[Path(f) for f in parent['source_hashes'] if f.startswith(str(ROOT/'agent/backtest')) or f.startswith(str(ROOT/'agent/src/'))]
matrix={'off':[0,0,0],'adx25':[1,0,0],'buffer':[0,0,1],'combined':[1,0,1],'feasible':[0,1,0],'feasible_buffer':[0,1,1],'adx_feasible':[1,1,0],'adx_feasible_buffer':[1,1,1]}
save(HERE/'protocol.json',{'schema':'fixed-execution-interactions.v26','frozen_at_utc':datetime.now(timezone.utc).isoformat(),'owner_version':'0.1.18 with local extensions,not upstream','cases':cases,'expected_native_runs':26,
 'new_account_outcomes_seen':0,'new_policy_combinations':2,'new_alpha_factors':0,'new_factor_analysis_calls':0,'prior_factor_calls_reused':8,'prior_factor_stability_failures':8,'mechanism_matrix':matrix,'matrix_columns':['ADX_new_entry25','native_lot_feasibility','rank2K_buffer'],
 'conditional_hypotheses':'Complete final fixed2x2x2 mechanism cells:ADX25 for new entries plus native current-open whole-lot feasibility,with or without rank2K holding buffer. Eligible actual held names exempt from new-entry conditions. Same monthly3fixedslots80%,K3,max1 elective replacement,unfilled slots cash,no redistribution. All source/FX/lots/fees/slip/capacity/T2/TTL5 remain unchanged. No thresholds,sign,lookback,budget fitting or per-window switching.',
 'source_semantics':'Local transfer of crypto trend-strength entry,min-stake rejection preserving free slots,and separate entry/exit state. No inherited crypto profitability or exact signal reproduction;source failure retained.',
 'rationale':'Single mechanisms and earlier pairs failed robust joint acceptance. Complete the two missing fixed interaction cells and preserve all eight cells regardless of outcome,without optimizing parameters.',
 'all_prior_corrected_outcomes_seen':True,'previously_observed_history':True,'windows':parent['windows'],'costs':parent['costs'],'tax_scenarios':parent['tax_scenarios'],'campaign_gate':parent['campaign_gate'],'monthly_gate':parent['monthly_gate'],
 'admission':'Historical conditional mechanism study only;no independent OOS;underlying8factor stability gates failed. All new artifacts disabled.',
 'old_legacy_accounts':parent['old_legacy_accounts'],'US_scope':parent['US_scope'],'corrected_parent_accounts':known,'financial_parity_files':parent['financial_parity_files'],
 'source_learning':source_learning,'source_hashes':{str(f):sha(f) for f in files+owners},'input_hashes':{str(f):sha(f) for f in inputs.iterdir()},'protected_hashes':protected,'parent_completion_sha256':sha(v25/'completion.json'),'orders':0,'services_changed':0})
print('FROZEN26native cases:24 final interaction-cell cases+2parentreplications;0newoutcomes')
