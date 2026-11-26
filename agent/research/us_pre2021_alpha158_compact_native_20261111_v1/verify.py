"""Read-only source and evidence integrity check, not research approval."""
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
    assert s['native_attempts']==8 and s['actual_successful_native_accounts']==s['actual_initial_bench_rows']==4 and s['failed_unknown_return_accounts']==4
    assert s['native_factor_analysis_calls']==s['independent_spearman_checks']==90 and s['targeted_tests_passed']==59
    assert s['candidate_rejected_for_prediction'] and not s['historical_candidate_economic_evidence_complete']
    assert s['disabled_isolated_clones']==32 and s['new_market_requests']==s['new_dividend_requests']==s['new_event_requests']==0
    print('VERIFIED',len(s['files']),'files,',len(s['immutable_references']),'refs;4 native benches;4 UNKNOWN failures;90 diagnostics;59 tests')

if __name__=='__main__':main()
