"""Freeze corrected native account comparisons before account outcomes."""
from copy import deepcopy
from datetime import datetime,timezone
from pathlib import Path
import ast
from common import HERE,ROOT,read,save,sha

assert not (HERE/'protocol.json').exists()
f=read(HERE/'feature_protocol.json'); prep=read(HERE/'features_prepared.json')
for file,d in {**f['protected_hashes'],**f['input_hashes'],**f['owner_hashes'],**prep['input_hashes']}.items(): assert sha(file)==d,file
old=HERE.parent/'crypto_equity_rank_buffer_20261110_v14'; prior=read(old/'protocol.json')
base=read(Path(f['parent_run_dir'])/'config.json'); base.pop('artifact_id',None)
source=Path(f['parent_run_dir'])/'code/signal_engine.py'
# Re-run fixed existing hypotheses; factors were not selected, reversed or tuned after new IC results.
# Off/ADX/buffer remain known historical mechanisms, not new independent candidates.
signals=HERE/'signals'; signals.mkdir(exist_ok=False)
text=source.read_text(); assert text.count("ENTRY_QUALITY = 'off'")==1
codes={'off':text,'adx25':text.replace("ENTRY_QUALITY = 'off'","ENTRY_QUALITY = 'on'"),
       'benchmark':'''class SignalEngine:\n    def generate(self, data_map):\n        return {s: f.active.astype(float) * (1.0 if s == '2800.HK' else 0.0) for s, f in data_map.items()}\n'''}
import importlib.util
spec=importlib.util.spec_from_file_location('rank_buffer_owner',old/'build_signal.py'); module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
codes['buffer']=module.build_signal(text,'buffer',.8)
for method,code in codes.items(): ast.parse(code); (signals/(method+'.py')).write_text(code)
events=[x['technical_config'] for x in read(f['dividend_configs_path'])]; fx=read(f['fx_path'])
assert all(e['pay_date'] and e['pay_notice_date']<e['date'] for e in events)
bridge={'sources':[{'symbol':s,'type':'csv','path':path,'columns':{c:c for c in ['active','core_member','riskadj_score','entry_adx14']}} for s,path in prep['native_paths'].items()]}
cases=[]
for window,period in f['diagnostic_windows'].items():
    for cost,rates in prior['costs'].items():
        for tax in [0.0,.1,.2]:
            for method in ['off','adx25','buffer','benchmark']:
                cfg=deepcopy(base); action=deepcopy(events)
                for e in action: e.update(withholding_rate=tax,tax_source=f'explicit {tax:g} scenario, not investor tax identity; source amounts gross')
                cfg.update(evaluation_start_date=period['start'],end_date=period['end'],rebalance_mask=[d for d in base['rebalance_mask'] if period['start']<=d<=period['end']],
                    hk_all_in_fee_bps=rates['HK_fee_bps'],hk_minimum_fee=rates['HK_minimum'],slippage_hk=rates['slippage_bps']/10000,
                    hk_dividend_contract='timed_v1',hk_dividend_fx_max_age_days=14,hk_dividend_fx_observations=fx,hk_unknown_cash_claim_value='gross',
                    hk_corporate_actions=action+deepcopy(f['other_actions']),entry_feasibility=False,equity_profit_guard=False)
                key=f"HK_{window}_{method}_{cost}_tax{round(tax*100):02d}"
                cases.append({'key':key,'kind':'corrected_historical_strategy' if method!='benchmark' else 'corrected_historical_benchmark',
                    'market':'HK','window':window,'policy':method,'cost':cost,'tax':tax,'claim':'gross','config':cfg,'bridge':deepcopy(bridge),'signal_path':str(signals/(method+'.py'))})
# All pay notices predate ex: prove gross/zero financial equivalence natively in two standard full controls.
for method in ['off','buffer']:
    case=deepcopy(next(c for c in cases if c['window']=='full' and c['cost']=='standard' and c['tax']==0 and c['policy']==method))
    case.update(key=case['key']+'_zero_control',kind='unknown_payment_policy_equivalence',claim='zero',control_for=case['key'])
    case['config']['hk_unknown_cash_claim_value']='zero'; cases.append(case)
owners=[ROOT/s for s in ['agent/backtest/dividend_features.py','agent/backtest/engines/base.py','agent/backtest/engines/global_equity.py','agent/backtest/engines/us_cash_account.py','agent/backtest/engines/timed_dividends.py','agent/backtest/engines/cash_rebalance_retry.py','agent/backtest/campaigns.py','agent/backtest/metrics.py','agent/src/tools/backtest_tool.py','agent/src/tools/autopilot_tool.py','agent/src/tools/hypothesis_tool.py','agent/src/tools/sdm_register_tool.py','agent/src/tools/sdm_status_tool.py','agent/src/skills/strategy-dev-manager/SKILL.md','agent/src/skills/factor-research/SKILL.md']]
sources=[HERE/s for s in ['common.py','freeze_features.py','prepare_features.py','analyze_factors.py','freeze_accounts.py','run_native.py','feature_protocol.json','features_prepared.json','factor_summary.json','factor_completion.json','native_tests.log']]+list(signals.glob('*.py'))+owners
p={'schema':'causal-dividend-native-comparison.v23','frozen_at_utc':datetime.now(timezone.utc).isoformat(),'owner_version':f['owner_version'],'cases':cases,
   'expected_native_runs':50,'new_account_outcomes_seen':0,'new_alpha_candidates':0,'factor_outcomes_seen_and_disclosed':read(HERE/'factor_completion.json'),
   'conditional_hypotheses':'Fixed known off/ADX>=25 new-entry-only/rank2K buffer and 2800 monthly benchmark; not selected on new factor results. Same10 names,3slots80%,monthlydrop1,wholelots,T2,TTL5,volume.001. No risk leverage/threshold fit. Native fail-if-held unsupported actions retained.',
   'windows':{'HK':f['diagnostic_windows']},'costs':prior['costs'],'tax_scenarios':[0,.1,.2],
   'campaign_gate':'Across every both-window/cost/tax case: completed native evidence,positiveprofit,CAGR/profit above corrected off and corrected 2800 and other known same-contract hypotheses,DD<=35%,>=24months,complete closed trading campaigns,strict campaign-win increase over off; trading campaign excludes nontrade dividend cash.',
   'monthly_gate':'Same economic conditions,strict positive NAVmonth proportion increase versus off,reported separately from campaign win.',
   'admission':'No independent OOS; factor gates fail8/8. Every artifact remains disabled. Even favorable observed accounts cannot complete independent validation.',
   'old_legacy_accounts':'preserved; not comparable primary performance after data-contract repair; rerun only fixed known subset, no all-frontier superiority claim',
   'US_scope':'No US input/engine change from HK repair; prior v8 native evidence retained without new US performance claim or backtest count; independent validation still absent',
   'financial_parity_files':['equity.csv','fills.jsonl','trades.csv','positions.csv','cash_account_journal.json','campaigns.json'],
   'source_hashes':{str(s):sha(s) for s in sources},'input_hashes':prep['input_hashes'],'protected_hashes':f['protected_hashes']}
save(HERE/'protocol.json',p)
print('FROZEN50 native accounts:36 strategy comparisons,12 benchmarks,2 payment-policy equivalence controls')
