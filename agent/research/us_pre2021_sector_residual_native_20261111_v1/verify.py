"""Read-only integrity verification."""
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
    assert s['actual_native_accounts']==s['actual_initial_bench_rows']==8 and s['native_factor_analysis_calls']==16
    assert s['exact_baseline_replicas']==4 and s['disabled_local_clones']==14
    assert s['checkpoint_complete'] and not s['broader_goal_complete']
    assert not s['predictive_gate_passed'] and not s['production_eligible']
    print('VERIFIED',len(s['files']),'files,',len(s['immutable_references']),'sources;8 native accounts/benches;16 diagnostics;goal incomplete')


if __name__=='__main__':main()
