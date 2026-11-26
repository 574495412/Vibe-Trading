"""Read-only source and native-evidence integrity check."""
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
    assert s['native_attempts']==s['actual_successful_native_accounts']==s['actual_initial_bench_rows']==16
    assert s['failed_unknown_accounts']==0 and s['exact_baseline_replicas']==4 and s['targeted_native_tests_passed']==24
    assert s['retry_fills_individually_verified']==1170 and s['retry_open_state_checks']==953 and s['disabled_isolated_clones']==22
    assert not any(s['candidate_execution_gate'].values()) and s['all_terminal_books_flat']
    assert s['new_market_requests']==s['new_dividend_requests']==s['new_event_requests']==0
    print('VERIFIED',len(s['files']),'files,',len(s['immutable_references']),'refs;16 native benches;4 exact baseline paths;24 tests;no new data')

if __name__=='__main__':main()
