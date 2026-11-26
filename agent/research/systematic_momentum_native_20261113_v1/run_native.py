"""Actual native strategy lifecycle;four frozen source/control accounts."""
import ast
from copy import deepcopy
from dataclasses import asdict
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import time

import pandas as pd

from common import HERE,ROOT,read,save,sha


def main():
    prep=read(HERE/'runtime/inputs/prepared.json');protocol=read(HERE/'protocol.json')
    assert sha(HERE/'protocol.json')==prep['protocol_sha256']
    for name,digest in prep['dependencies'].items():assert sha(name)==digest,name
    item=prep['market']
    for name,digest in item['input_hashes'].items():assert sha(name)==digest,name
    assert sha(item['bridge'])==item['bridge_sha256']
    assert shutil.disk_usage(HERE).free>=protocol['storage']['minimum_free_bytes']
    out=HERE/'runtime/accounts';out.mkdir(exist_ok=False)
    os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_HYPOTHESES_PATH=str(out/'hypotheses.json'),
                      VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out/'strategy_store.db'),
                      VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),
                      VIBE_TRADING_DATA_CACHE='false',MPLCONFIGDIR=str(out/'matplotlib'))
    from src.config.accessor import reset_env_config,get_env_config
    reset_env_config()
    from src.tools.hypothesis_tool import CreateHypothesisTool
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.autopilot_tool import GenerateBacktestConfigTool,ScaffoldSignalEngineTool,LinkAutopilotBacktestTool
    from src.tools.backtest_tool import run_backtest
    from src.strategy_store._shared import get_store
    assert get_store().db_path.resolve()==(out/'strategy_store.db').resolve()
    assert Path(get_env_config().paths.vibe_trading_hypotheses_path)==out/'hypotheses.json'
    save(out/'isolation_preflight.json',dict(store=str(get_store().db_path),passed=True))
    owners=[ROOT/x for x in ['agent/backtest/engines/base.py','agent/backtest/engines/global_equity.py',
                             'agent/backtest/engines/us_cash_account.py','agent/backtest/loaders/local_loader.py',
                             'agent/backtest/runner.py','agent/backtest/metrics.py','agent/src/quantlib/systematic_momentum.py',
                             'agent/src/tools/backtest_tool.py','agent/src/tools/autopilot_tool.py']]
    owners+=list(HERE.glob('*.py'))+[HERE/'protocol.json']
    hashes={str(p):sha(p) for p in owners}
    for p in owners:
        dest=out/'owner_sources'/p.relative_to(ROOT);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,dest)
    save(out/'implementation_freeze.json',dict(owner_hashes=hashes,prepared_sha256=sha(HERE/'runtime/inputs/prepared.json')))
    receipts=[];accounts=[];audits=[]
    canonical={sha(p):p for p in (Path(item['prior_run'])/'artifacts').glob('ohlcv_*.csv')}
    storage_links=[]
    def call(tool,**arguments):
        result=json.loads(tool.execute(**arguments));receipts.append(dict(tool=tool.name,arguments=arguments,result=result))
        save(out/'tool_receipts.json',receipts)
        if result.get('status')!='ok':raise RuntimeError(result)
        return result
    base=read(item['base_config']);schedule=pd.read_csv(item['budget_path'],float_precision='round_trip')
    baseline_schedule={r.execution:[r.decision,float(r.baseline)] for r in schedule.itertuples(index=False)}
    audit_protocol=deepcopy(read(HERE.parent/'us_momrev_bridge_native_20261113_v2/protocol.json'))
    audit_protocol['markets']={'US':audit_protocol['cohorts']['recent']}
    import audit_cash
    for policy in ['baseline','source']:
        for cost in ['standard','stress']:
            row=dict(key=policy+'_'+cost,market='US',cohort='recent',horizon='monthly',policy=policy,cost=cost,claim='zero')
            print('START',row['key'],flush=True);began=time.monotonic()
            artifact=None
            try:
                h=call(CreateHypothesisTool(),title=row['key']+'_'+HERE.name,thesis=protocol['hypothesis'],
                       universe='equity_us',status='testing',signal_definition=str(protocol['source_rules']) if policy=='source' else 'Original monthlyTop10drop1adaptivebaseline',
                       data_sources=['local'],skills=['strategy-dev-manager'],invalidation_notes='Observed-history source strategy adaptation;noOOS or deployment')
                hid=h['hypothesis']['hypothesis_id'];row['hypothesis_id']=hid
                generated=call(GenerateBacktestConfigTool(),hypothesis_id=hid,start_date=base['start_date'],end_date=base['end_date'])
                run=Path(generated['run_dir']);row['run_dir']=str(run)
                call(ScaffoldSignalEngineTool(),hypothesis_id=hid,run_dir=str(run))
                source=(HERE/'signal_engine.py').read_text()
                for name,value in {'POLICY':policy,'SOURCE_SCHEDULE':prep['source_schedule'],'EXPOSURE_BY_EXECUTION':baseline_schedule}.items():
                    source=re.sub(rf'(?m)^{name} = .+$',f'{name} = {value!r}',source)
                ast.parse(source);sf=run/'code/signal_engine.py';sf.write_text(source)
                artifact=call(SdmRegisterTool(),artifact_type='strategy',name=row['key']+'_'+HERE.name,hypothesis_id=hid,
                              universe='equity_us',source_url=protocol['source'],signal_definition=protocol['hypothesis'],
                              entry_rules='Source topdecile plusSPY200buygate' if policy=='source' else 'Original baseline',
                              exit_rules='Source outside75thpercentile only;terminal/nativeactions' if policy=='source' else 'Original monthlydrop1',
                              position_sizing='Hold incumbent quantities;settledcash/free10slots;integernativefills' if policy=='source' else 'Original adaptiveequalweight',
                              signal_engine_path=str(sf),developer='Local Vibe research',model_version=HERE.name,
                              artifact_version=sha(sf),intended_use='Historical research only',limitations=';'.join(protocol['limits']))['artifact']
                row['artifact_id']=artifact['id'];cfg=deepcopy(base)
                cfg.update(artifact_id=artifact['id'],bench_type='initial',research_selector_state_trace=True)
                cfg['us_unknown_cash_claim_value']='zero'
                for event in cfg.get('us_corporate_actions',[]):
                    if event.get('us_contingent_merger_contract'):event['right_scenario_mark']=0
                prepared=deepcopy(item)
                if policy=='source':
                    cfg['rebalance_mask']=prep['source_calendar']['executions']
                    prepared['calendars']['monthly']=prep['source_calendar'];prepared['score_policy']='systematic'
                prepared['source_schedule_path']=str(HERE/'runtime/inputs/source_schedule.json')
                scale=1 if cost=='standard' else 2
                for key in ['slippage_us','us_commission','us_minimum_fee']:cfg[key]=base[key]*scale
                save(run/'config.json',cfg);shutil.copyfile(item['bridge'],run/'data_bridge.yaml')
                os.environ['VIBE_TRADING_LOCAL_DATA_CONFIG']=str(run/'data_bridge.yaml')
                save(run/'research_provenance.json',dict(config_sha256=sha(run/'config.json'),signal_sha256=sha(sf),
                     bridge_sha256=sha(run/'data_bridge.yaml'),protocol_sha256=sha(HERE/'protocol.json'),source_hashes=hashes))
                save(run/'audit_prepared.json',prepared)
                result=json.loads(run_backtest(str(run)));save(run/'backtest_tool_receipt.json',result)
                row.update(status=result.get('status'),bench=result.get('bench_record'),error=result.get('error'))
                if row['status']=='ok':call(LinkAutopilotBacktestTool(),hypothesis_id=hid,run_dir=str(run),notes='Frozen complete source strategy;nativecash original fullwindow')
                benches=[asdict(b) for b in get_store().get_bench_history(artifact['id'])]
                save(run/'bench_readback.json',benches);row['bench_rows']=len(benches)
                call(SdmStatusTool(),action='detail',artifact_id=artifact['id'])
                call(SdmStatusTool(),action='disable',artifact_id=artifact['id'],reason='Observed-history research only;preserve frozen results,not promotion')
                with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
                    db.row_factory=sqlite3.Row
                    audited=audit_cash.audit_account(row,prepared,audit_protocol,db)
                audits.append(audited);save(out/'per_account_audits.json',audits)
                for path in sorted((run/'artifacts').glob('ohlcv_*.csv')):
                    digest=sha(path)
                    if digest in canonical:
                        temp=path.with_suffix('.dedup-tmp');os.link(canonical[digest],temp)
                        assert sha(temp)==digest;os.replace(temp,path)
                        storage_links.append(dict(file=str(path),canonical=str(canonical[digest]),sha256=digest))
                    else:canonical[digest]=path
                save(out/'storage_links.json',storage_links)
            except Exception as exc:
                row['audit_or_workflow_error']=str(exc)
                if 'status' not in row:row['status']='error'
                if artifact is not None:
                    call(SdmStatusTool(),action='disable',artifact_id=artifact['id'],reason='Preserve incomplete/audit-unknown study;not promotion')
            row['elapsed_seconds']=round(time.monotonic()-began,2)
            accounts.append(row);save(out/'accounts.json',accounts)
            print('DONE',row['key'],row.get('status'),row.get('bench'),row.get('audit_or_workflow_error'),flush=True)
    assert hashes=={str(p):sha(p) for p in owners},'Owner drift during accounts'
    with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db,sqlite3.connect(out/'strategy_store.snapshot.sqlite') as snapshot:db.backup(snapshot)
    save(out/'completion.json',dict(attempts=len(accounts),audited=len(audits),native_successes=sum(r['status']=='ok' for r in accounts),source_drift=False,orders=0,services_changed=False))


if __name__=='__main__':main()
