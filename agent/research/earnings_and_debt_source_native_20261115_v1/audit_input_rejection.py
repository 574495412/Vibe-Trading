"""Verify source-input rejection and store a disabled native factor definition.

No direct module bypass of Registry, factor selection or account simulator.
"""
from pathlib import Path
from datetime import datetime,timezone,date
from decimal import Decimal
import hashlib,json,os,sqlite3
import numpy as np
import pandas as pd

HERE=Path(__file__).resolve().parent
def read(path):return json.loads(Path(path).read_text())
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def save(name,value):(HERE/name).write_text(json.dumps(value,indent=2,allow_nan=False)+'\n')
def main():
 assert not(HERE/'verification.json').exists()
 assert read(HERE/'checks_v3_process_receipt.json')['actual_exit_code']==0
 assert read(HERE/'prepare_v2_process_receipt.json')['actual_exit_code']==1
 assert read(HERE/'prepare_process_receipt.json')['actual_exit_code']==-15
 out=HERE/'runtime_v2';assert not(out/'raw.csv').exists()and not(HERE/'prepared.json').exists()
 log=(HERE/'prepare_native_v2.log').read_text();assert 'RegistryError' in log and 'output >95% NaN (nan_ratio=0.960)'in log
 frozen=read(HERE/'implementation_freeze_v2.json')
 for path,digest in {**frozen['owner_hashes'],**frozen['input_hashes'],**read(out/'source_dependencies.json')}.items():assert sha(path)==digest,path
 partial=list((HERE/'runtime/issuers').glob('*.json'))
 for file in partial:assert sha(file)==sha(out/'issuers'/file.name),file
 clocks=read(out/'decision_clocks.json');snapshots=record_count=known_records=0
 for file in sorted((out/'issuers').glob('*.json')):
  data=read(file);records=data['records'];record_count+=len(records)
  for record in records:
   if record['status']!='AVAILABLE':continue
   rows=record['source_rows'];assert rows
   for row in rows:
    assert row['tag']=='IncomeLossFromContinuingOperations'and row['unit']=='USD'
    assert row['accn']==record['accession']and row['form']==record['form']and row['filed']==record['filed']
    assert row['start']==record['start']and row['end']==record['period_end']
    assert Decimal(str(row['val']))==Decimal(record['value'])
    assert 75<=(date.fromisoformat(row['end'])-date.fromisoformat(row['start'])).days+1<=105
   known_records+=1
  for day,actual in data['snapshots'].items():
   now=datetime.fromisoformat(clocks[day]);eligible=[r for r in records if datetime.fromisoformat(r['available_at'])<=now and date.fromisoformat(r['period_end'])<=now.date()]
   if not eligible:expected=dict(status='NO_KNOWN_QUARTER',value=None)
   else:
    selected=max(eligible,key=lambda r:(r['period_end'],datetime.fromisoformat(r['available_at']),r['accession']))
    expected={k:v for k,v in selected.items()if k!='source_rows'}
    if (now.date()-date.fromisoformat(expected['period_end'])).days>183:expected.update(status='STALE',value=None,reason='stale_quarter')
   assert actual==expected,(data['cik'],day);snapshots+=1
 files=[out/f'income_lag{lag}m.csv'for lag in range(0,37,3)]
 arrays=[pd.read_csv(path,index_col=0).to_numpy()for path in files]
 complete=np.logical_and.reduce([np.isfinite(a)for a in arrays]);native_nan_ratio=float(1-complete.mean())
 assert native_nan_ratio>.95 and round(native_nan_ratio,3)==.960
 info=read(HERE/'input_verification.json');assert info['minimum_full_input_coverage']==7
 assert max(info['full13_input_coverage_by_decision'].values())==29
 assert all(v<50 for v in info['full13_input_coverage_by_decision'].values())
 store=HERE/'sdm';store.mkdir();os.environ.update(VIBE_TRADING_HOME=str(store),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(store/'strategy_store.db'),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(HERE))
 from src.config.accessor import reset_env_config
 reset_env_config()
 from src.factors.registry import Registry
 from src.tools.sdm_register_tool import SdmRegisterTool
 from src.tools.sdm_status_tool import SdmStatusTool
 from src.strategy_store._shared import get_store
 registry=Registry();assert registry.health()['failed']==0 and len(registry.list(zoo='core'))==100
 protocol=read(HERE/'research_protocol.json');meta=registry.get(protocol['factor_id']).meta
 assert get_store().db_path.resolve()==(store/'strategy_store.db').resolve()
 registration=json.loads(SdmRegisterTool().execute(artifact_type='factor',name=protocol['factor_id']+'_'+HERE.name,
  universe='equity_us',source_url='https://github.com/OpenSourceAP/CrossSection/blob/'+protocol['source_commit']+'/Signals/pyCode/Predictors/NumEarnIncrease.py',
  source_paper='LohWarachka2012viaOpenSourceAP;repositorylabelsreplicationdistant;originalpaperunread',formula_latex=meta['formula_latex'],theme=meta['theme'],columns_required=meta['columns_required'],
  intended_use='Researchdefinitiononly;inputnotadmitted',limitations=protocol['input_field']+';'+protocol['missing'],developer='LocalVibeResearch',model_version=HERE.name))
 save('sdm_registration.json',registration);assert registration['status']=='ok'
 disabled=json.loads(SdmStatusTool().execute(action='disable',artifact_id=registration['artifact']['id'],reason='NativeRegistryrefused>95percentunknown;7-29stocksperdecisionbelowfrozen50;noIC/returnclaimormissingnessrescue'))
 save('sdm_disable.json',disabled);assert disabled['status']=='ok'
 assert get_store().get_bench_history(registration['artifact']['id'])==[]
 snapshot=store/'strategy_store_snapshot.db'
 with sqlite3.connect(str(store/'strategy_store.db'))as db:
  assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==0
  assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status='disabled'").fetchone()[0]==1
  with sqlite3.connect(str(snapshot))as copy:db.backup(copy)
 save('verification.json',dict(status='INPUT_NOT_ADMITTED_NATIVE_REGISTRY_REJECTED',
  earnings_streak=dict(native_Registry_attempts=1,native_Registry_successes=0,native_output_nan_ratio=native_nan_ratio,
   original_decision_cells=int(complete.size),full_input_cells_before_baseline_eligibility=int(complete.sum()),full_input_cells_with_baseline_eligibility=826,
   stocks_per_decision_min=7,stocks_per_decision_max=29,predictive_validity='UNTESTED',account_result='UNTESTED',calendar_CAGR=None,max_drawdown=None),
  debt_issuance=dict(status='SOURCE_FILTER_DATA_NOT_ADMITTED',raw_gross_debt_tag_issuers=389,literal_common_equity_upper_bound=7,minimum_required_stocks=50),
  issuer_snapshots_independently_selected=snapshots,source_quarter_records_checked=record_count,known_quarter_records_field_checks=known_records,
  source_snapshot_default_comparison_exact=True,metadata_errors=info['metadata_error_issuers'],
  previous_interrupted_partial_files_exact=len(partial),native_future_fact_probes=info['native_future_issuer_probes'],real_future_fact_rows=info['real_future_fact_rows'],
  final_checks_passed=36,source_new_HTTP200=4,source_reference_reuses=3,reference_code_executed=False,
  sdm_factor_definitions=1,disabled_factor_clones=1,actual_factor_analysis_calls=0,new_accounts=0,actual_bench_rows=0,
  global_core_inventory=100,global_core_research_definitions=91,accepted_new_alphas=0,
  financial_rule_changes_after_scores=False,new_financial_or_market_requests=0,new_dividend_action_requests=0,
  immutable_sqlite_snapshot=dict(path=str(snapshot),sha256=sha(snapshot)),orders=0,services_changed=False,goal_complete=False))
 print('VERIFIED_INPUT_REJECTION',snapshots,'snapshots;',native_nan_ratio,'NaN;0FA,0accounts,0benches')
if __name__=='__main__':main()
