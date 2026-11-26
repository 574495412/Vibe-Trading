"""Read-only integrity check; correctness is distinct from factor validity."""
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
    assert s['actual_native_attempts']==s['actual_complete_native_accounts']==s['actual_initial_bench_rows']==12
    assert s['unknown_return_accounts']==0 and s['exact_original_baseline_replicas']==4 and s['distinct_complete_financial_paths']==8
    assert s['native_factor_analysis_calls']==32 and s['annual_fit_oracle_evaluations']==3909 and s['targeted_tests_passed']==14 and s['disabled_isolated_clones']==20
    assert s['candidate_rejected'] and not s['economic_gate'] and not s['predictive_gate']
    assert s['new_market_requests']==s['new_dividend_requests']==s['new_event_requests']==0
    print('VERIFIED',len(s['files']),'files,',len(s['immutable_references']),'refs;12 native benches;32 diagnostics;14 tests;zero new market/dividend/event data')

if __name__=='__main__':main()
