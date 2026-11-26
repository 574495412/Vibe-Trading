"""Pin native input implementation and original SEC caches before new amounts."""
from datetime import datetime,timezone
from pathlib import Path
import shutil
from common import HERE,ROOT,read,save,sha


def main():
    assert not(HERE/'implementation_freeze.json').exists()and not(HERE/'runtime').exists()
    assert '52 passed'in(HERE/'tests_final.log').read_text()
    p=read(HERE/'admission_protocol.json');deps=read(HERE/'inventory_dependencies.json')
    for path,h in deps.items():assert sha(path)==h,path
    for key,path in p['inputs'].items():
        if key=='financial_source_root':
            for source in Path(path).glob('*.json'):
                deps[str(source)]=sha(source)
                for raw in read(source)['sources']:deps[raw]=sha(raw)
        else:deps[path]=sha(path)
    files=[ROOT/path for path in ['agent/backtest/loaders/sec_common_equity.py','agent/backtest/loaders/sec_common_equity.md',
        'agent/backtest/loaders/sec_debt_issuance.py','agent/backtest/loaders/annual_filing_inputs.py',
        'agent/backtest/loaders/annual_operating_inputs.py','agent/tests/test_sec_common_equity.py',
        'agent/tests/test_sec_debt_issuance.py','agent/src/skills/factor-research/SKILL.md']]
    files+=list(HERE.glob('*.py'))+[HERE/n for n in ['admission_protocol.json','inventory_protocol.json','SEC_tag_definitions.txt','native_definition_readback.json','tests_final.log']]
    save(HERE/'implementation_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),owner_hashes={str(p):sha(p)for p in files},input_hashes=deps,
        before_new_input_values_and_any_new_factor_or_return_outcomes=True))
    for path in files:
        dest=HERE/'owner_sources'/path.relative_to(ROOT);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,dest)
    save(HERE/'test_receipt.json',dict(passed=52,log_sha256=sha(HERE/'tests_final.log'),before_input_values=True))
    print('FROZEN_COMMON_EQUITY',len(files),len(deps),flush=True)


if __name__=='__main__':main()
