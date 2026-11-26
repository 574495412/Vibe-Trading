"""Verify sealed native evidence without rewriting results or touching a service."""
from pathlib import Path
import hashlib
from common import HERE,read


def main():
    completed=read(HERE/'completion.json');cache={}
    def digest(path):
        stat=Path(path).stat();key=(stat.st_dev,stat.st_ino,stat.st_size,stat.st_mtime_ns)
        if key not in cache:cache[key]=hashlib.sha256(Path(path).read_bytes()).hexdigest()
        return cache[key]
    for path,expected in completed['files'].items():assert digest(HERE/path)==expected,path
    for path,expected in completed['immutable_references'].items():assert digest(path)==expected,path
    assert completed['actual_native_accounts']==completed['actual_bench_rows']==8
    assert completed['actual_factor_analysis_calls']==36 and completed['checkpoint_complete']
    assert not completed['broader_goal_complete'] and not completed['predictive_gate_passed'] and not completed['production_eligible']
    print('VERIFIED',len(completed['files']),'files and',len(completed['immutable_references']),'sources;native8 benches and36 diagnostics;no overall completion claim')


if __name__=='__main__':main()
