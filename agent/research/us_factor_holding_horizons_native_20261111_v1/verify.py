"""Read-only evidence verification, not investment or deployment approval."""
from pathlib import Path
import hashlib
from common import HERE,read


def main():
    s=read(HERE/'completion.json');cache={}
    def digest(path):
        st=Path(path).stat();k=(st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns)
        if k not in cache:cache[k]=hashlib.sha256(Path(path).read_bytes()).hexdigest()
        return cache[k]
    for p,h in s['files'].items():assert digest(HERE/p)==h,p
    for p,h in s['immutable_references'].items():assert digest(p)==h,p
    assert s['checkpoint_complete'] and not s['broader_goal_complete'] and not s['production_eligible']
    assert s['native_factor_analysis_calls']==s['independent_IC_checks']==s['independent_group_curve_checks']==120
    assert s['actual_native_account_replays']==s['actual_initial_bench_rows']==s['exact_baseline_replicas']==4
    assert s['new_alpha_candidates']==0 and s['one_month_diagnostic_replicas']==10 and s['targeted_tests_passed']==100
    assert s['disabled_isolated_clones']==10 and s['legacy_duration_alias_preserved'] and s['all_legacy_metrics_exact']
    assert s['new_market_requests']==s['new_dividend_requests']==s['new_event_requests']==s['new_source_downloads']==0
    print('VERIFIED',len(s['files']),'files,',len(s['immutable_references']),'refs;120 diagnostics;4 native baseline replicas;100 tests;no new data')

if __name__=='__main__':main()
