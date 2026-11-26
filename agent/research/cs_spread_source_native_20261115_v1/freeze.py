"""Freeze source capture and research rules before real feature evaluation."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,shutil,subprocess
from backtest.loaders._http import throttled_get
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main():
 assert not(HERE/'protocol.json').exists()
 commit='9f053398c4995651d822e90d81526d0644c6f3e5'
 paths=['Signals/pyCode/Predictors/BidAskSpread.py','Signals/pyCode/PrepScripts/corwin_schultz_edit.sas']
 save(HERE/'source_capture_plan.json',dict(before_source_requests=True,created_at=datetime.now(timezone.utc).isoformat(),commit=commit,paths=paths,new_market_or_financial_requests=0))
 ref=HERE.parent/'operating_indicators_source_native_20261114_v1/references';tree=json.loads((ref/'github_tree.json').read_text())['tree'];receipts=[]
 (HERE/'references').mkdir()
 for name in ['github_tree.json','SignalDoc.csv','LICENSE']:
  dst=HERE/'references'/name;shutil.copyfile(ref/name,dst);receipts.append(dict(kind='reuse',source=str(ref/name),path=str(dst),sha256=sha(dst)))
 for path in paths:
  entry=next(r for r in tree if r['path']==path);url=f'https://raw.githubusercontent.com/OpenSourceAP/CrossSection/{commit}/{path}'
  r=throttled_get(url,host_key='github_raw',min_interval=.5,timeout=40);r.raise_for_status();raw=r.content
  blob=hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest();assert blob==entry['sha']
  dst=HERE/'references'/Path(path).name;dst.write_bytes(raw)
  receipts.append(dict(kind='new_source',url=url,status=r.status_code,path=str(dst),sha256=sha(dst),git_blob_sha1=blob,captured_at=datetime.now(timezone.utc).isoformat()));save(HERE/'source_receipts.json',receipts)
 previous=json.loads((HERE.parent/'dollar_volume_source_native_20261115_v1/protocol.json').read_text())
 inputs=dict(previous['inputs'])
 inputs['labels']=dict(path=str(HERE.parent/'dollar_volume_source_native_20261115_v1/runtime_price_labels_v1/labels.csv'))
 inputs['labels']['sha256']=sha(inputs['labels']['path'])
 inputs['label_basis_receipt']=dict(path=str(HERE.parent/'dollar_volume_source_native_20261115_v1/runtime_price_labels_v1/basis_verification.json'))
 inputs['label_basis_receipt']['sha256']=sha(inputs['label_basis_receipt']['path'])
 for x in inputs.values():assert sha(x['path'])==x['sha256']
 p=dict(frozen_at=datetime.now(timezone.utc).isoformat(),head=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),before_real_features=True,
  factor_id='core_cs_highlow_spread_month',source_commit=commit,source_url=receipts[-2]['url'],inputs=inputs,baseline_runs=previous['baseline_runs'],
  source_definition='SAS additive overnight range adjustment;two-session beta/gamma alpha;daily SPREAD_0=max(2*tanh(alpha/2),0);monthly arithmetic mean with at least12 finite pairs',
  source_direction=1,source_quality='Pinned OpenSourceAP SignalDoc2_fair:originalAmihudMendelson1986usedFitchquotes;CSestimator is source replacement,not original quote replication',
  source_differences=['Public fixed2022US495 current-vintage nominal OHLC/share volumes,notCRSP','No bid/ask-average flags or stale-range imputation;bad bars and their pairs stay unknown','Known nonordinary source-month or prior-session events invalidate monthly feature;no new event requests','Complete XNYS decision month required;minimum12pair source threshold retained','First publication/vintage and full event completeness not certified;not observed quote/capacity/fees'],
  labels='Verified nominal price returns excluding all cash dividends,to actual followingXNYSmonthend,19-23sessions;do not reuse original mislabeled total-return targets',
  gate=previous['gate'],conditional_strategy=previous['conditional_strategy'],no_rescue=previous['no_rescue'],target=previous['target'],
  novelty='CS nonlinear highlow/overnight estimator and source positive spread-premium direction;not EDGE kernel or a retuned EDGE window/sign;dedup against available cached peers',
  native_workflow='Local native loader -> Registry -> real factor_analysis/all+halves -> conditional SignalEngine/backtest/link/actualSQLitebench',new_market_or_financial_requests=0)
 save(HERE/'protocol.json',p);print('FROZEN_CS_SPREAD',sha(HERE/'protocol.json'),flush=True)
if __name__=='__main__':main()
