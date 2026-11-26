"""Freeze native source/point rules and exact-lag research before new data."""
from datetime import datetime,timezone
from pathlib import Path
import shutil,ast
from common import HERE,ROOT,read,save,sha


def main():
    assert not(HERE/'runtime').exists()and not(HERE/'implementation_freeze.json').exists()
    assert '37 passed'in(HERE/'tests_final.log').read_text()
    p=read(HERE/'research_protocol.json');deps={}
    prior=Path(p['inputs']['prior_input_manifest']);manifest=read(prior)
    for rel,d in manifest['files'].items():assert sha(prior.parent/rel)==d,rel
    old=prior.parent/'owner_sources/agent/backtest/loaders/sec_common_equity.py';new=ROOT/'agent/backtest/loaders/sec_common_equity.py'
    before=ast.parse(old.read_text());after=ast.parse(new.read_text())
    assert ast.dump(before)==ast.dump(ast.Module(body=after.body[:len(before.body)],type_ignores=[]))
    for key,path in p['inputs'].items():
        if key=='financial_source_root':
            for source in Path(path).glob('*.json'):
                deps[str(source)]=sha(source)
                for raw in read(source)['sources']:deps[raw]=sha(raw)
        else:deps[path]=sha(path)
    for source in (HERE/'references').iterdir():deps[str(source)]=sha(source)
    for r in read(HERE/'source_receipts.json'):assert sha(r['path'])==r['sha256']
    files=[ROOT/path for path in ['agent/backtest/loaders/sec_common_equity.py','agent/backtest/loaders/sec_common_equity.md',
        'agent/backtest/loaders/annual_filing_inputs.py','agent/backtest/loaders/annual_operating_inputs.py',
        'agent/src/factors/zoo/core/neg_common_equity_growth_1y.py','agent/src/factors/registry.py',
        'agent/src/factors/factor_analysis_core.py','agent/src/tools/factor_analysis_tool.py','agent/src/tools/sdm_register_tool.py',
        'agent/tests/test_common_equity_growth.py','agent/tests/factors/test_core_registry.py','agent/src/skills/factor-research/SKILL.md']]
    files+=list(HERE.glob('*.py'))+[HERE/n for n in ['research_protocol.json','source_admission.json','source_receipts.json','native_source_readback.json','native_calendar_implementation_readback.json','tests_final.log']]
    for path in HERE.glob('*.py'):ast.parse(path.read_text())
    save(HERE/'implementation_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),owner_hashes={str(p):sha(p)for p in files},input_hashes=deps,
        before_new_history_scores_and_local_economic_outcomes=True,prior_common_module_AST_prefix_exact=True,
        source_paper_unread=True,source_reference_not_imported_or_executed=True))
    for path in files:
        target=HERE/'owner_sources'/path.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,target)
    save(HERE/'test_receipt.json',dict(passed=37,log_sha256=sha(HERE/'tests_final.log'),before_actual_features=True,
        preserved_failure='9failed28passed:fixture calendar firstsession excluded Jan1holiday;only calendar-construction padding fixed before new features;economic dates unchanged'))
    print('FROZEN_CHEQ',len(files),len(deps),flush=True)


if __name__=='__main__':main()
