"""Isolated native workflow shards; shared cache contains immutable artifacts only."""
import argparse
import ast
from dataclasses import asdict
import json
import os
from pathlib import Path
import re
import sys
import time
import yaml
from common import HERE,ROOT,DATA,read,save,sha
from experiment import grid


def cache_artifacts(run):
    cache=HERE/'runtime/immutable_artifact_cache';cache.mkdir(exist_ok=True)
    linked=0
    for file in (run/'artifacts').rglob('*'):
        if not file.is_file() or file.stat().st_size<1024:continue
        digest=sha(file);target=cache/(digest+f'.{file.stat().st_mode&0o777:o}')
        try:os.link(file,target)
        except FileExistsError:
            if os.path.samefile(file,target):continue
            assert sha(target)==digest
            temp=file.with_name(file.name+'.identical-link');os.link(target,temp);os.replace(temp,file);linked+=1
    return linked


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--shard',type=int,default=0);parser.add_argument('--smoke',action='store_true');args=parser.parse_args()
    p=read(HERE/'protocol.json');prep=read(HERE/'prepared.json')
    assert 0<=args.shard<p['shards']
    out=HERE/'runtime'/('smoke_v2' if args.smoke else f'recovery_shard_{args.shard}')
    out.mkdir(parents=True,exist_ok=False)
    os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_HYPOTHESES_PATH=str(out/'hypotheses.json'),
        VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out/'strategy_store.db'),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out),
        VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE)+','+str(DATA),VIBE_TRADING_DATA_CACHE='false',
        MPLCONFIGDIR=str(out/'matplotlib'),OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
    sys.path.insert(0,str(ROOT/'agent'))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.hypothesis_tool import CreateHypothesisTool
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.autopilot_tool import GenerateBacktestConfigTool,ScaffoldSignalEngineTool,LinkAutopilotBacktestTool
    from src.tools.backtest_tool import run_backtest
    from src.strategy_store._shared import get_store
    assert get_store().db_path.resolve()==(out/'strategy_store.db').resolve()
    assert sha(HERE/'protocol.json')==prep['protocol_sha256']
    for key in ['input_hashes','source_hashes','prior_inputs']:
        for file,digest in prep[key].items():assert sha(file)==digest,file
    sources=[ROOT/f for f in ['agent/backtest/engines/base.py','agent/backtest/engines/global_equity.py','agent/backtest/engines/us_cash_account.py',
        'agent/backtest/loaders/local_loader.py','agent/backtest/runner.py','agent/src/core/runner.py','agent/src/tools/backtest_tool.py']]
    sources += [Path(__file__),HERE/'signal_engine.py',HERE/'experiment.py',HERE/'common.py',HERE/'recovery_plan.json']
    bindings={str(f):sha(f) for f in sources}
    for file,digest in {**bindings,**prep['source_hashes']}.items():
        snapshot=HERE/'runtime/source_snapshot'/Path(file).relative_to(ROOT);snapshot.parent.mkdir(parents=True,exist_ok=True)
        if not snapshot.exists():snapshot.write_bytes(Path(file).read_bytes())
        assert sha(snapshot)==digest
    save(out/'manifest.json',{'protocol_sha256':sha(HERE/'protocol.json'),'prepared_sha256':sha(HERE/'prepared.json'),
        'source_hashes':bindings,'store_path':str(get_store().db_path),'shard':args.shard,'smoke':args.smoke})
    all_cases=grid()
    if args.smoke:
        cases=[all_cases[-1],next(r for r in all_cases if (r['window'],r['horizon'],r['offset'],r['policy'],r['cost'],r['claim'],r['halt'])==('full',63,0,'lowvol','standard','gross','last'))]
    else:
        recovery=read(HERE/'recovery_plan.json')
        assert recovery['frozen_protocol_sha256']==sha(HERE/'protocol.json')
        pending=set(recovery['pending_keys'][str(args.shard)])
        cases=[r for i,r in enumerate(all_cases) if i%p['shards']==args.shard and r['key'] in pending]
    save(out/'frozen_cases.json',cases)
    events=read(HERE/'inputs/events.json');original_events=read(DATA/'inputs_v3/events.json')
    bridge=Path(prep['bridge']);template=(HERE/'signal_engine.py').read_text();accounts=[];receipts=[];links=0

    def call(tool,**kwargs):
        response=json.loads(tool.execute(**kwargs));receipts.append({'tool':tool.name,'arguments':kwargs,'result':response})
        save(out/'tool_receipts.json',receipts);assert response['status']=='ok',response
        return response

    for case in cases:
        row=dict(case);started=time.monotonic();key=case['key'];period=p['windows'][case['window']]
        print('START',key,flush=True)
        if os.statvfs(HERE).f_bavail*os.statvfs(HERE).f_frsize<100*1024**2:
            save(out/'storage_stop.json',{'attempts':len(accounts),'next_key':key,'reason':'Less than100MiB free; no evidence removed'})
            raise RuntimeError('STORAGE_RESERVE_LIMIT')
        try:
            thesis='Compare frozen native periods/states/costs with unconfirmed nontradable bonus rights; NOT verified custody delivery or independent OOS'
            hid=call(CreateHypothesisTool(),title=key,status='testing',universe='HK fixed end2019 cohort',thesis=thesis,
                signal_definition=p['rules'].get(case['policy'],'80% initial ETF control'),data_sources=['local'],skills=['factor-research','strategy-dev-manager'],
                invalidation_notes='; '.join(p['limitations']))['hypothesis']['hypothesis_id'];row['hypothesis_id']=hid
            run=Path(call(GenerateBacktestConfigTool(),hypothesis_id=hid,start_date=period['preload'],end_date=period['end'])['run_dir']);row['run_dir']=str(run)
            call(ScaffoldSignalEngineTool(),hypothesis_id=hid,run_dir=str(run))
            code=template
            for name,value in {'SCORE_FIELD':f"score_{case['policy']}" if case['policy']!='benchmark' else 'score_blend',
                'DECISION_FIELD':f"decision_{case['window']}_{case['horizon']}_{case['offset']}",
                'TOP_K':p['top_k'],'BUDGET':p['budget'],'BENCHMARK':case['policy']=='benchmark'}.items():
                code=re.sub(rf'(?m)^{name} = .+$',f'{name} = {value!r}',code)
            ast.parse(code);signal=run/'code/signal_engine.py';signal.write_text(code)
            art=call(SdmRegisterTool(),artifact_type='strategy',name=key,universe='equity_hk',hypothesis_id=hid,
                signal_definition=p['rules'].get(case['policy'],'ETF control'),entry_rules=f"{case['horizon']} sessions,offset{case['offset']},previous close decision",
                exit_rules='Native scheduled deltas and guarded terminal parent liquidation; bonus rights remain nontradable',position_sizing='Top5,80% target,HKD100k,lot/cash/capacity constraints',
                signal_engine_path=str(signal),developer='Local bonus entitlement research',model_version=HERE.name,artifact_version=sha(signal),
                intended_use='Conditional historical research only',limitations='; '.join(p['limitations']))['artifact'];row['artifact_id']=art['id']
            codes=[r['symbol'] for r in yaml.safe_load(bridge.read_text())['sources']] if case['policy']!='benchmark' else ['2800.HK']
            (run/'data_bridge.yaml').write_bytes(bridge.read_bytes());os.environ['VIBE_TRADING_LOCAL_DATA_CONFIG']=str(run/'data_bridge.yaml')
            fee=p['costs'][case['cost']]
            mask=prep['calendars'][case['window']][str(case['horizon'])][str(case['offset'])]['executions'] if case['policy']!='benchmark' else [period['start']]
            active_events=original_events if case['group']=='strict_guard' else events
            cfg={'codes':codes,'start_date':period['preload'],'end_date':period['end'],'evaluation_start_date':period['start'],
                'source':'local','interval':'1D','initial_cash':p['initial_cash_hkd'],'leverage':1,'position_adjustment':'rebalance','rebalance_mask':mask,
                'hk_cash_account':True,'hk_capacity_execution':'partial','hk_suspensions':prep['suspensions'],'hk_suspension_valuation':case['halt'],
                'hk_require_explicit_lots':True,'hk_lot_sizes':{s:prep['lots'][s] for s in codes},'hk_unknown_cash_claim_value':case['claim'],
                'hk_bonus_claim_value':case['bonus_value'],'hk_all_in_fee_bps':fee['fee_bps'],'hk_minimum_fee':fee['minimum_fee'],
                'slippage_hk':fee['slippage_bps']/10000,'equity_max_previous_volume_fraction':p['max_previous_volume_fraction'],
                'hk_settlement_dates':prep['settlement_dates'],'hk_corporate_actions':[r for r in active_events if r['symbol'] in codes],
                'artifact_id':art['id'],'bench_type':'initial'}
            save(run/'config.json',cfg)
            save(run/'research_provenance.json',{'config_sha256':sha(run/'config.json'),'signal_sha256':sha(signal),
                'bridge_sha256':sha(run/'data_bridge.yaml'),'source_hashes':bindings,'protocol_sha256':sha(HERE/'protocol.json')})
            result=json.loads(run_backtest(str(run)));save(run/'backtest_tool_receipt.json',result)
            row.update(status=result['status'],bench=result.get('bench_record'),error=result.get('error'))
            if result['status']=='ok':call(LinkAutopilotBacktestTool(),hypothesis_id=hid,run_dir=str(run),notes=thesis)
            benches=[asdict(b) for b in get_store().get_bench_history(art['id'])];save(run/'bench_readback.json',benches);row['bench_rows']=len(benches)
            links+=cache_artifacts(run)
        except Exception as exc:row.update(status='error',error=str(exc))
        row['seconds']=round(time.monotonic()-started,3);accounts.append(row);save(out/'accounts.json',accounts)
        print('DONE',key,row['status'],row.get('bench'),flush=True)
    assert all(sha(f)==digest for f,digest in bindings.items())
    save(out/'completion.json',{'attempts':len(accounts),'expected_attempts':len(cases),'native_success':sum(r['status']=='ok' for r in accounts),
        'hardlinked_artifacts':links,'orders_submitted':0,'services_changed':0})


if __name__=='__main__':main()
