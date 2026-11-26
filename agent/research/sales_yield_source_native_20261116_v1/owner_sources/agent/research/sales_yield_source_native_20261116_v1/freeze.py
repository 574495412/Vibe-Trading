"""Freeze source/owners/input dependencies before new scores or outcomes."""
from datetime import datetime,timezone
import shutil
from common import HERE,ROOT,read,save,sha


def main():
    assert not(HERE/'runtime').exists()and not(HERE/'implementation_freeze.json').exists()
    assert '63 passed'in(HERE/'tests_final.log').read_text()
    p=read(HERE/'research_protocol.json');deps={}
    for key,path in p['inputs'].items():
        if key!='financial_source_root':deps[path]=sha(path)
    baseline=__import__('pandas').read_csv(p['inputs']['baseline'],nrows=0).columns[1:]
    members=read(p['inputs']['issuer_plan'])['issuer_members']
    for cik,names in members.items():
        if not any(n+'.US'in baseline for n in names):continue
        source=__import__('pathlib').Path(p['inputs']['financial_source_root'])/(cik+'.json');deps[str(source)]=sha(source)
        for path in read(source)['sources']:deps[path]=sha(path)
    for source in (HERE/'references').iterdir():deps[str(source)]=sha(source)
    for r in read(HERE/'source_receipts.json'):assert sha(r['path'])==r['sha256']
    documents=read(HERE/'native_document_readback.json');assert len(documents)==6 and all(d['status']=='ok'and not d['truncated']for d in documents)
    files=[ROOT/path for path in ['agent/backtest/loaders/annual_operating_inputs.py',
        'agent/backtest/loaders/annual_filing_inputs.py','agent/backtest/loaders/sec_quarterly_revenue.py',
        'agent/backtest/loaders/industry_peer_inputs.py','agent/src/factors/zoo/core/annual_sales_market_proxy.py',
        'agent/src/factors/zoo/fundamental/ps_ttm.py','agent/src/factors/registry.py',
        'agent/src/factors/factor_analysis_core.py','agent/src/tools/factor_analysis_tool.py',
        'agent/tests/test_annual_sales_market_proxy.py','agent/tests/factors/test_core_registry.py',
        'agent/src/skills/factor-research/SKILL.md']]
    files+=list(HERE.glob('*.py'))+[HERE/n for n in ['research_protocol.json','source_admission.json','source_receipts.json','native_document_readback.json','tests_final.log']]
    save(HERE/'input_dependencies.json',deps)
    save(HERE/'implementation_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),
        owner_hashes={str(path):sha(path)for path in files},input_hashes=deps,before_actual_new_admissions_scores_and_FA=True,
        preserved_technical_failures='Tests62pass1failureSkipAlpha expectation;sourceGPL truncation/chunk and whitespace checks;no financial rule changes'))
    for path in files:
        target=HERE/'owner_sources'/path.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,target)
    save(HERE/'test_receipt.json',dict(passed=63,log_sha256=sha(HERE/'tests_final.log'),before_real_features=True,
        first_failure='1failed62passed:SkipAlpha is the actual missing-column signal;only test expectation corrected'))
    print('FROZEN_SALES_YIELD',len(files),'owners',len(deps),'dependencies',flush=True)


if __name__=='__main__':main()
