"""Read-only evidence integrity verification."""
from pathlib import Path
import hashlib
from common import HERE,read


def main():
    s=read(HERE/'completion.json');cache={}
    def digest(path):
        stat=Path(path).stat();key=(stat.st_dev,stat.st_ino,stat.st_size,stat.st_mtime_ns)
        if key not in cache:cache[key]=hashlib.sha256(Path(path).read_bytes()).hexdigest()
        return cache[key]
    for p,h in s['files'].items():assert digest(HERE/p)==h,p
    for p,h in s['immutable_references'].items():assert digest(p)==h,p
    assert s['actual_final_native_accounts']==s['actual_final_bench_rows']==8
    assert s['final_factor_analysis_calls']==30 and s['total_factor_calls_including_pre_repair']==60
    assert s['checkpoint_complete'] and not s['broader_goal_complete']
    assert not s['predictive_gate_passed'] and not s['production_eligible']
    assert s['HTTP_requests']==s['orders_submitted']==s['services_changed']==0
    print('VERIFIED',len(s['files']),'files,',len(s['immutable_references']),'sources;8 native accounts/benches,30 final diagnostics;goal incomplete')


if __name__=='__main__':main()
