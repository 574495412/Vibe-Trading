"""Pin reference inputs before native feature evaluation; no account simulator."""
import hashlib,json,shutil,subprocess
from pathlib import Path
from datetime import datetime,timezone
from backtest.loaders._http import throttled_get
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main():
 assert not(HERE/'protocol.json').exists()
 save(HERE/'initial_capture_error.json',dict(actual_exit_code=1,error="throttled_get missing required host_key/min_interval; argument binding failed before HTTP",new_HTTP_requests=0,features_computed=0))
 ref=HERE.parent/'operating_indicators_source_native_20261114_v1/references'
 tree=json.loads((ref/'github_tree.json').read_text())['tree'];commit='9f053398c4995651d822e90d81526d0644c6f3e5';receipts=[]
 for name in ['github_tree.json','SignalDoc.csv','LICENSE']:
  src=ref/name;dst=HERE/'references'/name
  assert dst.read_bytes()==src.read_bytes()
  receipts.append(dict(kind='cached_reuse',source=str(src),path=str(dst),sha256=sha(dst)))
 for path in json.loads((HERE/'source_capture_plan.json').read_text())['paths']:
  entry=next(x for x in tree if x['path']==path);url=f'https://raw.githubusercontent.com/OpenSourceAP/CrossSection/{commit}/{path}'
  response=throttled_get(url,host_key='github_raw',min_interval=.5,timeout=40);response.raise_for_status();raw=response.content
  git=hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest();assert git==entry['sha']
  dst=HERE/'references'/Path(path).name;dst.write_bytes(raw)
  receipts.append(dict(kind='new_source',url=url,status=response.status_code,path=str(dst),sha256=sha(dst),git_blob_sha1=git,captured_at=datetime.now(timezone.utc).isoformat()))
  save(HERE/'source_receipts.json',receipts)
 inputs={
  'nominal':HERE.parent/'broad_price_units_20261105_v1/nominal_price_candidates.parquet',
  'volume':HERE.parent/'github_candidates_data_20261110_v2/runtime/restored_volume_v1/volume.csv',
  'volume_receipt':HERE.parent/'github_candidates_data_20261110_v2/restored_volume.json',
  'baseline':HERE.parent/'us_momrev_native_20261113_v1/runtime/inputs_recent/baseline.csv',
  'labels':HERE.parent/'us_momrev_native_20261113_v1/runtime/inputs_recent/labels.csv',
  'peer_catalog':HERE.parent/'cash_productivity_source_native_20261114_v1/runtime/analysis/deduplication.json'}
 accounts=json.loads((HERE.parent/'us_momrev_bridge_native_20261113_v2/runtime/accounts_v1/accounts.json').read_text())
 bases={cost:next(r['run_dir']for r in accounts if r['key']==f'recent_monthly_baseline_{cost}_zero')for cost in ['standard','stress']}
 inputs['base_config']=Path(bases['standard'])/'config.json'
 p=dict(frozen_at=datetime.now(timezone.utc).isoformat(),head=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),source_commit=commit,source_url=receipts[-2]['url'],factor_id='core_neg_dollar_volume_lag2',before_features_and_native_analysis=True,
  inputs={k:dict(path=str(v),sha256=sha(v))for k,v in inputs.items()},baseline_runs=bases,
  formula='-log(monthly_total_nominal_share_volume[m-2]*abs(monthend_nominal_close[m-2]))',source_direction=-1,
  source_paper='Brennan,Chordia,Subrahmanyam1998 via pinned OpenSourceAP;full paper unread',
  source_differences=['Fixed2022US495 public current-vintage quotes,not CRSP entire common-stock universe','Nominal share-volume unit may differ from CRSP by common constant;log ranks invariant','Require complete XNYS source-month positive volume/price and no known nonordinary events;no filling','No new financial/dividend/corporate-action requests;cached history not original first-seen certification'],
  labels='Actual next XNYS monthend price return labels,19-23 sessions;not fixed21;original eligibility',
  gate=dict(minimum_stocks_each_date=50,ic_mean_gt=.03,ir_gt=.5,positive_ratio_gt=.55,valid_dates_all_first_second=[24,12,12],dedup_mean_abs_pearson_gt=.99,dedup_min_dates=20,dedup_min_stocks=30),
  conditional_strategy='Only on passing all gates:75%original baseline rank+25%new-factor rank,same availability control,original monthlyTop10drop1/adaptive budget,actual standard/stress native accounts',
  no_rescue='No sign,window,lag,threshold,cost,weight changes after outcomes;retain failure',target=dict(net_calendar_cagr_min=.5,max_drawdown_max=.25),
  macro_source_admission=dict(pre_fomc='Original24h preannouncement window needs intraday quotes;not available from daily cache;no fake exact replication',existing_fomc_cycle='Already rejected,not retuned',primary_reference='https://libertystreeteconomics.newyorkfed.org/2018/11/the-pre-fomc-announcement-drift-more-recent-evidence/'))
 save(HERE/'protocol.json',p)
 print('SOURCE_AND_PROTOCOL_FROZEN',sha(HERE/'protocol.json'),flush=True)
if __name__=='__main__':main()
