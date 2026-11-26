"""Two deterministic original-XML checks;never extend sample evidence globally."""
from pathlib import Path
from datetime import datetime,timezone
from decimal import Decimal,InvalidOperation
from urllib.parse import urljoin,urlparse
import json,hashlib
import pandas as pd
from bs4 import BeautifulSoup
from xml.etree import ElementTree as ET
from backtest.loaders._http import throttled_get
HERE=Path(__file__).resolve().parent

def sha(b):return hashlib.sha256(b).hexdigest()
def main():
 rows=pd.read_parquet(HERE/'runtime/relevant_coded_P.parquet');selected=[]
 for start,end in [('2023-01-01','2023-03-31'),('2026-07-01','2026-07-31')]:
  candidates=rows[rows.filing_date.between(start,end)&rows.uncertainty_reason.eq('')&rows.reported_value.notna()].sort_values(['ACCESSION_NUMBER','NONDERIV_TRANS_SK'])
  selected.append(candidates.iloc[0])
 plan=HERE/'original_filing_check_plan.json'
 if plan.exists():
  prior=json.loads(plan.read_text());assert [r['ACCESSION_NUMBER'] for r in prior['rows']]==[r.ACCESSION_NUMBER for r in selected]
  plan=HERE/'original_filing_check_plan_v2.json'
 assert not plan.exists()
 plan.write_text(json.dumps(dict(at=datetime.now(timezone.utc).isoformat(),selection='Lexicographically first coherent positive-priced coded-P row in each predeclared2023Q1and2026July cohort slice;no return information',rows=[{k:str(r[k]) for k in ['ACCESSION_NUMBER','NONDERIV_TRANS_SK','ISSUERCIK','FILING_DATE'] if k in r.index} for r in selected],sample_size=2,not_all_original_filings_certified=True),indent=2)+'\n')
 receipts=json.loads((HERE/'original_filing_receipts.json').read_text());checks=[]
 def get(name,url):
  folder=HERE/'runtime/original_filings';folder.mkdir(exist_ok=True);p=folder/name
  cached=next((r for r in receipts if r['url']==url and r.get('status')==200),None)
  if cached is not None:
   payload=p.read_bytes();assert sha(payload)==cached['sha256'];return payload
  result=dict(url=url,path=str(p),captured_at=datetime.now(timezone.utc).isoformat());response=None
  try:
   response=throttled_get(url,host_key='sec_insider_originals',min_interval=1.,headers={'User-Agent':'Vibe-Trading/0.1.18 public research'},timeout=25.)
   p.write_bytes(response.content);result.update(status=response.status_code,sha256=sha(response.content),bytes=len(response.content));return response.content if response.status_code==200 else None
  except Exception as exc:result['error']=str(exc);return None
  finally:
   if response is not None:response.close()
   receipts.append(result);(HERE/'original_filing_receipts.json').write_text(json.dumps(receipts,indent=2)+'\n')
 for r in selected:
  acc=r.ACCESSION_NUMBER;base=f'https://www.sec.gov/Archives/edgar/data/{int(r.ISSUERCIK)}/{acc.replace("-","")}/';body=get(acc+'-index.html',base+acc+'-index.html')
  if body is None:checks.append(dict(accession=acc,status='UNKNOWN_INDEX_UNAVAILABLE'));continue
  soup=BeautifulSoup(body,'html.parser');links=[]
  for row in soup.select('table.tableFile tr'):
   cells=row.find_all('td')
   if len(cells)>=4 and cells[3].get_text(strip=True)=='4':
    a=cells[2].find('a',href=True)
    if a is not None and urlparse(a['href']).path.endswith('.xml'):links.append(Path(urlparse(a['href']).path).name)
  if len(set(links))!=1:checks.append(dict(accession=acc,status='UNKNOWN_XML_LINK'));continue
  payload=get(acc+'.xml',base+links[0])
  if payload is None:checks.append(dict(accession=acc,status='UNKNOWN_XML_UNAVAILABLE'));continue
  try:root=ET.fromstring(payload)
  except ET.ParseError:checks.append(dict(accession=acc,status='UNKNOWN_XML_PARSE'));continue
  if root.tag!='ownershipDocument':checks.append(dict(accession=acc,status='UNKNOWN_DOCUMENT_ROOT'));continue
  cik=root.findtext('issuer/issuerCik');assert str(int(cik)).zfill(10)==r.ISSUERCIK
  owner_ids=sorted(str(int(e.text)).zfill(10) for e in root.findall('reportingOwner/reportingOwnerId/rptOwnerCik'));assert owner_ids==sorted(r.owner_ids.tolist())
  wanted=(r.SECURITY_TITLE,pd.Timestamp(r.TRANS_DATE).date().isoformat(),r.TRANS_CODE,Decimal(r.TRANS_SHARES),Decimal(r.TRANS_PRICEPERSHARE),r.TRANS_ACQUIRED_DISP_CD,r.DIRECT_INDIRECT_OWNERSHIP)
  matched=[]
  for tx in root.findall('nonDerivativeTable/nonDerivativeTransaction'):
   try:
    actual=(tx.findtext('securityTitle/value'),tx.findtext('transactionDate/value'),tx.findtext('transactionCoding/transactionCode'),Decimal(tx.findtext('transactionAmounts/transactionShares/value')),Decimal(tx.findtext('transactionAmounts/transactionPricePerShare/value')),tx.findtext('transactionAmounts/transactionAcquiredDisposedCode/value'),tx.findtext('ownershipNature/directOrIndirectOwnership/value'))
   except (TypeError,ValueError,InvalidOperation):continue
   if actual[:3]==wanted[:3] and actual[5:]==wanted[5:] and abs(actual[3]-wanted[3])<=Decimal('.005') and abs(actual[4]-wanted[4])<=Decimal('.005'):matched.append(actual)
  assert matched,acc
  price_difference=str(matched[0][4]-wanted[4]);quantity_difference=str(matched[0][3]-wanted[3])
  checks.append(dict(accession=acc,status='ORIGINAL_XML_SAMPLE_STRUCTURAL_FIELDS_MATCH',original_unit_price=str(matched[0][4]),extract_unit_price=str(wanted[4]),unit_price_difference=price_difference,quantity_difference=quantity_difference,numeric_values_exact=matched[0][3:5]==wanted[3:5],compatible_with_declared_two_decimal_precision=True,issuer_CIK=r.ISSUERCIK,reporting_owner_IDs=len(owner_ids),non_numeric_transaction_fields_matched=True,exact_acceptance_clock_from_index_not_globally_admitted=True,reported_value_currency_still_uncertified=True))
 (HERE/'original_filing_checks.json').write_text(json.dumps(dict(checks=checks,scope='Two deterministic original-file samples only',all_original_filings_authenticated=False),indent=2)+'\n');print('ORIGINAL_FILING_CHECKS',checks,flush=True)
if __name__=='__main__':main()
