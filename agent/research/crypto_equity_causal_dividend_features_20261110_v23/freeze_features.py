"""Freeze source inputs and diagnostic rules before corrected factor outcomes."""
from datetime import datetime, timezone
from pathlib import Path
import yaml
from common import HERE, ROOT, read, save, sha

assert not (HERE/'feature_protocol.json').exists()
protected=read(HERE/'initial_state.json')['protected_hashes']
for f,d in protected.items(): assert sha(f)==d,f
prior=HERE.parent/'crypto_equity_rank_buffer_20261110_v14'
parent=next(r for r in read(prior/'results.json')['accounts'] if r['key']=='HK_full_off_standard_gross')
run=Path(parent['run_dir']); cfg=read(run/'config.json')
sources=yaml.safe_load((run/'data_bridge.yaml').read_text())['sources']
configs=HERE.parent/'crypto_equity_dividend_dates_20261110_v22/all_native_source_configs.json'
fx=HERE.parent/'crypto_equity_dividend_fx_20261110_v18/weekly_fx_observations.json'
paths=[Path(s['path']) for s in sources]+[configs,fx,run/'config.json',run/'data_bridge.yaml',run/'code/signal_engine.py']
owners=[ROOT/f for f in ['pyproject.toml','agent/backtest/dividend_features.py','agent/backtest/engines/timed_dividends.py','agent/src/factors/registry.py','agent/src/factors/base.py','agent/src/factors/session_trend.py','agent/src/factors/zoo/core/risk_adjusted_momentum_252_21.py','agent/src/factors/zoo/core/equity_adx_14.py','agent/src/tools/factor_analysis_tool.py','agent/src/factors/factor_analysis_core.py','agent/tests/test_dividend_features.py']]
p={'schema':'causal-dividend-features.v23','owner_version':'0.1.18 with local extensions, not upstream','frozen_at_utc':datetime.now(timezone.utc).isoformat(),
   'sources':sources,'parent_run_dir':str(run),'dividend_configs_path':str(configs),'fx_path':str(fx),'dividend_contracts':176,
   'other_actions':[e for e in cfg['hk_corporate_actions'] if e['kind']!='dividend'], 'max_fx_age_days':14,
   'diagnostic_windows':read(prior/'protocol.json')['windows']['HK'],'label_horizons':[5,21],
   'factors':{'riskadj_score':{'id':'core_risk_adjusted_momentum_252_21','lookback':252,'restandardize_after_history_mask':True},'entry_adx14':{'id':'core_equity_adx_14','lookback':27}},
   'feature_gross_tax_rate':0.0,'feature_tax_is_not_user_tax_identity':True,'unsupported_feature_mode':'segment with missing boundary and complete-history mask; native account remains fail-if-held',
   'label':'one unit stock plus earned claims; no reinvestment, no inherited pre-observation claims; knowledge at label end; censor unsupported action windows',
   'sampling':'nonoverlapping labels every h venue sessions, anchored at prior session before each evaluation start; only labels ending within window; common valid cross sections, minimum5 native',
   'factor_gate':{'ic_mean_gt':0.03,'ir_gt':0.5,'positive_ratio_gt':0.55},
   'factor_selection':False,'sign_threshold_lookback_optimization':False,'previously_observed_history':True,'new_alpha_candidates':0,'expected_factor_calls':8,
   'input_hashes':{str(f):sha(f) for f in paths},'owner_hashes':{str(f):sha(f) for f in owners},'protected_hashes':protected}
save(HERE/'feature_protocol.json',p)
print('FROZEN176 contracts,11 symbols,4 unresolved actions,8 native factor calls; no new selection')
