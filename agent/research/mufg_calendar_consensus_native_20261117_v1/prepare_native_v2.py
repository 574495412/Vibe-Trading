"""Run native publisher admission and common macro states, never stock IC."""
from datetime import datetime,timezone
from pathlib import Path
import importlib.util,json,os
import numpy as np
import pandas as pd
from bs4 import BeautifulSoup
from freeze_and_capture import HERE,ROOT,read,save,sha
from backtest.loaders.mufg_weekly_cpi import parse_mufg_weekly_cpi
from backtest.loaders.macro_surprises import FORECAST_FIELDS,admit_macro_surprises,monthly_macro_surprise_states
from src.tools.doc_reader_tool import DocReaderTool

def main():
 assert not(HERE/'runtime_v2').exists()
 p=read(HERE/'protocol.json');frozen=read(HERE/'implementation_freeze_v2.json')
 for path,digest in frozen['files'].items():assert sha(path)==digest,path
 for path,digest in p['inputs'].items():assert sha(path)==digest,path
 capture=read(HERE/'document_capture_v2.json');assert capture['complete']
 os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS']=str(HERE)
 from src.config.accessor import reset_env_config
 reset_env_config()
 out=HERE/'runtime_v2';out.mkdir();sources=out/'source_readback';sources.mkdir()
 forecasts=[];audits=[];unknown=[];doc_receipts=[]
 for item in capture['captures']:
  receipt=item['receipt'];path=Path(receipt['path'])
  assert sha(path)==receipt['sha256']
  if receipt.get('status')!=200 or receipt.get('final_url')!=item['source_url']or not receipt.get('complete',True):
   unknown.append(dict(reference_period=item['reference_period'],status='unknown_source_receipt'));continue
  body=path.read_bytes()
  # Source table text is supporting review, not a substitute for native parser.
  soup=BeautifulSoup(body,'html.parser')
  selected=soup.select('h1,.publication-header__details,table')
  text='\n'.join(node.get_text(' ',strip=True)for node in selected)
  txt=sources/(item['reference_period']+'.txt');txt.write_text(text+'\n')
  doc=json.loads(DocReaderTool().execute(file_path=str(txt)))
  assert doc['status']=='ok'and not doc['truncated'],doc
  doc_receipts.append(dict(reference_period=item['reference_period'],source_path=str(path),source_sha256=receipt['sha256'],result=doc))
  try:
   result=parse_mufg_weekly_cpi(body,item['source_url'],receipt['sha256'],
    reference_period=item['reference_period'],release_at=item['release_at'])
  except ValueError as error:
   unknown.append(dict(reference_period=item['reference_period'],status='unknown_parser_contract',reason=str(error)));continue
  audits.append(result)
  if result['forecast']is not None:forecasts.append(result['forecast'])
  else:unknown.append(dict(reference_period=item['reference_period'],status=result['status']))
 save(HERE/'native_doc_readback.json',doc_receipts)
 save(out/'source_admission.json',audits);save(out/'source_unknowns.json',unknown)
 forecast=pd.DataFrame(forecasts,columns=FORECAST_FIELDS);forecast.to_csv(out/'forecast_contract.csv',index=False)
 actual_path=next(Path(x)for x in p['inputs']if x.endswith('initial_release_contract.csv'))
 actuals=pd.read_csv(actual_path)
 args=dict(forecast_source_id=p['forecast_source_id'],forecast_statistic=p['forecast_statistic'],allow_unspecified_consensus=True)
 admitted=admit_macro_surprises(actuals,forecast,as_of='2026-09-30T23:59:59Z',**args)
 admitted.to_csv(out/'all_release_admission.csv',index=False)
 known=admitted[admitted.surprise_known];known.to_csv(out/'known_surprises.csv',index=False)
 baseline_path=next(Path(x)for x in p['inputs']if x.endswith('/baseline.csv'))
 decisions=pd.to_datetime(pd.read_csv(baseline_path,index_col=0).index)
 states=monthly_macro_surprise_states(actuals,forecast,decisions,series_id=p['primary_series'],**args)
 states.to_csv(out/'headline_surprise_states.csv',index=False)
 probes=[]
 for stop in [6,17,28,41]:
  cutoff=states.decision_at.iloc[stop];a=actuals.copy();f=forecast.copy()
  future_a=pd.to_datetime(a.available_at,utc=True)>cutoff
  future_f=pd.to_datetime(f.available_at,utc=True)>cutoff
  a.loc[future_a,'value']=-999999.;f.loc[future_f,'value']=999999.
  altered=monthly_macro_surprise_states(a,f,decisions[:stop+1],series_id=p['primary_series'],**args)
  truncated=monthly_macro_surprise_states(actuals[~future_a],forecast[~future_f],decisions[:stop+1],series_id=p['primary_series'],**args)
  for frame in [altered,truncated]:pd.testing.assert_frame_equal(states.iloc[:stop+1],frame,check_exact=True,check_dtype=False)
  probes.append(dict(cutoff=str(cutoff),state_row_comparisons=(stop+1)*2,future_actuals_changed=int(future_a.sum()),future_forecasts_changed=int(future_f.sum())))
 save(out/'causal_probes.json',probes)
 # Replay prior actual FactSet inputs with the exact old owner and default args.
 old_path=HERE/'prior_owner_sources/macro_surprises.py'
 spec=importlib.util.spec_from_file_location('prior_mufg_macro_owner',old_path);old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
 prior_forecasts=HERE.parent/'factset_cpi_window_native_20261116_v2/runtime_v4/forecast_contract.csv'
 original_forecasts=pd.read_csv(prior_forecasts)
 prior_args=dict(forecast_source_id='FactSet',forecast_statistic='median')
 old_admission=old.admit_macro_surprises(actuals,original_forecasts,as_of='2026-09-30T23:59:59Z',**prior_args)
 new_admission=admit_macro_surprises(actuals,original_forecasts,as_of='2026-09-30T23:59:59Z',**prior_args)
 pd.testing.assert_frame_equal(old_admission,new_admission,check_exact=True)
 previous_states=old.monthly_macro_surprise_states(actuals,original_forecasts,decisions,series_id='CORE_CPI_YOY',**prior_args)
 current_states=monthly_macro_surprise_states(actuals,original_forecasts,decisions,series_id='CORE_CPI_YOY',**prior_args)
 pd.testing.assert_frame_equal(previous_states,current_states,check_exact=True)
 save(out/'original_default_compatibility.json',dict(prior_owner_sha256=sha(old_path),forecast_source_sha256=sha(prior_forecasts),
  forecast_rows=len(original_forecasts),release_rows=len(old_admission),decision_rows=len(previous_states),
  old_actual_default_admission_and_states_exact=True,original_FactSet_source_unchanged=True))
 hot=states.state_known&states.risk_high.eq(True);cool=states.state_known&states.risk_high.eq(False)
 counts=dict(known_decisions=int(states.state_known.sum()),hot=int(hot.sum()),cool=int(cool.sum()),unknown_decisions=int((~states.state_known).sum()))
 gate=p['input_gate'];passed=counts['known_decisions']>=gate['known_decisions_gte']and counts['hot']>=gate['hot_gte']and counts['cool']>=gate['cool_gte']
 result=dict(completed_at=datetime.now(timezone.utc).isoformat(),status='native_input_support_passed_accounts_pending'if passed else'native_input_support_rejected',
  source_selected_documents=len(capture['captures']),source_forecasts=len(forecast),source_parser_calls=len(capture['captures']),
  native_doc_reader_calls=len(doc_receipts),all_account_decisions=42,**counts,input_gate=gate,input_gate_passed=bool(passed),
  actual_admitted_release_pairs=int(admitted.surprise_known.sum()),actual_monthly_native_calls=9,
  internal_pairing_calls_from9monthly=234,standalone_new_admission_calls=1,
  additional_old_new_compatibility_admission_calls=2,additional_old_new_monthly_calls=2,
  prefix_state_row_comparisons=192,new_Registry_definitions=0,native_FA_calls=0,
  common_macro_state_not_stock_alpha=True,new_native_accounts=0,new_actual_benches=0,
  calendar_cagr=None,max_drawdown=None,independent_OOS=False,goal_complete=False,orders=0,services_changed=False)
 save(HERE/'input_results.json',result)
 if passed:
  raise RuntimeError('Inputpassed;conditionalnativeaccountintegrationmustcompletebeforeclaimingresearchdone')
 save(HERE/'results.json',result)
 print('INPUT_RESULT',result,flush=True)
 for path,digest in frozen['files'].items():assert sha(path)==digest,path

if __name__=='__main__':main()
