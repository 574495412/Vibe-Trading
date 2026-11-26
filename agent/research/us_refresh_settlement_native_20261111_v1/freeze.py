"""Freeze a two-by-two execution-policy study before new account outcomes."""
from pathlib import Path
from datetime import datetime,timezone
from common import HERE,ROOT,STUDIES,read,save,sha


def main():
    assert not (HERE/'protocol.json').exists()
    parent=STUDIES/'us_factor_holding_horizons_native_20261111_v1';old=read(parent/'protocol.json')
    inputs={'parent_protocol':parent/'protocol.json','parent_results':parent/'results.json','parent_seal':parent/'completion.json','prior_plan':parent/'next_research.json',
        'native_retry':ROOT/'agent/backtest/engines/cash_rebalance_retry.py','native_base':ROOT/'agent/backtest/engines/base.py','native_cash':ROOT/'agent/backtest/engines/us_cash_account.py',
        'retry_audit_source':STUDIES/'crypto_equity_execution_interactions_20261110_v26/retry_audit.py',
        'five_session_reference':STUDIES/'crypto_equity_settlement_20261110_v3/protocol.json',
        'sources':HERE/'sources.json'}
    src=read(HERE/'sources.json')
    for i,x in enumerate(src['files']):assert sha(x['path'])==x['sha256'];inputs['upstream_'+str(i)]=x['path']
    policies={};overrides={}
    for drop in [1,10]:
        for retry in [0,5]:
            name=f'drop{drop}_retry{retry}';policies[name]=f'Original three-factor score; monthly Top10 maximum{drop} elective replacements, native settlement buy retry{retry} subsequent sessions'
            overrides[name]=dict(n_drop=drop,retry_sessions=retry)
    cohorts={}
    for cohort in ['early','later']:
        inputs[cohort+'_prepared']=parent/'runtime'/f'inputs_{cohort}/prepared.json'
        inputs[cohort+'_accounts']=parent/'runtime'/f'accounts_{cohort}_v1/per_account_audits.json'
        inputs[cohort+'_factor_receipts']=parent/'runtime'/f'inputs_{cohort}/factor_receipts.json'
        rules=dict(old['cohorts'][cohort]);rules.update(policies=list(policies));cohorts[cohort]=rules
    for name in ['run_native.py','signal_engine.py','audit_cash.py','target_audit.py','retry_audit.py','prepare.py']:inputs[name]=HERE/name
    save(HERE/'protocol.json',dict(version=HERE.name,frozen_at=datetime.now(timezone.utc).isoformat(),before_new_account_outcomes=True,cohorts=cohorts,
        inputs={k:dict(path=str(v),sha256=sha(v)) for k,v in inputs.items()},policies=policies,policy_overrides=overrides,
        factor_ids=old['factor_ids'],costs=['standard','stress'],claim_scenarios=['zero'],native_account_horizons=['monthly'],
        references=[src['files'][0]['url']],replacement_limit='Per-arm n_drop;forced ineligibility separate',
        economic=dict(control='drop1_retry0',candidates=['drop1_retry5','drop10_retry0','drop10_retry5'],
            require_higher_CAGR=True,require_drawdown_no_worse=True,both_costs_both_windows_required=True,
            incomplete_returns='UNKNOWN, never failed-prefix or zero',compare_matched_independent_SPY=True),
        execution='Use only native CashRebalanceRetryMixin, SignalEngine and actual funded holdings. Five-session bound inherited unchanged; full refresh selects currently highest10, not forced liquidation of still-Top10 names.',
        invariants=['Every arm reads exact same score_monthly_full on original monthly decision calendar','Same505 intake, cash-dividend-free account, cash capital, units, fee/slippage and company-event contract',
            'Retry only reprices original bounded buy intent at later observed opens; no additional reductions, alpha recomputation or unlimited daily drift rebalance','No selection from forward labels or account returns; unchanged factor prediction failures remain'],
        limitations=old['limitations']+['Execution policy study, not a new economic alpha or Qlib portfolio reproduction','Histories and related prior studies observed, not independent OOS','US current daily quote capacity not certified; native unknown held events remain failures'],
        new_factor_diagnostics=0,reused_phase_native_factor_diagnostics=120,source_HTTP_requests=1,new_market_requests=0,new_dividend_requests=0,new_event_requests=0,independent_oos=False,production_eligible=False))
    save(HERE/'freeze_receipt.json',dict(protocol_sha256=sha(HERE/'protocol.json'),before_account_outcomes=True,native_attempts_planned=16,factorial_arms=4,hyperparameter_search=False))
    print('FROZEN4 execution arms x2 windows x2 costs=16 native accounts;no factor/weight/label change')

if __name__=='__main__':main()
