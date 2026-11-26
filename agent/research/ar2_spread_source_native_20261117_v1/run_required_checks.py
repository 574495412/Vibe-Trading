"""Record real required tests before source features or economic diagnostics."""
import os, subprocess, sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from common import HERE, ROOT, read, save, sha


def main():
    assert not (HERE/'test_receipt.json').exists()
    paths = ['agent/tests/test_ar2_spread.py', 'agent/tests/test_ar2_registry.py',
             'agent/tests/factors/test_core_registry.py']
    command = [sys.executable, '-m', 'pytest', '-q', *paths,
               f'--junitxml={HERE / "tests_required.xml"}']
    with (HERE/'tests_required.log').open('w') as stream:
        result = subprocess.run(command, cwd=ROOT,
            env={**os.environ, 'PYTHONPATH': str(ROOT/'agent')},
            stdout=stream, stderr=subprocess.STDOUT)
    root = ET.parse(HERE/'tests_required.xml').getroot()
    suites = list(root.iter('testsuite'))
    counts = {key: sum(int(s.get(key, 0)) for s in suites)
              for key in ['tests', 'failures', 'errors', 'skipped']}
    owners = paths + ['agent/backtest/loaders/ar2_spread.py', 'agent/backtest/loaders/ar2_spread.md',
                      'agent/src/factors/zoo/core/equity_neg_ar2_spread_month.py']
    save(HERE/'test_receipt.json', dict(recorded_at=datetime.now(timezone.utc).isoformat(),
        actual_exit_code=result.returncode, command=command, counts=counts,
        owner_sha256={str(ROOT/q): sha(ROOT/q) for q in owners},
        before_actual_features_FA_or_accounts=True))
    assert result.returncode == counts['failures'] == counts['errors'] == counts['skipped'] == 0
    print('AR2_REQUIRED_CHECKS', counts, flush=True)


if __name__ == '__main__':
    main()
