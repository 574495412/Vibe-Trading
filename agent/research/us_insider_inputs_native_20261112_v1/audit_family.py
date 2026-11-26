"""Native input-family audit only;no ranking,forward labels or trading account."""
from pathlib import Path
from datetime import datetime,timezone
from collections import Counter
import hashlib,json
import pandas as pd
from backtest.loaders.sec_insider import admitted_family
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):p.write_text(json.dumps(x,indent=2)+'\n')
def main():
 capture=json.loads((HERE/'archive_receipts.json').read_text());assert len(capture)==16 and all(r['status']=='CAPTURED' for r in capture)
 paths=[Path(r['receipt']['path']) for r in capture];members_path=HERE.parent/'sue_native_20261106_v1/protocol.json';members=json.loads(members_path.read_text())['issuer_members'];prepared_path=HERE.parent/'clenow_pxd_completion_native_20261112_v1/runtime/inputs_recent/prepared.json';prepared=json.loads(prepared_path.read_text());dates=prepared['markets']['US']['calendars']['monthly']['decisions']
 plan=HERE/'family_audit_plan.json';assert not plan.exists()
 save(plan,dict(at=datetime.now(timezone.utc).isoformat(),scope='Native original Form4 coded-P input quality and42filing-window coverage counts;no factor ranks,return labels,account or hypothetical performance',clock='Filing date end-of-day America/New_York+1h;conditional reconstruction,not SEC acceptance or historical first-seen',source_window='Prior-calendar-month-end minus3calendar months plus1day through prior month end,inclusive;paper code matched filingDate,not transactionDate',amendments='Preserve4/Aseparately;do not overwrite originals or double count amended transactions;downstream requires explicit unknown/reconciliation rule',joint_owners='Native transaction joins many-to-one;owner sets kept separate. Multiple reporting IDs are not independent purchases',value_units='Reported share*unit_price only;currency not certified by extract,do not call dollar-comparable input admitted',dependencies={str(p):sha(p) for p in paths+[members_path,prepared_path,ROOT/'agent/backtest/loaders/sec_insider.py',ROOT/'agent/tests/test_sec_insider.py',Path(__file__)]}))
 family=admitted_family(paths);purchases=family['original_coded_P'];amendments=family['amendments'];sub=family['submission'];issuer_ciks=set(members)
 relevant=purchases[purchases.ISSUERCIK.isin(issuer_ciks)].copy();amend=amendments[amendments.ISSUERCIK.isin(issuer_ciks)].copy();records=[]
 for day in dates:
  decision=pd.Timestamp(day);signal=decision.to_period('M').start_time-pd.Timedelta(days=1);start=signal-pd.DateOffset(months=3)+pd.Timedelta(days=1)
  inside=relevant[relevant.filing_date.between(start,signal)];changed=amend[amend.filing_date.between(start,signal)]
  known=inside.uncertainty_reason.eq('');latest=max(inside.available_at.max(),changed.available_at.max()) if len(inside) and len(changed) else inside.available_at.max() if len(inside) else changed.available_at.max()
  if pd.notna(latest):assert latest<pd.Timestamp(decision).tz_localize('America/New_York')
  records.append(dict(decision=day,source_signal_month_end=str(signal.date()),filing_window_start=str(start.date()),filing_window_end=str(signal.date()),original_coded_P_rows=len(inside),known_purchase_rows=int(known.sum()),issuer_CIKs_with_coded_P=int(inside.ISSUERCIK.nunique()),issuer_CIKs_with_uncertain_rows=int(inside.loc[~known,'ISSUERCIK'].nunique()),issuer_CIKs_with_amendment=int(changed.ISSUERCIK.nunique()),latest_modeled_disclosure_availability=latest.isoformat() if pd.notna(latest) else None))
 # Explicitly retain information needed by the next native input contract.
 wanted=['ACCESSION_NUMBER','NONDERIV_TRANS_SK','ISSUERCIK','filing_date','available_at','SECURITY_TITLE','TRANS_DATE','TRANS_CODE','TRANS_SHARES','TRANS_PRICEPERSHARE','TRANS_ACQUIRED_DISP_CD','DIRECT_INDIRECT_OWNERSHIP','owner_ids','uncertainty_reason','reported_value','value_currency_certified']
 relevant[wanted].to_parquet(HERE/'runtime/relevant_coded_P.parquet',index=False);amend.to_parquet(HERE/'runtime/relevant_amendments.parquet',index=False)
 title_counts=relevant.SECURITY_TITLE.value_counts().to_dict();reason_counts=relevant.uncertainty_reason.value_counts().to_dict()
 result=dict(scope='INPUT_AUDIT_NOT_PREDICTIVE_OR_RETURN_EVIDENCE',native_family_counts=family['counts'],captured_original_quarters=16,compressed_archive_bytes=sum(p.stat().st_size for p in paths),cross_quarter_source_keys_unique=True,transaction_join_no_owner_multiplication=True,relevant_fixed2022_issuer_CIKs=len(issuer_ciks),relevant_coded_P_rows=len(relevant),relevant_original_form4_amendments=len(amend),relevant_uncertainty_reasons=reason_counts,security_title_counts=title_counts,windows=records,historical_source_vintage_certified=False,exact_SEC_acceptance_timestamps_obtained=False,reported_value_currency_certified=False,complete_semantic_common_share_mapping=False,amendment_reconciliation_complete=False,new_factor_registrations=0,new_factor_analysis_calls=0,new_return_labels=0,new_native_accounts=0,new_initial_benches=0,goal_complete=False,production_eligible=False,orders_submitted=0,services_changed=0,provenance=family['provenance'])
 save(HERE/'input_quality.json',result);print('AUDITED_FORM4_INPUTS',family['counts'],'relevant',len(relevant),'42windows;no factor/return claim',flush=True)
if __name__=='__main__':main()
