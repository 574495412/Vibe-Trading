"""Freeze added information, model, clocks and economic tests before new scores."""
from pathlib import Path
from datetime import datetime,timezone
from copy import deepcopy
from common import HERE,ROOT,STUDIES,read,save,sha
from learner import ALPHA158

def main():
    assert not (HERE/'protocol.json').exists()
    parent=STUDIES/'us_pre2021_causal_ridge_native_20261111_v1';p=deepcopy(read(parent/'protocol.json'))
    p.update(version=HERE.name,frozen_at=datetime.now(timezone.utc).isoformat(),frozen_before_scores_and_accounts=True)
    # Preserve original account, raw factor and label contracts, not the prior
    # learner implementation or its rejected economic results.
    paths={k:v['path'] for k,v in p['inputs'].items() if not k.startswith('current_') and k not in ['learner','source_review'] and not k.startswith('github_')}
    paths.update(learner=HERE/'learner.py',source_review=HERE/'sources.json',prepare=HERE/'prepare.py',tests=HERE/'test_learner.py',
        early_close=STUDIES/'us_pre2021_return_panel_20261111_v1/runtime/published_adjusted_close_candidates.csv',
        early_volume_review=STUDIES/'us_pre2021_return_panel_20261111_v1/ir_native_input_review.json',
        later_manifest=STUDIES/'us_pre2021_later_validation_20261111_v1/input_manifest_v2.json',
        previous_learning_results=parent/'results.json')
    for name in ['run_native.py','signal_engine.py','audit_cash.py','target_audit.py']:paths['current_'+name]=HERE/name
    sources=read(HERE/'sources.json')
    for i,f in enumerate(sources['files']):assert sha(f['path'])==f['sha256'];paths['upstream_'+str(i)]=f['path']
    for name in ALPHA158:paths[name]=ROOT/'agent/src/factors/zoo/qlib158'/(name.removeprefix('qlib158_')+'.py')
    paths['alpha_input_builder']=HERE/'alpha_inputs.py'
    paths['qlib_operators']=ROOT/'agent/src/factors/base.py'
    p['inputs']={k:dict(path=str(v),sha256=sha(v)) for k,v in paths.items()}
    p['factor_ids']+=ALPHA158
    p['feature_groups']={'trend':['qlib158_roc20','qlib158_roc60','qlib158_ma20'],'volatility':['qlib158_std20','qlib158_std60','qlib158_wvma20'],'volume':['qlib158_vma20','qlib158_corr20','qlib158_cord20']}
    p['model'].update(feature='Original M/A/F plus nine fixed Alpha158 raw features; each cross-sectional percentile minus0.5',
        missing='M/A eligibility unchanged. Unknown F or additional feature remains unknown raw; model alone uses centered0 and separate missing indicator.12 economic features plus10 missingness controls=22 columns',
        signs='Coefficients learned only from mature labels; Alpha158 feature directions not chosen from full-sample IC; no hyperparameter search')
    p['feature_inputs']={'price':'Existing conditioned publisher economic close index, separately within early/later references; ratio features invariant to constant scale; this is not certified PIT Qlib data',
        'volume':'Cached early original native nominal quote volume through2022; late cached nominal quote volume from2022-12-30. No splice across volume epochs: late volume features require full21 observations from their own epoch; missing first decision features remain missing. No volume/stock split unit backfill',
        'completeness':'Registry compute then full gap-free positive-close window for each feature. Volume features additionally require21 consecutive nonnegative source volumes with positive current volume. No forward fill. Previous full eligibility unchanged.',
        'raw_source_comparison':'Run source formula tests and future-close/volume perturbation before accepting features. No new market data requests.'}
    p['policies']['learned']='Original three features plus fixed compact Alpha158 nine; same Ridge alpha0.05/no intercept, rolling24/min12, same dropout and budget'
    p['source_difference']='Nine Alpha158 components and Qlib Ridge inspiration through native Registry/explicit combination. Local ranked features, missing controls, monthly training and fixed US505 universe; not full158, LightGBM, Qlib CSI300 or source-return reproduction.'
    p['references']=[sources['files'][-1]['url'],sources['files'][1]['url']]
    p['economic'].update(require_predictive_gate=True,secondary_research_reference='CAGR >=15%, absolute maximum drawdown <=25%, CAGR above matched SPY under both costs/windows; provisional research screen, not user-confirmed promotion target')
    p['limitations']+=['Prior three-feature learner failed; this is a separately frozen feature expansion, not a rescue of its result','Volume histories have source-unit and epoch limits; missing controls do not certify absent observations','Alpha158 warmup gaps are not grounds to silently remove original selectable stocks']
    p['source_HTTP_requests']=1;p['new_market_data_requests']=0;p['new_dividend_requests']=0
    save(HERE/'protocol.json',p);save(HERE/'freeze_receipt.json',dict(protocol_sha256=sha(HERE/'protocol.json'),before_new_scores=True,before_new_accounts=True,model_parameters_unchanged=True,economic_features=12,missing_controls=10,native_accounts_planned=8,universe=505))
    print('FROZEN9 added Alpha158 features;fixed Ridge and labels;8 native account attempts')

if __name__=='__main__':main()
