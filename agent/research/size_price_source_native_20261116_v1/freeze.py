"""Pin source,original quote/proxy inputs and common peers before features."""
from datetime import datetime,timezone
from pathlib import Path
import ast,shutil
import yaml
from common import HERE,ROOT,read,save,sha


def main():
    assert not(HERE/'runtime').exists()and not(HERE/'implementation_freeze.json').exists()
    assert '42 passed'in(HERE/'tests.log').read_text()
    p=read(HERE/'research_protocol.json');deps={path:sha(path)for path in p['inputs'].values()}
    original=read(p['inputs']['parent_prepared'])['markets']['US'];bridge=Path(original['bridge']);deps[str(bridge)]=sha(bridge)
    reference_hashes=read(p['inputs']['nominal_source_dependencies'])
    for source in yaml.safe_load(bridge.read_text())['sources']:
        path=source['path'];deps[path]=sha(path)
        if path in reference_hashes:assert deps[path]==reference_hashes[path]
    catalog=read(p['inputs']['peer_catalog']);names={r['peer']for k in ['compared','skipped']for r in catalog[k]}
    names.add(str(HERE.parent/'sales_yield_source_native_20261116_v1/runtime/analysis/raw.csv'))
    names.add(str(Path(p['inputs']['feature_bundle']).parent/'baseline.csv'))
    for path in names:
        if Path(path).is_file():deps[path]=sha(path)
    for path in (HERE/'references').iterdir():deps[str(path)]=sha(path)
    for r in read(HERE/'source_receipts.json'):assert sha(r['path'])==r['sha256']
    docs=read(HERE/'native_document_readback.json');assert len(docs)==8 and all(d['status']=='ok'and not d['truncated']for d in docs)
    files=[ROOT/p for p in ['agent/backtest/loaders/industry_peer_inputs.py','agent/backtest/loaders/local_loader.py',
        'agent/src/factors/registry.py','agent/src/factors/factor_analysis_core.py','agent/src/tools/factor_analysis_tool.py',
        'agent/src/tools/sdm_register_tool.py','agent/src/tools/sdm_status_tool.py',
        'agent/src/factors/zoo/core/neg_log_reported_market_proxy.py','agent/src/factors/zoo/core/neg_log_nominal_price.py',
        'agent/src/factors/zoo/academic/smb.py','agent/tests/test_size_price_factors.py',
        'agent/tests/factors/test_core_registry.py','agent/src/skills/factor-research/SKILL.md']]
    files+=list(HERE.glob('*.py'))+[HERE/n for n in ['research_protocol.json','source_admission.json','source_receipts.json','native_document_readback.json','tests.log']]
    for path in HERE.glob('*.py'):ast.parse(path.read_text())
    save(HERE/'input_dependencies.json',deps)
    save(HERE/'implementation_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),owner_hashes={str(p):sha(p)for p in files},
        input_hashes=deps,before_new_scores_and_predictive_outcomes=True,source_reference_code_not_executed=True))
    for path in files:
        target=HERE/'owner_sources'/path.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,target)
    save(HERE/'test_receipt.json',dict(passed=42,log_sha256=sha(HERE/'tests.log'),before_real_scores=True))
    print('FROZEN_SIZE_PRICE',len(files),len(deps),flush=True)


if __name__=='__main__':main()
