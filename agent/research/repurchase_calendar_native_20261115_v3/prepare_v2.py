"""Consume the sealed native reviewed-source calendar;no account simulation."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,shutil

HERE=Path(__file__).resolve().parent
PARENT=HERE.with_name('repurchase_calendar_native_20261114_v2')
ROOT=HERE.parents[2]
def read(path):return json.loads(Path(path).read_text())
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def save(name,value):(HERE/name).write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main():
 assert not (HERE/'context.json').exists()
 protocol=read(HERE/'protocol.json');old_protocol=read(PARENT/'protocol.json')
 assert sha(PARENT/'protocol.json')==protocol['parent_protocol']['sha256']
 for key in ['notification','identity','clocks','execution','sizing','missing','account','target','promotion','no_rescue','cases']:assert protocol[key]==old_protocol[key],key
 review=Path(protocol['inputs']['source_reviews']['path'])
 assert sha(review/'evidence_manifest.json')==protocol['inputs']['source_reviews']['sha256']
 for path,digest in read(review/'evidence_manifest.json')['files'].items():assert sha(path)==digest,path
 assert read(review/'native_validation_process_receipt.json')['actual_exit_code']==0
 verified=read(review/'native_verification.json');assert verified['positive_notices_unchanged']==250 and verified['explicit_counterfactual_source_exclusions']==10 and verified['actual_historical_available_reviews']==0
 for path,digest in read(review/'implementation_freeze.json')['files'].items():assert sha(path)==digest,path
 prior=read(PARENT/'implementation_freeze_v2.json')
 allowed_changed={str(ROOT/'agent/backtest/loaders/sec_policy_documents.py'),str(ROOT/'agent/backtest/loaders/repurchase_calendar.py')}
 for path,digest in prior['owner_hashes'].items():
  if str(PARENT)in path:continue
  if path in allowed_changed:
   assert sha(review/'before_review_extension'/Path(path).name)==digest,path
  else:assert sha(path)==digest,path
 dependencies=dict(prior['input_hashes'])
 for path,digest in dependencies.items():assert sha(path)==digest,path
 for name in ['evidence_manifest.json','context_counterfactual.json','native_verification.json','reviews.json','relations.json','documents.json','checks.xml','prefix_checks.json']:
  dependencies[str(review/name)]=sha(review/name)
 owners={path:sha(path)for path in prior['owner_hashes']if str(PARENT)not in path}
 for relative in ['agent/backtest/loaders/issuer_repurchase_source_reviews.py','agent/tests/test_issuer_repurchase_source_reviews.py']:
  path=ROOT/relative;owners[str(path)]=sha(path)
 owners.update({str(path):sha(path)for path in HERE.glob('*.py')});owners[str(HERE/'protocol.json')]=sha(HERE/'protocol.json')
 save('implementation_freeze_v2.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),before_actual_native_accounts=True,owner_hashes=owners,input_hashes=dependencies))
 context=read(review/'context_counterfactual.json');old=read(PARENT/'context.json')
 assert context['notices']==old['notices']and not context['unplaced_uncertainty']
 assert context['counterfactual_review_clock']is True and not context['complete_news_coverage']
 assert sum(map(len,context['uncertainty'].values()))==5941
 shutil.copyfile(review/'context_counterfactual.json',HERE/'context.json')
 for name in ['source_records.json','baseline_runs.json']:shutil.copyfile(PARENT/name,HERE/name)
 save('prefix_checks.json',read(review/'prefix_checks.json'))
 save('prepared.json',dict(status='sealed_native_source_review_calendar_ready_for_actual_accounts',notifications=250,uncertain_updates=5941,unplaced_source_clocks=0,explicit_counterfactual_source_exclusions=10,actual_historical_available_reviews=0,source_corpus_records=6229,new_Registry_definitions=0,new_factor_analysis_calls=0,new_accounts=0,goal_complete=False))
 for path,digest in {**owners,**dependencies}.items():assert sha(path)==digest,path
 print('PREPARED_NATIVE_V3 source reviews10;positive250 unchanged;costs/policy/503quoteinputs unchanged')
if __name__=='__main__':main()
