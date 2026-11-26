"""Read-only hash verification of completed native risk research."""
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
    assert s['actual_native_accounts']==s['actual_initial_bench_rows']==12
    assert s['full_baseline_replicas']==4 and s['disabled_local_clones']==18
    assert s['checkpoint_complete'] and not s['broader_goal_complete']
    assert not s['frozen_joint_economic_gate_passed'] and not s['production_eligible']
    print('VERIFIED',len(s['files']),'files,',len(s['immutable_references']),'sources;12 native accounts/benches;goal incomplete')


if __name__=='__main__':main()
