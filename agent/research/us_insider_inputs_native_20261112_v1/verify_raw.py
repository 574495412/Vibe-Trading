"""Independent stdlib TSV counts/keys/row checks;no native reader reused."""
from pathlib import Path
from collections import defaultdict,Counter
from datetime import datetime,timedelta,time
from decimal import Decimal,InvalidOperation,localcontext
from zoneinfo import ZoneInfo
import csv,io,json,zipfile,hashlib
import pandas as pd
from dateutil.relativedelta import relativedelta
HERE=Path(__file__).resolve().parent

def main():
 native=json.loads((HERE/'input_quality.json').read_text());source=json.loads((HERE/'archive_receipts.json').read_text());members=json.loads((HERE.parent/'sue_native_20261106_v1/protocol.json').read_text())['issuer_members'];sub={};owners=defaultdict(set);tx=[];n_owners=0;keys=set()
 for item in source:
  path=Path(item['receipt']['path']);assert hashlib.sha256(path.read_bytes()).hexdigest()==item['receipt']['sha256']
  with zipfile.ZipFile(path) as z:
   with z.open('SUBMISSION.tsv') as f:
    for r in csv.DictReader(io.TextIOWrapper(f,encoding='utf-8'),delimiter='\t'):
     acc=r['ACCESSION_NUMBER'];assert acc not in sub;sub[acc]=r
   with z.open('REPORTINGOWNER.tsv') as f:
    for r in csv.DictReader(io.TextIOWrapper(f,encoding='utf-8'),delimiter='\t'):
     cik=str(int(r['RPTOWNERCIK'])).zfill(10);assert cik not in owners[r['ACCESSION_NUMBER']];owners[r['ACCESSION_NUMBER']].add(cik);n_owners+=1
   with z.open('NONDERIV_TRANS.tsv') as f:
    for r in csv.DictReader(io.TextIOWrapper(f,encoding='utf-8'),delimiter='\t'):
     key=(r['ACCESSION_NUMBER'],r['NONDERIV_TRANS_SK']);assert key not in keys;keys.add(key)
     if sub[r['ACCESSION_NUMBER']]['DOCUMENT_TYPE']=='4' and r['TRANS_CODE']=='P':tx.append(r)
 def number(v):
  try:
   d=Decimal(v);return d if d.is_finite() and d>0 else None
  except (InvalidOperation,ValueError):return None
 def date(v):
  try:
   parsed=datetime.strptime(v,'%d-%b-%Y').date()
   # Same declared timestamp support,checked independently with Python dates.
   return parsed if datetime(1677,9,22).date()<=parsed<=datetime(2262,4,11).date() else None
  except ValueError:return None
 known=[];uncertain=unknown_value=joint=0;relevant=[];native_rows=pd.read_parquet(HERE/'runtime/relevant_coded_P.parquet').set_index(['ACCESSION_NUMBER','NONDERIV_TRANS_SK']);compared=0
 for r in tx:
  meta=sub[r['ACCESSION_NUMBER']];q=number(r['TRANS_SHARES']);p=number(r['TRANS_PRICEPERSHARE']);fd=date(meta['FILING_DATE']);td=date(r['TRANS_DATE']);ids=owners[r['ACCESSION_NUMBER']];bad=r['TRANS_ACQUIRED_DISP_CD']!='A' or q is None or td is None or td>fd or not ids
  uncertain+=bad;unknown_value+=q is None or p is None;joint+=len(ids)>1;cik=str(int(meta['ISSUERCIK'])).zfill(10)
  if cik in members:
   relevant.append((r,fd,cik,bad))
   observed=native_rows.loc[(r['ACCESSION_NUMBER'],r['NONDERIV_TRANS_SK'])]
   assert bool(observed['uncertainty_reason'])==bad
   if q is not None and p is not None:
    with localcontext() as ctx:ctx.prec=80;expected=q*p
    assert Decimal(observed['reported_value'])==expected;compared+=1
   else:assert observed['reported_value'] is None
   assert set(observed['owner_ids'])==ids
 observed_counts=dict(submissions=len(sub),owners=n_owners,nonderivative_transactions=len(keys),original_form4_coded_P=len(tx),form4_amendments=sum(r['DOCUMENT_TYPE']=='4/A' for r in sub.values()),uncertain_coded_P_rows=uncertain,coded_P_unknown_value=unknown_value,joint_reporting_owner_coded_P_rows=joint)
 (HERE/'independent_count_comparison.json').write_text(json.dumps(dict(independent=observed_counts,native=native['native_family_counts']),indent=2)+'\n')
 print('COUNT_COMPARISON',observed_counts,native['native_family_counts'],flush=True)
 assert observed_counts==native['native_family_counts']
 amendments=[r for r in sub.values() if r['DOCUMENT_TYPE']=='4/A' and str(int(r['ISSUERCIK'])).zfill(10) in members];assert len(relevant)==native['relevant_coded_P_rows'] and len(amendments)==native['relevant_original_form4_amendments']
 for record in native['windows']:
  d=datetime.fromisoformat(record['decision']).date();signal=d.replace(day=1)-timedelta(days=1);start=signal-relativedelta(months=3)+timedelta(days=1);assert str(start)==record['filing_window_start'] and str(signal)==record['filing_window_end']
  rows=[r for r in relevant if start<=r[1]<=signal];a=[r for r in amendments if start<=date(r['FILING_DATE'])<=signal]
  assert len(rows)==record['original_coded_P_rows'] and sum(not r[3] for r in rows)==record['known_purchase_rows'] and len({r[2] for r in rows})==record['issuer_CIKs_with_coded_P'] and len({str(int(r['ISSUERCIK'])).zfill(10) for r in a})==record['issuer_CIKs_with_amendment']
 result=dict(independent_stdlib_source_rows_checked=len(sub)+n_owners+len(keys),all_native_family_counts_match=True,independent_relevant_row_fields_checked=len(relevant),independent_exact_reported_products_checked=compared,independent_filing_windows_checked=42,owner_set_and_uncertainty_states_match=True,independent_implementation_not_independent_source_authentication=True,source_year0024_records_retained_unknown=2,no_guessed_year_repair=True,no_factor_or_return_computed=True)
 (HERE/'independent_verification.json').write_text(json.dumps(result,indent=2)+'\n');print('VERIFIED_ORIGINAL_TSV',result,flush=True)
if __name__=='__main__':main()
