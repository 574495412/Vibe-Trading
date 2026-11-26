"""Read-only integrity check without treating failed paths as successful runs."""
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
    assert s['native_attempts']==8 and s['actual_successful_native_accounts']==s['actual_initial_bench_rows']==6
    assert s['failed_unknown_return_accounts']==2 and not s['all_planned_accounts_successful']
    assert s['native_factor_analysis_calls']==18 and s['exact_baseline_replicas']==4 and s['disabled_local_clones']==14
    assert s['checkpoint_complete'] and not s['broader_goal_complete'] and not s['production_eligible']
    assert not s['historical_economic_evidence_complete'] and s['candidate_rejected']
    print('VERIFIED',len(s['files']),'files,',len(s['immutable_references']),'sources;6 native benches and2 UNKNOWN failures;goal incomplete')


if __name__=='__main__':main()
