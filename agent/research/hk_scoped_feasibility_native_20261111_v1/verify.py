"""Read-only integrity verification of the completed research checkpoint."""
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
    assert s['primary_complete_native_accounts']==s['primary_actual_initial_benches']==24
    assert s['actual_native_benches_total']==25 and s['targeted_tests_passed']==40 and s['disabled_local_research_clones']==29
    assert s['new_market_requests']==s['new_dividend_requests']==0
    print('VERIFIED',len(s['files']),'files,',len(s['immutable_references']),'refs;24 primary+1 smoke benches;zero new market/dividend requests')

if __name__=='__main__':main()
