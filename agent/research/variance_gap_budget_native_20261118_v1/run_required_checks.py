"""Actual required input, source-clock and funded-selector validation."""
import os, subprocess, sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from common import HERE, ROOT, save, sha


def main():
    assert not (HERE/'test_receipt.json').exists()
    paths = ['agent/tests/test_monthly_variance_gap.py', str(HERE/'test_signal_engine.py')]
    command = [sys.executable, '-m', 'pytest', '-q', *paths, f'--junitxml={HERE/"tests_required.xml"}']
    with (HERE/'tests_required.log').open('w') as stream:
        result = subprocess.run(command, cwd=ROOT,
            env={**os.environ,'PYTHONPATH':str(ROOT/'agent')},
            stdout=stream, stderr=subprocess.STDOUT)
    suites = list(ET.parse(HERE/'tests_required.xml').getroot().iter('testsuite'))
    counts = {key: sum(int(s.get(key,0)) for s in suites)
              for key in ['tests','failures','errors','skipped']}
    owners = [ROOT/'agent/backtest/loaders/monthly_variance_gap.py',
              ROOT/'agent/backtest/loaders/monthly_variance_gap.md',
              ROOT/'agent/tests/test_monthly_variance_gap.py',
              HERE/'signal_engine.py', HERE/'test_signal_engine.py']
    save(HERE/'test_receipt.json', dict(recorded_at=datetime.now(timezone.utc).isoformat(),
        actual_exit_code=result.returncode, command=command, counts=counts,
        owner_sha256={str(q):sha(q) for q in owners}, before_actual_gap_states_or_accounts=True))
    assert result.returncode == counts['failures'] == counts['errors'] == counts['skipped'] == 0
    print('VARIANCE_GAP_REQUIRED_CHECKS', counts, flush=True)


if __name__ == '__main__':
    main()
