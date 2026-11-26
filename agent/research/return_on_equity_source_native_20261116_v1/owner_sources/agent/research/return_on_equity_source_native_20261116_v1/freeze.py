"""Pin all selection inputs and native owners before the first ROE feature."""
from datetime import datetime, timezone
from pathlib import Path
import shutil
from common import HERE, ROOT, read, save, sha


def main():
    assert not (HERE / 'runtime').exists() and not (HERE / 'implementation_freeze.json').exists()
    protocol = read(HERE / 'research_protocol.json')
    deps = {}
    manifest = Path(protocol['inputs']['prior_input_manifest'])
    for relative, digest in read(manifest)['files'].items():
        assert sha(manifest.parent / relative) == digest, relative
    for key, value in protocol['inputs'].items():
        path = Path(value)
        if key == 'financial_source_root':
            for source in path.glob('*.json'):
                deps[str(source)] = sha(source)
                for raw in read(source)['sources']:
                    deps[raw] = sha(raw)
        elif key == 'prior_issuer_root':
            for source in path.glob('*.json'):
                deps[str(source)] = sha(source)
        else:
            deps[value] = sha(path)
    for path, digest in read(protocol['inputs']['nominal_source_dependencies']).items():
        assert sha(path) == digest
        deps[path] = digest
    parent = read(protocol['inputs']['parent_prepared'])['markets']['US']
    deps[parent['bridge']] = sha(parent['bridge'])
    for path, digest in parent['input_hashes'].items():
        assert sha(path) == digest, path
        deps[path] = digest
    for path in (HERE / 'references').iterdir():
        deps[str(path)] = sha(path)
    definition = read(HERE / 'field_definition_receipt.json')
    deps[definition['source']] = definition['sha256']
    owners = [ROOT / name for name in ['agent/backtest/loaders/sec_annual_net_income.py',
        'agent/backtest/loaders/sec_annual_net_income.md', 'agent/backtest/loaders/sec_common_equity.py',
        'agent/backtest/loaders/annual_filing_inputs.py', 'agent/backtest/loaders/annual_operating_inputs.py',
        'agent/src/factors/zoo/core/annual_return_on_common_equity.py', 'agent/src/factors/registry.py',
        'agent/src/factors/factor_analysis_core.py', 'agent/src/tools/factor_analysis_tool.py',
        'agent/src/tools/sdm_register_tool.py', 'agent/tests/test_sec_annual_net_income.py',
        'agent/tests/factors/test_core_registry.py', 'agent/src/skills/factor-research/SKILL.md']]
    owners += list(HERE.glob('*.py')) + [HERE / name for name in ['research_protocol.json',
        'source_admission.json', 'source_receipts.json', 'native_source_readback.json',
        'field_definition_receipt.json', 'tests.log']]
    save(HERE / 'implementation_freeze.json', dict(frozen_at=datetime.now(timezone.utc).isoformat(),
        owner_hashes={str(path): sha(path) for path in owners}, input_hashes=deps,
        before_new_income_admissions_scores_and_local_economic_outcomes=True))
    for path in owners:
        target = HERE / 'owner_sources' / path.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
    assert '47 passed' in (HERE / 'tests.log').read_text()
    save(HERE / 'test_receipt.json', dict(passed=47, command='pytest -q test_sec_annual_net_income.py test_sec_common_equity.py factors/test_core_registry.py',
         terminal_exit_code=0, log_sha256=sha(HERE / 'tests.log'), before_actual_features=True,
         method='47 passed/135 existing warnings in actual pytest log;session2095 terminal0'))
    print('FROZEN_ROE', len(owners), len(deps), flush=True)


if __name__ == '__main__':
    main()
