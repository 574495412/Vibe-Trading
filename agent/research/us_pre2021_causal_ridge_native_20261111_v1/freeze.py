"""Freeze a single source-backed learned-combination method before outcomes."""
from datetime import datetime,timezone
from pathlib import Path
import inspect
import sklearn
from sklearn.linear_model import Ridge
from common import HERE,ROOT,STUDIES,read,save,sha


def main():
    assert not (HERE/'protocol.json').exists()
    owner=STUDIES/'us_pre2021_sector_residual_native_20261111_v1'
    early=STUDIES/'us_pre2021_multifactor_native_20261111_v1'
    later=STUDIES/'us_pre2021_later_validation_20261111_v1'
    paths={'early_prepared':early/'runtime/inputs_price_return_split/prepared.json',
        'later_prepared':later/'runtime/inputs_account_v2/prepared.json',
        'early_accounts':early/'account_verification.json','later_accounts':later/'verification.json',
        'early_seal':early/'completion.json','later_seal':later/'completion.json',
        'early_panels':early/'runtime/inputs_v1/disclosed_predecessor',
        'later_panels':later/'runtime/inputs_account_v2',
        'native_combination':ROOT/'agent/src/quantlib/combination.py',
        'native_factor_analysis':ROOT/'agent/src/tools/factor_analysis_tool.py',
        'native_registry':ROOT/'agent/src/factors/registry.py','lifecycle_owner':owner/'run_native.py',
        'sklearn_ridge':Path(inspect.getfile(Ridge)),'learner':HERE/'learner.py','source_review':HERE/'sources.json'}
    # Directories are represented by the exact factor/label files below.
    directories={k:str(paths.pop(k)) for k in ['early_panels','later_panels']}
    for cohort,folder in directories.items():
        for name in ['raw_momentum.csv','raw_acceleration.csv','raw_filing.csv','diagnostics/all/returns.csv']:
            paths[cohort+'_'+name]=Path(folder)/name
    text=(owner/'run_native.py').read_text()
    replacements={
        'Existing native stock factors with a causal portfolio volatility budget':'Existing Registry factors with a causally trained ridge combination',
        'Prespecified full, constant and adaptive volatility budgets on the same stock scores.':'Prespecified full baseline versus ridge weights learned solely from matured prior-month labels; no new factor or allocation rule.',
        'Frozen allocation or accounting reconciliation with native cash contract':'Frozen causal ridge combination evaluated through the native cash account',
        'Frozen risk-factor comparison on observed history; research-only lifecycle':'Causal ridge comparison on observed history; research-only lifecycle'}
    for old,new in replacements.items():assert old in text;text=text.replace(old,new)
    (HERE/'run_native.py').write_text(text)
    for name in ['signal_engine.py','audit_cash.py','target_audit.py']:(HERE/name).write_bytes((owner/name).read_bytes())
    for name in ['run_native.py','signal_engine.py','audit_cash.py','target_audit.py']:paths['current_'+name]=HERE/name
    sources=read(HERE/'sources.json')
    for i,row in enumerate(sources['files']):assert sha(row['path'])==row['sha256'];paths['github_'+str(i)]=row['path']
    cohorts={}
    for cohort,prepared,start,end,split in [('early','early_prepared','2021-01-04','2022-12-30','2022-01-01'),('later','later_prepared','2023-01-03','2026-09-30','2025-01-01')]:
        n=len(read(paths[prepared])['markets']['US']['calendars']['monthly']['decisions'])
        cohorts[cohort]=dict(market='US',prepared_input=prepared,start=start,end=end,replay_split=split,
            top_k=10,budget=1.,capital=10000,decisions=n,policies=['full','learned'])
    save(HERE/'protocol.json',dict(version=HERE.name,frozen_at=datetime.now(timezone.utc).isoformat(),frozen_before_scores_and_accounts=True,
        cohorts=cohorts,panel_directories=directories,inputs={k:dict(path=str(v),sha256=sha(v)) for k,v in paths.items()},
        model=dict(estimator='ridge',alpha=.05,fit_intercept=False,solver='svd',training_window_months=24,min_matured_months=12,
            training_weight='Each admissible stock-month has unit weight; no hyperparameter search or validation-return selection',
            label='Existing next-month close-to-close return, cross-sectional percentile rank minus0.5',
            feature='Original M/A/F cross-sectional percentiles minus0.5; same original full eligibility',
            missing='Unknown F remains unknown in raw data. Model input alone uses centered0 plus filing_missing indicator; no raw event or return imputed',
            clock='Train decisions strictly before current decision and label_end <= current completed close; execute next native session',
            fallback='Before12 mature months, use unchanged original full-composite score',
            signs='Unconstrained ridge coefficients learned from past labels only, no manual retrospective sign reversal',
            native_interface='src.quantlib.combination.combine_factors(method=explicit,standardize=False); weights normalized by L1, ranking unchanged'),
        policies={'full':'Original fixed three-factor blend and missing-filing fallback, unchanged',
            'learned':'Rolling24-month ridge with12-mature-month minimum and original-score warmup fallback; all other account rules unchanged'},
        references=[r['url'] for r in sources['files'][:2]],source_license='MIT',sklearn_version=sklearn.__version__,
        source_difference='Reuse Qlib linear ridge baseline alpha0.05/no intercept and ranked-label idea, not Alpha158 features, CSI300 pool, its preprocessing or paper returns. Rolling monthly refits, four model features and next-open cash accounts are local research.',
        factor_ids=['core_momentum_252_21','core_momentum_acceleration_231_21','core_filing_response_excess_return'],
        costs=['standard','stress'],claim_scenarios=['zero'],native_account_horizons=['monthly'],replacement_limit=1,policy_overrides={},
        predictive_gate=dict(ic_mean_gt=.03,ir_gt=.5,positive_ratio_gt=.55),
        economic=dict(cagr_above_full=True,drawdown_no_worse_than_full=True,require_both_costs=True,require_both_windows=True,
            compare_independent_SPY=True,absolute_goal_thresholds_pending_user_preference=True),
        cash_dividends='Excluded from stocks and independent SPY, costs included',
        limitations=['All histories and candidate factor outcomes previously observed, not independent OOS',
            'Fixed December2020 original505 cohort; no current universe replenishment',
            'Conditional publisher prices and nominal units, not certified PIT data',
            'Training uses fixed feature-only rank labels, not a tradable long-short portfolio or net return target',
            'Early period includes12 months of original-score fallback; do not call it24 months of fitted-model evidence',
            'No new factor signs or weights chosen after this experiment; missing-indicator contribution reported separately'],
        source_HTTP_requests=3,new_market_data_requests=0,full_universe_dividend_backfill=False,independent_oos=False,production_eligible=False))
    save(HERE/'freeze_receipt.json',dict(protocol_sha256=sha(HERE/'protocol.json'),before_learning=True,before_accounts=True))
    print('FROZEN1 ridge method;alpha0.05,rolling24/min12;2 windows x2 policies x2 costs=8 native accounts')


if __name__=='__main__':main()
