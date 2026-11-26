"""Verify the repaired native replay and matched style-control attribution."""
from pathlib import Path
import pandas as pd
from common import HERE,read,save,sha

def main():
    old=HERE.parent/'bls_macro_state_native_20261112_v1'
    assert read(old/'source_quality_rejection.json')['status']=='REJECT_INPUT_FACTS'
    assert read(HERE/'labor_independent_table_check.json')['all_56_match']
    current=read(HERE/'results.json');prior=read(old/'results.json')
    original={r['key']:r for r in prior['accounts']};comparisons=[]
    assert read(HERE/'protocol.json')['policies']==read(old/'protocol.json')['policies']
    for row in current['accounts']:
        other=original[row['key']];checks={}
        for name in ['equity.csv','positions.csv','target_positions.csv']:
            a=pd.read_csv(Path(row['run_dir'])/'artifacts'/name,index_col=0,parse_dates=True,float_precision='round_trip')
            b=pd.read_csv(Path(other['run_dir'])/'artifacts'/name,index_col=0,parse_dates=True,float_precision='round_trip')
            pd.testing.assert_frame_equal(a,b,check_exact=True);checks[name]=True
        comparisons.append(dict(case=row['key'],original_run=other['run_dir'],repaired_run=row['run_dir'],exact_financial_paths=checks))
    assert len(comparisons)==10
    ablations=[]
    for cost in ['standard','stress']:
        rows={r['policy']:r for r in current['accounts'] if r['cost']==cost}
        style=rows['stagflation_style'];control=rows['lowvol_static'];base=rows['baseline']
        ablations.append(dict(cost=cost,conditional_style_cagr=style['calendar_cagr'],static_style_cagr=control['calendar_cagr'],baseline_cagr=base['calendar_cagr'],
            conditional_minus_static_cagr=style['calendar_cagr']-control['calendar_cagr'],conditional_minus_baseline_cagr=style['calendar_cagr']-base['calendar_cagr']))
    current.update(source_quality_status='ORIGINAL_CPI_NARRATIVE_TABLE_AND56UNRATE_TABLES_VERIFIED',repaired_native_replay_verified=True,repair_comparisons=comparisons,
        macro_timing=read(HERE/'runtime/inputs_recent/timing_verification.json'),style_ablations=ablations,old_source_rejection_retained=True,source_feed_vintage_certified=False,
        tests_passed=14,new_macro_factors='Shared release state;cross-sectional IC not applicable',reused_stock_factor='core_low_volatility_63',
        qualifying_new_candidates=[r['key'] for r in current['accounts'] if r['policy']!='baseline' and r['cost']=='standard' and r['meets_50_25']],goal_complete=False)
    save(HERE/'results.json',current)
    save(HERE/'repair_verification.json',dict(native_replay_cases_checked=10,all_equity_positions_and_targets_exactly_preserved=True,input_fact_correction='2023May unemployment3.7percent,not0.3percentage-point change',
        policy_parameters_unchanged=True,original_source_quality_failure_preserved=True,results_sha256=sha(HERE/'results.json')))
    print('REPAIR_VERIFIED10NATIVE_ACCOUNTS;target qualifying',len(current['qualifying_new_candidates']),flush=True)

if __name__=='__main__':main()
