"""Pin source, data and native code before the medium-run reversal exposure."""
from datetime import datetime, timezone
from pathlib import Path
import shutil
from common import HERE, ROOT, read, save, sha


def main():
    assert not (HERE / 'runtime').exists() and not (HERE / 'implementation_freeze.json').exists()
    assert '34 passed' in (HERE / 'tests_final.log').read_text()
    p = read(HERE / 'research_protocol.json')
    prior = Path(p['inputs']['prior_input_manifest'])
    for relative, digest in read(prior)['files'].items():
        assert sha(prior.parent / relative) == digest, relative
    deps = {path: sha(path) for path in p['inputs'].values()}
    for path in (HERE / 'references').iterdir():
        deps[str(path)] = sha(path)
    owners = [ROOT / name for name in ['agent/backtest/loaders/lagged_reversal_inputs.py',
        'agent/backtest/loaders/lagged_reversal_inputs.md', 'agent/backtest/loaders/momrev_inputs.py',
        'agent/backtest/loaders/cboe_vix.py', 'agent/src/factors/zoo/core/medium_run_reversal_18_13.py',
        'agent/src/factors/registry.py', 'agent/src/factors/factor_analysis_core.py',
        'agent/src/tools/factor_analysis_tool.py', 'agent/src/tools/sdm_register_tool.py',
        'agent/tests/test_lagged_reversal_inputs.py', 'agent/tests/factors/test_core_registry.py',
        'agent/src/skills/factor-research/SKILL.md']]
    owners += list(HERE.glob('*.py')) + [HERE / name for name in ['research_protocol.json',
        'source_admission.json', 'source_receipts.json', 'native_source_readback.json', 'tests_final.log']]
    save(HERE / 'implementation_freeze.json', dict(frozen_at=datetime.now(timezone.utc).isoformat(),
         owner_hashes={str(path): sha(path) for path in owners}, input_hashes=deps,
         before_new_lag_bindings_scores_and_local_economic_outcomes=True))
    for path in owners:
        target = HERE / 'owner_sources' / path.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
    save(HERE / 'test_receipt.json', dict(passed=34, log_sha256=sha(HERE / 'tests_final.log'),
         before_actual_features=True, preserved_failure='1failed33passed:only Boolean eligibility error message differed from existing generic test regex;message corrected before new features;no financial rule changed'))
    print('FROZEN_MEDIUM_REVERSAL', len(owners), len(deps), flush=True)


if __name__ == '__main__':
    main()
