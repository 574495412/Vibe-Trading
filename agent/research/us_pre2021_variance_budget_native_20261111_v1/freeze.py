"""Freeze reuse of the existing causal risk-budget rule before new outcomes."""
from datetime import datetime,timezone
from common import HERE,ROOT,STUDIES,read,save,sha


def main():
    assert not (HERE/'protocol.json').exists()
    owner=STUDIES/'equity_variance_budget_native_20261111_v1'
    old=read(owner/'protocol.json')
    spy=old['inputs']['source_us_spy']
    assert sha(spy['path'])==spy['sha256']
    early=STUDIES/'us_pre2021_multifactor_native_20261111_v1'
    later=STUDIES/'us_pre2021_later_validation_20261111_v1'
    paths={'source_us_spy':spy['path'],'original_risk_protocol':str(owner/'protocol.json'),
        'early_prepared':str(early/'runtime/inputs_price_return_split/prepared.json'),
        'later_prepared':str(later/'runtime/inputs_account_v2/prepared.json'),
        'early_accounts':str(early/'account_verification.json'),
        'later_accounts':str(later/'verification.json'),
        'early_seal':str(early/'completion.json'),'later_seal':str(later/'completion.json'),
        'variance_owner':str(ROOT/'agent/src/quantlib/volatility_budget.py'),
        'return_admission_owner':str(ROOT/'agent/backtest/loaders/monthly_volatility_inputs.py')}
    for name in ['signal_engine.py','audit_cash.py','target_audit.py']:
        source=owner/name;(HERE/name).write_bytes(source.read_bytes())
        paths['reused_'+name]=str(source)
    (HERE/'close_research_artifacts.py').write_bytes((later/'close_research_artifacts.py').read_bytes())
    cohorts={}
    for name,prepared,start,end,split in [
        ('early','early_prepared','2021-01-04','2022-12-30','2022-01-01'),
        ('later','later_prepared','2023-01-03','2026-09-30','2025-01-01')]:
        item=read(paths[prepared])['markets']['US']
        cohorts[name]=dict(market='US',prepared_input=prepared,score_policy='combined',budget=1.,top_k=10,
            start=start,end=end,replay_split=split,capital=10000,
            decisions=len(item['calendars']['monthly']['decisions']),policies=['full','constant','adaptive'])
    save(HERE/'protocol.json',dict(version=HERE.name,frozen_at=datetime.now(timezone.utc).isoformat(),
        frozen_before_new_accounts=True,prior_baseline_and_other_cohort_results_seen=True,
        owning_native_version='local0.1.18',head='915f2713e2d5476a26663c69f32c5a9a1d4bea64',
        inputs={k:dict(path=v,sha256=sha(v)) for k,v in paths.items()},cohorts=cohorts,
        references=old['references'],policies=old['policies'],variance=old['variance'],
        costs=['standard','stress'],claim_scenarios=['zero'],native_account_horizons=['monthly'],
        replacement_limit=1,policy_overrides={},
        economic=dict(controls=['full','constant'],strictly_positive_cagr_delta=True,drawdown_no_worse_than_control=True,
            require_both_costs=True,require_both_windows=True,
            lower_drawdown_than_SPY_is_separate_goal_check=True),
        contract='Original December2020 fixed505 cohort; unchanged three-factor scores, fallback, costs and native cash settlement. All account cash dividends excluded, retained noncash/principal events.',
        risk_input='Reuse existing admitted SPY total_return-compatible feature proxy; this is a risk feature, not dividend cash credited to accounts',
        limitations=['Conditional source prices and units, not independently certified PIT data',
            'Previously observed histories and prior risk-budget study failures; no fresh OOS',
            'Local unlevered half-mix risk overlay, not exact Moreira-Muir paper return reproduction',
            'Full-budget replicas must reconcile with sealed baselines before overlay conclusions',
            'Do not select parameters, flip factors or choose later winning price arm after observing outcomes'],
        full_universe_dividend_backfill=False,HTTP_requests=0,independent_oos=False,production_eligible=False))
    save(HERE/'freeze_receipt.json',dict(protocol_sha256=sha(HERE/'protocol.json'),before_budget_calculation=True,before_new_accounts=True))
    print('FROZEN unchanged existing risk rule;2 windows x3 budgets x2 costs=12 native accounts')


if __name__=='__main__':main()
