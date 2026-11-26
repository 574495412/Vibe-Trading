"""Technical native integration fixtures, not factor performance accounts."""
from dataclasses import asdict
import json
import os
from pathlib import Path
import sys

from common import HERE, ROOT, read, save, sha

CODE = '''import pandas as pd
class SignalEngine:
    def generate_target_panel(self, data_map):
        symbols=sorted(data_map)
        index=pd.DatetimeIndex(sorted(set().union(*(f.index for f in data_map.values()))))
        target=pd.DataFrame(0.,index=index,columns=symbols)
        target[symbols[0]]=.6
        target[symbols[1]]=.2
        return target
    def generate(self,data_map):
        target=self.generate_target_panel(data_map)
        return {s:target[s].reindex(f.index).fillna(0.) for s,f in data_map.items()}
'''


def main():
    out=HERE/'runtime/merger_native_fixture_v2';out.mkdir(parents=True,exist_ok=False)
    os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_HYPOTHESES_PATH=str(out/'hypotheses.json'),
        VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out/'strategy_store.db'),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out),
        VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),VIBE_TRADING_DATA_CACHE='false',MPLCONFIGDIR=str(out/'matplotlib'))
    sys.path.insert(0,str(ROOT/'agent'))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.hypothesis_tool import CreateHypothesisTool
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.autopilot_tool import GenerateBacktestConfigTool,ScaffoldSignalEngineTool,LinkAutopilotBacktestTool
    from src.tools.backtest_tool import run_backtest
    from src.strategy_store._shared import get_store
    assert get_store().db_path.resolve()==(out/'strategy_store.db').resolve()
    donor=read(HERE/'runtime/accounts_v1/accounts.json')[0]
    base=read(Path(donor['run_dir'])/'config.json');receipts=[];rows=[]
    def call(tool,**kwargs):
        result=json.loads(tool.execute(**kwargs));receipts.append({'tool':tool.name,'arguments':kwargs,'result':result});save(out/'tools.json',receipts)
        assert result['status']=='ok',result
        return result
    for claim,end,expected in [('gross','2026-02-10',True),('zero','2026-02-10',True),('gross','2026-01-20',False)]:
        name=f'merger_clock_{claim}_{end}'
        hid=call(CreateHypothesisTool(),title=name,thesis='Technical fixture of announced halt and cash merger; not a strategy qualification',
            signal_definition='Fixed two-asset technical fixture',status='testing',universe='equity_hk',data_sources=['local'])['hypothesis']['hypothesis_id']
        run=Path(call(GenerateBacktestConfigTool(),hypothesis_id=hid,start_date='2025-12-31',end_date=end)['run_dir'])
        call(ScaffoldSignalEngineTool(),hypothesis_id=hid,run_dir=str(run));(run/'code/signal_engine.py').write_text(CODE)
        art=call(SdmRegisterTool(),artifact_type='strategy',name=name,hypothesis_id=hid,universe='equity_hk',
            signal_definition='Fixed parent/ETF clock fixture',entry_rules='First next session open',exit_rules='Actual merger or terminal rule',
            position_sizing='Technical 60/20 budget so ETF supports a complete board lot',signal_engine_path=str(run/'code/signal_engine.py'),developer='Local native module validation',
            intended_use='Technical integration fixture only',limitations='Not factor selection, profitability or deployment evidence')['artifact']
        cfg={**base,'codes':['0011.HK','2800.HK'],'start_date':'2025-12-31','end_date':end,
             'evaluation_start_date':'2026-01-02','rebalance_mask':['2026-01-02'],'hk_unknown_cash_claim_value':claim,
             'artifact_id':art['id'],'bench_type':'initial'}
        save(run/'config.json',cfg);(run/'data_bridge.yaml').write_bytes((Path(donor['run_dir'])/'data_bridge.yaml').read_bytes())
        os.environ['VIBE_TRADING_LOCAL_DATA_CONFIG']=str(run/'data_bridge.yaml')
        result=json.loads(run_backtest(str(run)));save(run/'backtest_tool_receipt.json',result)
        assert (result['status']=='ok')==expected,result
        if expected:call(LinkAutopilotBacktestTool(),hypothesis_id=hid,run_dir=str(run),notes='Technical native merger fixture only')
        benches=[asdict(b) for b in get_store().get_bench_history(art['id'])];save(run/'bench_readback.json',benches)
        if expected:
            assert len(benches)==1 and result['bench_record']['status']=='recorded'
            actions=read(run/'artifacts/corporate_action_journal.json');action=next(a for a in actions if a['symbol']=='0011.HK' and a['kind']=='merger')
            assert action['processed_session']=='2026-01-26' and action['held_size']>0
            fills=[json.loads(l) for l in (run/'artifacts/fills.jsonl').read_text().splitlines()]
            assert not any(f['symbol']=='0011.HK' and f['timestamp'][:10]>'2026-01-14' for f in fills)
            claims=read(run/'artifacts/cash_receivables.json');received=next(c for c in claims if c['symbol']=='0011.HK' and c['kind']=='merger')
            assert received['date'] is None
            assert abs(received['amount']-(155*action['held_size'] if claim=='gross' else 0))<1e-7
        else:
            assert not benches and result['bench_record']['status']=='skipped'
            assert 'UNTRADEABLE_TERMINAL_MERGER_SECURITY' in result.get('stderr','')+result.get('stdout','')
        rows.append({'name':name,'run_dir':str(run),'status':result['status'],'bench_rows':len(benches),'expected_pass':expected})
        save(out/'fixture_results.json',rows)
    save(HERE/'merger_native_validation.json',{'fixtures':rows,'technical_only':True,'orders_submitted':0,
        'source_sha256':sha(ROOT/'agent/backtest/engines/us_cash_account.py')})


if __name__=='__main__':main()
