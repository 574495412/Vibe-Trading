"""Actual native CFTC source/state admission and conditional account inputs."""
from copy import deepcopy
from datetime import datetime,timezone
from pathlib import Path
import json,os
import numpy as np
import pandas as pd
import yaml
from bs4 import BeautifulSoup
from common import HERE,ROOT,read,save,sha
from backtest.loaders.cftc_positioning import parse_legacy_cftc_archives,parse_cftc_special_publications,monthly_cftc_position_states

def main():
 assert not(HERE/'screen_summary.json').exists()and not(HERE/'runtime').exists()
 p=read(HERE/'protocol.json');frozen=read(HERE/'implementation_freeze.json')
 for path,digest in{**p['inputs'],**frozen['files']}.items():assert sha(path)==digest,path
 assert '14 passed'in(HERE/'tests_v2.log').read_text()
 os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS']=str(HERE)
 from src.config.accessor import reset_env_config
 reset_env_config()
 from src.tools.doc_reader_tool import DocReaderTool
 sources={r['name']:r for r in read(HERE/'source_receipts.json')}
 doc_receipts=[];source_parts=[]
 for key in ['qc_docs','cftc_index','cftc_announcements','cftc_schedule']:
  r=sources[key];assert sha(r['path'])==r['sha256']
  soup=BeautifulSoup(Path(r['path']).read_bytes(),'html.parser')
  node=soup.select_one('#doc-content'if key=='qc_docs'else'#content-container');assert node is not None
  text=node.get_text('\n',strip=True);chunks=[text[i:i+12000]for i in range(0,len(text),12000)]
  assert ''.join(chunks)==text
  for i,chunk in enumerate(chunks):
   path=HERE/'references'/f'{key}_fulltext_{i+1}.txt';path.write_text(chunk)
   result=json.loads(DocReaderTool().execute(file_path=str(path)));assert result['status']=='ok'and not result['truncated']
   doc_receipts.append(dict(original_source_url=r['url'],original_sha256=r['sha256'],part=i+1,parts=len(chunks),result=result))
  source_parts.append(dict(source=key,chars=len(text),parts=len(chunks),complete_text_reassembled_exact=True))
 save(HERE/'native_doc_readback.json',doc_receipts);save(HERE/'source_text_readback.json',source_parts)
 item=deepcopy(read(p['parent_prepared'])['markets']['US'])
 for path,digest in item['input_hashes'].items():assert sha(path)==digest,path
 for field in ['bridge','base_config']:assert sha(item[field])==item[field+'_sha256']
 labels=item['calendars']['monthly']['decisions'];decisions=pd.to_datetime(labels)
 assert len(decisions)==42
 positions=parse_legacy_cftc_archives(read(HERE/'download_receipts.json'),end_date=decisions[-1])
 r=sources['cftc_announcements']
 publications=parse_cftc_special_publications(Path(r['path']).read_bytes(),r['url'],r['sha256'])
 states=monthly_cftc_position_states(positions,publications,decisions)
 out=HERE/'runtime/inputs_recent';out.mkdir(parents=True)
 positions.to_csv(out/'positions.csv',index=False);publications.to_csv(out/'special_publications.csv',index=False)
 states.to_csv(out/'cftc_states.csv',index=False)
 probes=[]
 for stop in [6,20,32,41]:
  cutoff=decisions[stop];changed=positions.copy();future=changed.report_date>cutoff
  changed.loc[future,'noncommercial_net']=-99999999.
  special=publications.copy();later=special.report_date>cutoff
  special.loc[later,'publication_date_bound']=pd.Timestamp('2099-12-31')
  altered=monthly_cftc_position_states(changed,special,decisions[:stop+1])
  truncated=monthly_cftc_position_states(positions[~future],publications[~later],decisions[:stop+1])
  for frame in [altered,truncated]:pd.testing.assert_frame_equal(states.iloc[:stop+1],frame,check_exact=True,check_dtype=False)
  probes.append(dict(decision=str(cutoff.date()),state_row_comparisons=(stop+1)*2,
   future_position_dates_changed=int(future.sum()),future_report_publication_bounds_changed=int(later.sum()),
   scope='Processedpositions/futurereportbounds,not every rawhistoricalarchivevintage'))
 save(out/'causal_probes.json',probes)
 hot=states.state_known&states.risk_high.eq(True);cool=states.state_known&states.risk_high.eq(False)
 summary=dict(raw_weekly_observations=len(positions),raw_known_observations=int(positions.source_status.eq('known').sum()),
  special_publication_bounds=len(publications),monthly_decisions=42,known_states=int(states.state_known.sum()),
  hot_states=int(hot.sum()),cool_states=int(cool.sum()),unknown_states=int((~states.state_known).sum()),
  state_status_counts={str(k):int(v)for k,v in states.status.value_counts().items()},
  source_DocReader_calls=len(doc_receipts),source_parser_calls=5,special_publication_parser_calls=1,
  native_monthly_state_calls=9,prefix_state_row_comparisons=sum(r['state_row_comparisons']for r in probes),
  native_factor_analysis_calls=0,new_registry_factors=0,common_macro_state_not_stock_alpha=True,goal_complete=False)
 save(HERE/'screen_summary.json',summary)
 gate=p['minimum_support'];passed=(summary['known_states']>=gate['known_decisions_gte']and summary['hot_states']>=gate['hot_decisions_gte']and summary['cool_states']>=gate['cool_decisions_gte'])
 save(HERE/'input_admission.json',dict(passed=bool(passed),frozen_gate=gate,summary=summary))
 if not passed:
  save(HERE/'results.json',dict(status='native_input_support_rejected',input_verification=summary,new_accounts=0,new_benches=0,
   calendar_cagr=None,max_drawdown=None,goal_complete=False,orders=0,services_changed=False))
  print('CFTC_INPUT_REJECTED',summary,flush=True);return
 schedule=pd.read_csv(item['budget_path'],float_precision='round_trip');assert list(schedule.decision)==labels
 schedule['baseline']=schedule.adaptive
 schedule['cot_switch']=np.where(hot,.5,np.where(cool,1.,schedule.adaptive))
 schedule['full_control']=np.where(states.state_known,1.,schedule.adaptive)
 schedule.to_csv(out/'budget_schedule.csv',index=False)
 for name,field in [('data_bridge.yaml','bridge'),('base_config.json','base_config')]:
  (out/name).write_bytes(Path(item[field]).read_bytes())
 seed=Path(p['quote_storage_seed']);assert sha(seed/'data_bridge.yaml')==sha(out/'data_bridge.yaml')
 quotes=list((seed/'artifacts').glob('ohlcv_*.csv'))
 assert len(quotes)==len(yaml.safe_load((out/'data_bridge.yaml').read_text())['sources'])==503
 save(HERE/'storage_seed_admission.json',dict(seed=str(seed),source_bridge_exact=True,
  quote_hashes={str(path):sha(path)for path in quotes},new_prelinked_writer_files=0))
 item.update(bridge=str(out/'data_bridge.yaml'),bridge_sha256=sha(out/'data_bridge.yaml'),
  base_config=str(out/'base_config.json'),base_config_sha256=sha(out/'base_config.json'),
  budget_path=str(out/'budget_schedule.csv'),budget_sha256=sha(out/'budget_schedule.csv'),prior_run=str(seed),score_policy='baseline')
 save(out/'factor_receipts.json',[])
 dependencies=dict(p['inputs']);dependencies.update(frozen['files'])
 for r in read(HERE/'download_receipts.json'):dependencies[r['path']]=r['sha256']
 for path in list(out.glob('*'))+list(HERE.glob('*.py'))+[HERE/'implementation_freeze.json',HERE/'storage_seed_admission.json']:
  if path.is_file():dependencies[str(path)]=sha(path)
 (out/'protocol.json').write_bytes((HERE/'protocol.json').read_bytes())
 save(out/'prepared.json',dict(cohort='recent',protocol_sha256=sha(HERE/'protocol.json'),source_and_input_hashes=dependencies,markets={'US':item}))
 for path,digest in{**p['inputs'],**frozen['files']}.items():assert sha(path)==digest,path
 print('CFTC_PREPARED',summary,flush=True)

if __name__=='__main__':main()
