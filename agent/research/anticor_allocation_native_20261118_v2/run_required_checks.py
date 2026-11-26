"""Capture actual pytest completion before any new native economic accounts."""
import os, subprocess, sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from common import HERE, ROOT, save, sha


def main():
    assert not (HERE / 'test_receipt.json').exists()
    xml = HERE / 'tests_required.xml'
    paths = ['agent/tests/test_anticor_allocation.py', 'agent/tests/test_anticor_inputs.py', 'agent/tests/test_anticor_stable_allocation.py']
    command = [sys.executable, '-m', 'pytest', '-q', *paths, f'--junitxml={xml}']
    with (HERE / 'tests_required.log').open('w') as stream:
        result = subprocess.run(command, cwd=ROOT, env={**os.environ, 'PYTHONPATH': str(ROOT/'agent')},
                                stdout=stream, stderr=subprocess.STDOUT)
    tree = ET.parse(xml).getroot()
    suites = list(tree.iter('testsuite'))
    counts = {name: sum(int(s.get(name, 0)) for s in suites)
              for name in ['tests', 'failures', 'errors', 'skipped']}
    owners = paths + ['agent/src/quantlib/anticor_allocation.py', 'agent/src/quantlib/anticor_allocation.md',
                      'agent/backtest/loaders/anticor_inputs.py', 'agent/backtest/loaders/anticor_inputs.md', 'agent/src/quantlib/anticor_stable_allocation.py', 'agent/src/quantlib/anticor_stable_allocation.md']
    save(HERE / 'test_receipt.json', dict(
        recorded_at=datetime.now(timezone.utc).isoformat(), actual_exit_code=result.returncode,
        command=command, distinct_tests=counts['tests'], failed=counts['failures'],
        errors=counts['errors'], skipped=counts['skipped'],
        owner_sha256={str(ROOT/p): sha(ROOT/p) for p in owners},
        before_real_native_accounts=True))
    assert result.returncode == counts['failures'] == counts['errors'] == counts['skipped'] == 0
    print('ANTICOR_REQUIRED_CHECKS', counts, flush=True)


if __name__ == '__main__':
    main()
