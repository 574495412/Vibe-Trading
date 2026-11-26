"""Read-only verification of native evidence integrity."""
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
    assert s['primary_actual_initial_benches']==s['primary_complete_native_accounts']==24
    assert s['actual_native_benches_total']==25 and s['targeted_tests_passed']==61 and s['disabled_local_research_clones']==31
    assert s['claim_scenario_identical_path_pairs']==12 and s['stock_historical_prefix_replicas']==4
    assert s['checkpoint_complete'] and not s['broader_goal_complete'] and not s['production_eligible']
    assert not any(s['candidate_gate'].values()) and s['new_dividend_requests']==0
    print('VERIFIED',len(s['files']),'files,',len(s['immutable_references']),'sources;24 primary+1 smoke native benches;goal incomplete')


if __name__=='__main__':main()
