"""Exit-code/XML/hash-backed pre-account receipt;does not launch accounts."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,subprocess,sys
import xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
TESTS=['test_us_quote_reference.py','test_cash_unit_known_cash_merger.py','test_known_cash_merger.py','test_turtle_system2.py',
    'test_cash_unit_orders.py','test_cash_unit_journal_storage.py','test_cash_day_buy_stop.py',
    'test_cash_day_orders.py','test_cash_day_open.py','test_cash_day_integral_split.py','test_global_equity_engine.py']
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def main():
    target=HERE/'preflight_receipt.json';xml=HERE/'required_checks.xml';log=HERE/'required_checks.log'
    assert not target.exists()and not xml.exists()and not log.exists()
    paths=[ROOT/'agent/tests'/p for p in TESTS]+[ROOT/'agent/backtest/engines'/p for p in ['cash_day_orders.py','cash_unit_orders.py','us_cash_account.py','known_cash_merger.py']]+[ROOT/'agent/backtest/loaders/us_quote_reference.py',ROOT/'agent/src/quantlib/turtle_system2.py']
    hashes={str(p):sha(p)for p in paths}
    command=[sys.executable,'-m','pytest',*[str(ROOT/'agent/tests'/p)for p in TESTS],'-q','--junitxml='+str(xml)]
    with log.open('w')as stream:result=subprocess.run(command,cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT,check=False)
    counts=dict(tests=0,failures=0,errors=0,skipped=0)
    if xml.exists():
        tree=ET.parse(xml)
        for suite in tree.findall('.//testsuite'):
            for key in counts:counts[key]+=int(suite.attrib.get(key,0))
    unchanged=all(sha(p)==h for p,h in hashes.items())
    passed=result.returncode==0 and counts==dict(tests=237,failures=0,errors=0,skipped=0)and unchanged
    receipt=dict(status='passed'if passed else'failed',phase='Before new feature generation and all new native accounts',recorded_at=datetime.now(timezone.utc).isoformat(),actual_exit_code=result.returncode,JUnit_counts=counts,source_hashes=hashes,inputs_unchanged_during_checks=unchanged,xml_sha256=sha(xml)if xml.exists()else None,log_sha256=sha(log),original_prior_study_launch_error_retained=True,new_native_accounts_launched=0)
    target.write_text(json.dumps(receipt,indent=2,allow_nan=False)+'\n');print(json.dumps({k:receipt[k]for k in ['status','phase','actual_exit_code','JUnit_counts']}),flush=True)
    if not passed:raise SystemExit(1)

if __name__=='__main__':main()
