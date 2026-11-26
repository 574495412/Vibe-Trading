"""Capture actual subprocess completion; never computes portfolio performance."""
import os,subprocess,sys,time
from datetime import datetime,timezone
from common import HERE,ROOT,read,save,sha

def main():
    key,script,*arguments=sys.argv[1:]
    receipts=read(HERE/'process_receipts.json') if (HERE/'process_receipts.json').exists() else {}
    assert key not in receipts,('phase already recorded',key)
    command=[sys.executable,str(HERE/script),*arguments]
    log=HERE/(key+'.log');started=datetime.now(timezone.utc).isoformat();clock=time.monotonic()
    with log.open('x') as stream:
        process=subprocess.Popen(command,cwd=ROOT,env={**os.environ,'PYTHONPATH':str(ROOT/'agent')},stdout=stream,stderr=subprocess.STDOUT)
        code=process.wait()
    receipts[key]=dict(command=command,actual_pid=process.pid,started_at=started,
        completed_at=datetime.now(timezone.utc).isoformat(),actual_exit_code=code,
        elapsed_seconds=time.monotonic()-clock,log_sha256=sha(log))
    save(HERE/'process_receipts.json',receipts)
    print('PHASE_TERMINAL',key,code,flush=True)
    raise SystemExit(code)

if __name__=='__main__':main()
