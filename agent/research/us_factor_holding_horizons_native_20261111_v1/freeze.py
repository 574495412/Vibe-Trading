"""Freeze horizon diagnosis before native factor outcomes; no new strategy."""
from datetime import datetime,timezone
from pathlib import Path
from common import HERE,ROOT,STUDIES,read,save,sha


def main():
    assert not (HERE/'protocol.json').exists()
    parent=STUDIES/'us_pre2021_alpha158_compact_native_20261111_v1';old=read(parent/'protocol.json')
    inputs={'parent_protocol':parent/'protocol.json','parent_results':parent/'results.json',
        'native_metrics':ROOT/'agent/backtest/metrics.py','old_metrics':HERE/'runtime/owner_before/metrics.py',
        'native_factor_analysis':ROOT/'agent/src/tools/factor_analysis_tool.py','native_factor_math':ROOT/'agent/src/factors/factor_analysis_core.py','native_registry':ROOT/'agent/src/factors/registry.py',
        'old_report_correction':parent/'next_research.json'}
    cohorts={}
    for cohort in ['early','later']:
        inputs[cohort+'_prepared']=parent/'runtime'/f'inputs_{cohort}/prepared.json'
        inputs[cohort+'_accounts']=parent/'runtime'/f'accounts_{cohort}_v1/per_account_audits.json'
        root=Path(old['panel_directories'][cohort+'_panels'])
        for name in ['raw_momentum','raw_acceleration','raw_filing','combined','acceleration','diagnostics/all/returns']:
            inputs[cohort+'_'+name]=root/(name+'.csv')
        rules=dict(old['cohorts'][cohort]);rules.update(policies=['full']);cohorts[cohort]=rules
    for name in ['run_native.py','signal_engine.py','audit_cash.py','target_audit.py','labels.py','prepare.py','test_labels.py']:inputs[name]=HERE/name
    factor_ids=old['factor_ids'][:3]
    for name in factor_ids:
        inputs[name]=ROOT/'agent/src/factors/zoo/core'/(name.removeprefix('core_')+'.py')
    save(HERE/'protocol.json',dict(version=HERE.name,frozen_at=datetime.now(timezone.utc).isoformat(),before_new_horizon_diagnostics=True,before_native_metric_replays=True,
        inputs={k:dict(path=str(v),sha256=sha(v)) for k,v in inputs.items()},cohorts=cohorts,
        factor_ids=factor_ids,score_names=['raw_momentum','raw_acceleration','raw_filing','price','full','full_filing_known'],
        horizons_calendar_months=[1,3,6],phase_rule='All H fixed offsets anchored at each original first decision. Dates in a phase spaced H months; no overlapping forward return intervals within a phase; never choose a best phase.',
        label_rule='Compound exactly H original consecutive one-month publisher-reference labels; all months required. Exclude last H-1 immature decisions. Never extend early labels into the later window.',
        native_group_contract='Call factor_analysis separately for each nonoverlapping phase; never compound overlapping multi-month labels as one monthly equity curve. Group curves are gross predictive diagnostics, not funded native accounts.',
        primary='Full original blend at phase0 for each horizon and window; all other phases and components are robustness/descriptive evidence, not new selection or weights',
        predictive_gate=dict(ic_mean_gt=.03,ir_gt=.5,positive_ratio_gt=.55,minimum_per_phase_observations=12,all_phases_both_windows_required_for_horizon_qualification=True),
        no_rescue='Prior Alpha158 and Ridge failures retained. This is diagnosis of original factors, not a relabelled successful test of a rejected learner.',
        policies={'full':'Unchanged original three-factor monthly Top10 dropout1 native control, new explicit duration reporting only'},
        policy_overrides={},costs=['standard','stress'],claim_scenarios=['zero'],native_account_horizons=['monthly'],replacement_limit=1,
        references=old['references'],limitations=['Existing505 fixed2020 cohort and observed data, not independent OOS','Conditional publisher labels may include adjustments excluded from cash-dividend-free accounts; label prediction is not net performance',
            'Future missingness/terminal censoring conditions label availability; no actual portfolio universe is inferred from future returns','Long horizons have few independent time blocks; pooled overlapping IC moments are descriptive only',
            'Calendar clock average uses TradeRecord first-entry time; bar age may be quantity weighted and repeated partial exits count separately','Prior125-140calendar-day statement was a misreading of a legacy bar field; historical files are preserved'],
        native_metric_change='Preserve avg_holding_days alias unchanged; add explicit avg_holding_bars, avg_holding_calendar_days, valid-clock count. No economic behavior changes.',
        new_market_requests=0,new_dividend_requests=0,new_event_requests=0,new_source_downloads=0,independent_oos=False,production_eligible=False))
    save(HERE/'freeze_receipt.json',dict(protocol_sha256=sha(HERE/'protocol.json'),new_native_factor_calls_planned=120,new_native_account_replays=4,new_alpha_candidates=0,before_new_horizon_diagnostics=True))
    print('FROZEN3 horizons x all phases x6 scores x2 windows =120 native calls;4 unchanged native account replays')

if __name__=='__main__':main()
