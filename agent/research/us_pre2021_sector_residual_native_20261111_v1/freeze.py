"""One sector-residual hypothesis, fixed before scores or account outcomes."""
from datetime import datetime,timezone
from common import HERE,ROOT,STUDIES,read,save,sha


def main():
    assert not (HERE/'protocol.json').exists()
    owner=STUDIES/'equity_variance_budget_native_20261111_v1'
    early=STUDIES/'us_pre2021_multifactor_native_20261111_v1'
    later=STUDIES/'us_pre2021_later_validation_20261111_v1'
    paths={'early_prepared':early/'runtime/inputs_price_return_split/prepared.json',
        'later_prepared':later/'runtime/inputs_account_v2/prepared.json',
        'early_accounts':early/'account_verification.json','later_accounts':later/'verification.json',
        'early_seal':early/'completion.json','later_seal':later/'completion.json',
        'sectors':STUDIES/'us_pre2021_universe_inputs_20261111_v1/members.json',
        'source_review':HERE/'sources.json','native_neutralization':ROOT/'agent/src/quantlib/neutralization.py',
        'native_factor_analysis':ROOT/'agent/src/tools/factor_analysis_tool.py',
        'native_registry':ROOT/'agent/src/factors/registry.py','lifecycle_owner':owner/'run_native.py'}
    # Native orchestration only: the stock score field varies by policy.
    text=(owner/'run_native.py').read_text()
    old='f"score_{horizon}_{prepared[\'score_policy\']}"'
    new='f"score_{horizon}_{policy}"'
    assert text.count(old)==1
    (HERE/'run_native.py').write_text(text.replace(old,new))
    for name in ['signal_engine.py','audit_cash.py']:(HERE/name).write_bytes((owner/name).read_bytes())
    text=(owner/'target_audit.py').read_text()
    old='f"score_{row[\'horizon\']}_{prepared[\'score_policy\']}"'
    new='f"score_{row[\'horizon\']}_{row[\'policy\']}"'
    assert text.count(old)==1
    (HERE/'target_audit.py').write_text(text.replace(old,new))
    (HERE/'close_research_artifacts.py').write_bytes((later/'close_research_artifacts.py').read_bytes())
    for name in ['run_native.py','signal_engine.py','audit_cash.py','target_audit.py']:
        paths['current_'+name]=HERE/name
    sources=read(HERE/'sources.json')
    for i,row in enumerate(sources['files']):
        assert sha(row['path'])==row['sha256'];paths['github_'+str(i)]=row['path']
    cohorts={}
    for cohort,prepared,start,end,split in [
        ('early','early_prepared','2021-01-04','2022-12-30','2022-01-01'),
        ('later','later_prepared','2023-01-03','2026-09-30','2025-01-01')]:
        n=len(read(paths[prepared])['markets']['US']['calendars']['monthly']['decisions'])
        cohorts[cohort]=dict(market='US',prepared_input=prepared,start=start,end=end,replay_split=split,
            top_k=10,budget=1.,capital=10000,decisions=n,policies=['full','residual'])
    save(HERE/'protocol.json',dict(version=HERE.name,frozen_at=datetime.now(timezone.utc).isoformat(),
        frozen_before_scores_and_accounts=True,cohorts=cohorts,
        inputs={k:dict(path=str(v),sha256=sha(v)) for k,v in paths.items()},
        policies={'full':'Unchanged original three-factor composite and missing-filing fallback',
            'residual':'OLS residual of original composite against intercept and fixed2020 sector dummies at each decision, no standardization; same Top10 holdings/dropout selector'},
        transform=dict(owner='src.quantlib.neutralization.neutralize_factor',method='ols',standardize=False,
            categorical_controls=['fixed2020_sector'],control_selection='explicit',
            min_observations=10,min_residual_dof=2,
            no_future_classification=True,no_forward_return_input=True,
            missing='Preserve missing score/classification; fail if residual eligibility differs from full baseline'),
        references=[sources['files'][0]['url']],source_license='Apache-2.0',
        source_difference='Alphalens group_adjust additionally equalizes group gross weights in a long-short factor portfolio. This experiment reuses only the group-demeaning idea via native OLS, then long-only Top10; portfolio sector neutrality is not asserted.',
        factor_ids=['core_momentum_252_21','core_momentum_acceleration_231_21','core_filing_response_excess_return'],
        costs=['standard','stress'],claim_scenarios=['zero'],native_account_horizons=['monthly'],replacement_limit=1,policy_overrides={},
        primary_predictive_gate=dict(ic_mean_gt=.03,ir_gt=.5,positive_ratio_gt=.55),
        economic=dict(cagr_above_full=True,drawdown_no_worse_than_full=True,require_both_costs=True,require_both_windows=True,
            separate_goal_checks=['CAGR >=15%','maximum drawdown <=20%','comparison to independent same-contract SPY']),
        cash_dividends='Excluded uniformly from stock and independent SPY native accounts',
        limitations=['Previously observed fixed original505 histories; not independent OOS',
            'Static December2020 sector membership is a frozen descriptive control; later sector changes are not reconstructed',
            'Conditional publisher features and nominal quote units, not independently certified PIT data',
            'Score residualization does not force long-only portfolio sector weights or remove within-sector correlations',
            'No new factor direction, composite weights, holding count, replacement budget or exposure adjustment'],
        exact_full_baseline_parity_required=True,source_HTTP_requests=3,new_market_data_requests=0,
        full_universe_dividend_backfill=False,independent_oos=False,production_eligible=False))
    save(HERE/'freeze_receipt.json',dict(protocol_sha256=sha(HERE/'protocol.json'),before_transform=True,before_accounts=True))
    print('FROZEN1 sector-residual hypothesis;2 windows x2 policies x2 costs=8 native accounts')


if __name__=='__main__':main()
