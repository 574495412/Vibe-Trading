"""One fixed ADX entry + rank-buffer composition; freeze before new outcomes."""
from copy import deepcopy
from datetime import datetime,timezone
from pathlib import Path
import ast
import importlib.util
import os
import subprocess
from common import HERE,ROOT,read,save,sha

assert not (HERE/'protocol.json').exists()
prior=HERE.parent/'crypto_equity_causal_dividend_features_20261110_v23'; completion=read(prior/'completion.json')
protected={**completion['protected_hashes'],**completion['evidence_hashes'],str(prior/'completion.json'):sha(prior/'completion.json')}
for f,d in protected.items(): assert sha(f)==d,f
save(HERE/'initial_state.json',{'prior_phase':'v23 real causal features/8factor calls/50native runs;both single-policy gates rejected;goalACTIVE','protected_hashes':protected,
    'git_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'git_branch':subprocess.check_output(['git','branch','--show-current'],cwd=ROOT,text=True).strip(),'preexisting_tracked_worktree_changes':subprocess.check_output(['git','status','--short','--untracked-files=no'],cwd=ROOT,text=True)})
parent=read(prior/'protocol.json'); frames=read(prior/'features_prepared.json'); actual=read(prior/'verified_accounts.json')
inputs=HERE/'runtime/inputs_v1';inputs.mkdir(parents=True,exist_ok=False); paths={}
for s,path in frames['native_paths'].items():
    target=inputs/(s+'.csv');os.link(path,target);assert sha(path)==sha(target);paths[s]=str(target)
owner=HERE.parent/'crypto_equity_rank_buffer_20261110_v14/build_signal.py'
spec=importlib.util.spec_from_file_location('frozen_buffer_owner',owner);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
source=Path(read(prior/'feature_protocol.json')['parent_run_dir'])/'code/signal_engine.py'
text=source.read_text();assert text.count("ENTRY_QUALITY = 'off'")==1
combined=mod.build_signal(text.replace("ENTRY_QUALITY = 'off'","ENTRY_QUALITY = 'on'"),'buffer',.8)
assert "ENTRY_QUALITY = 'on'" in combined and "ENTRY_QUALITY == 'on'" in combined and 'quality_targets(scores' in combined
signals=HERE/'signals';signals.mkdir();(signals/'combined.py').write_text(combined);ast.parse(combined)
(signals/'off.py').write_text(text)
cases=[]
for old in parent['cases']:
    if old['policy']!='off' or old['claim']!='gross': continue
    c=deepcopy(old); c.update(key=old['key'].replace('_off_','_combined_'),policy='combined',kind='fixed_mechanism_composition',signal_path=str(signals/'combined.py'))
    for s in c['bridge']['sources']: s['path']=paths[s['symbol']]
    cases.append(c)
for window in ['full','replay']:
    old=next(c for c in parent['cases'] if c['window']==window and c['policy']=='off' and c['cost']=='standard' and c['tax']==0 and c['claim']=='gross')
    c=deepcopy(old);c.update(key=old['key']+'_replication',kind='corrected_parent_replication',control_for=old['key'],signal_path=str(signals/'off.py'))
    for s in c['bridge']['sources']:s['path']=paths[s['symbol']]
    cases.append(c)
assert len(cases)==14
source_learning=read(HERE.parent/'crypto_equity_entry_quality_20261110_v8/protocol.json')['source_learning']
for f,d in source_learning.items(): assert sha(f)==d,f
files=[HERE/s for s in ['common.py','freeze.py','run_native.py','verify_native.py','target_audit.py','retry_audit.py','campaign_audit.py','signals/off.py','signals/combined.py']]+[owner]
owners=[Path(f) for f in parent['source_hashes'] if f.startswith(str(ROOT/'agent/backtest')) or f.startswith(str(ROOT/'agent/src/'))]
save(HERE/'protocol.json',{'schema':'adx-rank-buffer-composition.v24','frozen_at_utc':datetime.now(timezone.utc).isoformat(),'owner_version':'0.1.18 local extensions,not upstream','cases':cases,
    'expected_native_runs':14,'new_account_outcomes_seen':0,'new_policy_candidates':1,'new_alpha_factors':0,'new_factor_analysis_calls':0,
    'prior_factor_calls':8,'prior_factor_gate_passes':0,'conditional_hypotheses':'One fixed existing-mechanism composition: core monthly3slots80%; new-name ADX14>=25,held-exempt; eligible ranktopK entrance,rank2K incumbent exit,max1 elective replacement. Unchanged threshold/window,predeclared T2/TTL5/lots/capacity/fees/tax. No parametergrid/signflip or new alpha validity claim.',
    'rationale':'ADX admission may avoid weak-trend new purchases; buffer may reduce repeated replacement costs. Components failed corrected joint acceptance separately; composition can also delay exits/concentrate and has no inherited benefit.',
    'source_learning':source_learning,'source_crypto_failure_preserved':True,'all_corrected_single_policy_outcomes_seen':True,'previously_observed_history':True,
    'windows':parent['windows'],'costs':parent['costs'],'tax_scenarios':parent['tax_scenarios'],'campaign_gate':parent['campaign_gate'],'monthly_gate':parent['monthly_gate'],
    'admission':'Historical conditional test only; no independent OOS; underlying8factor stability gates failed. Keep all application artifacts disabled.',
    'old_legacy_accounts':parent['old_legacy_accounts'],'US_scope':parent['US_scope'],'corrected_parent_accounts':[r for r in actual if r['claim']=='gross'],
    'financial_parity_files':parent['financial_parity_files'],'source_hashes':{str(f):sha(f) for f in files+owners},'input_hashes':{str(f):sha(f) for f in inputs.iterdir()},'protected_hashes':protected,
    'parent_completion_sha256':sha(prior/'completion.json'),'orders':0,'services_changed':0})
print('FROZEN1 fixed composition;12 candidate cases+2 actual parent replications;0newoutcomes')
