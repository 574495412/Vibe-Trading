"""Local native admission for public SEC Form3/4/5 quarterly archive bytes.
No trading,return calculation,issuer-to-security inference or historical feed claim.
"""
from pathlib import Path
from urllib.parse import urlparse,urljoin
from html.parser import HTMLParser
import csv,hashlib,io,json,re,zipfile
import pandas as pd
from backtest.loaders._http import throttled_get

class SECInsiderAdmissionError(ValueError):pass


def official_quarter_urls(html):
 class Links(HTMLParser):
  def __init__(self):super().__init__();self.links={}
  def handle_starttag(self,tag,attrs):
   if tag!='a':return
   href=dict(attrs).get('href','');url=urljoin('https://www.sec.gov',href)
   match=re.search(r'/(20\d{2}q[1-4])_form345\.zip$',url)
   if match:
    valid_quarter_url(url)
    if match[1] in self.links and self.links[match[1]]!=url:raise SECInsiderAdmissionError('Conflicting SEC quarter links')
    self.links[match[1]]=url
 parser=Links();parser.feed(html);return parser.links


def valid_quarter_url(url):
 p=urlparse(url)
 if p.scheme!='https' or p.netloc!='www.sec.gov' or p.query or p.fragment or not re.fullmatch(r'/files/(?:structureddata|datastandardsinnovation)/data/insider-transactions-data-sets/20\d{2}q[1-4]_form345\.zip',p.path):raise SECInsiderAdmissionError('Original SEC quarterly archive URL required')
 return p.path.rsplit('/',1)[-1]


def validate_archive_bytes(payload,*,maximum_uncompressed=512*1024*1024):
 try:
  with zipfile.ZipFile(io.BytesIO(payload)) as z:
   names=z.namelist()
   if len(names)!=len(set(names)) or any('/' in n or '\\' in n or n in {'.','..'} for n in names):raise SECInsiderAdmissionError('Unique flat SEC archive members required')
   if sum(i.file_size for i in z.infolist())>maximum_uncompressed:raise SECInsiderAdmissionError('SEC archive exceeds admitted uncompressed size')
   if not {'SUBMISSION.tsv','NONDERIV_TRANS.tsv','REPORTINGOWNER.tsv'}<=set(names):raise SECInsiderAdmissionError('Required SEC source tables absent')
   if z.testzip() is not None:raise SECInsiderAdmissionError('SEC archive CRC mismatch')
   return {i.filename:i.file_size for i in z.infolist()}
 except (zipfile.BadZipFile,RuntimeError) as exc:raise SECInsiderAdmissionError('Invalid SEC quarterly archive') from exc


class SECInsiderArchiveClient:
 def fetch(self,url,path,*,maximum_bytes=64*1024*1024,timeout=30.):
  name=valid_quarter_url(url);path=Path(path);receipt=path.with_suffix(path.suffix+'.receipt.json')
  if path.name!=name:raise SECInsiderAdmissionError('Archive filename must match declared quarter URL')
  if path.exists() or receipt.exists():
   if not path.exists() or not receipt.exists():raise SECInsiderAdmissionError('Incomplete retained source capture;use a new explicit attempt path')
   r=json.loads(receipt.read_text());payload=path.read_bytes()
   if r.get('status')!='CAPTURED' or r.get('url')!=url or hashlib.sha256(payload).hexdigest()!=r.get('sha256'):raise SECInsiderAdmissionError('Immutable SEC archive receipt/hash mismatch')
   validate_archive_bytes(payload);return r
  path.parent.mkdir(parents=True,exist_ok=True);record=dict(url=url,path=str(path),historical_source_vintage_certified=False);body=bytearray();response=None
  try:
   response=throttled_get(url,host_key='sec_insider_archives',min_interval=1.,headers={'User-Agent':'Vibe-Trading/0.1.18 public research'},timeout=timeout,stream=True)
   record['http_status']=response.status_code
   if response.status_code!=200:
    for chunk in response.iter_content(8192):
     body.extend(chunk[:max(0,65536-len(body))])
     if len(body)>=65536:break
    raise SECInsiderAdmissionError('Non-200 SEC archive;no retry or identity rotation')
   if getattr(response,'url',url)!=url:valid_quarter_url(response.url)
   for chunk in response.iter_content(65536):
    if len(body)+len(chunk)>maximum_bytes:raise SECInsiderAdmissionError('SEC archive exceeds admitted compressed size')
    body.extend(chunk)
   payload=bytes(body);record['members']=validate_archive_bytes(payload);path.write_bytes(payload)
   record.update(status='CAPTURED',bytes=len(payload),sha256=hashlib.sha256(payload).hexdigest());return record
  except Exception as exc:
   failed=path.with_suffix(path.suffix+'.failed');failed.write_bytes(body);record.update(status='FAILED',error=str(exc),failed_body_path=str(failed),retained_bytes=len(body));raise
  finally:
   if response is not None:response.close()
   receipt.write_text(json.dumps(record,indent=2)+'\n')


TABLES={
 'SUBMISSION.tsv':['ACCESSION_NUMBER','FILING_DATE','DOCUMENT_TYPE','ISSUERCIK','ISSUERTRADINGSYMBOL','DATE_OF_ORIG_SUB'],
 'REPORTINGOWNER.tsv':['ACCESSION_NUMBER','RPTOWNERCIK','RPTOWNER_RELATIONSHIP'],
 'NONDERIV_TRANS.tsv':['ACCESSION_NUMBER','NONDERIV_TRANS_SK','SECURITY_TITLE','TRANS_DATE','TRANS_CODE','TRANS_SHARES','TRANS_PRICEPERSHARE','TRANS_ACQUIRED_DISP_CD','DIRECT_INDIRECT_OWNERSHIP']}
KEYS={'SUBMISSION.tsv':['ACCESSION_NUMBER'],'REPORTINGOWNER.tsv':['ACCESSION_NUMBER','RPTOWNERCIK'],'NONDERIV_TRANS.tsv':['ACCESSION_NUMBER','NONDERIV_TRANS_SK']}


def read_quarter(path):
 path=Path(path);payload=path.read_bytes();validate_archive_bytes(payload);tables={};columns={}
 with zipfile.ZipFile(io.BytesIO(payload)) as z:
  for name,required in TABLES.items():
   raw=z.read(name).decode('utf-8',errors='strict');reader=csv.reader(io.StringIO(raw),delimiter='\t');header=next(reader,None)
   if not header or len(header)!=len(set(header)) or not set(required)<=set(header):raise SECInsiderAdmissionError('Missing/duplicate SEC source columns:'+name)
   frame=pd.read_csv(io.StringIO(raw),sep='\t',dtype=str,keep_default_na=False,usecols=required)
   if frame[KEYS[name]].eq('').any().any() or frame.duplicated(KEYS[name]).any():raise SECInsiderAdmissionError('Missing/duplicate SEC source keys:'+name)
   if not frame.ACCESSION_NUMBER.str.fullmatch(r'\d{10}-\d{2}-\d{6}').all():raise SECInsiderAdmissionError('Malformed SEC filing accession')
   tables[name]=frame;columns[name]=header
 sub=tables['SUBMISSION.tsv'];keys=set(sub.ACCESSION_NUMBER)
 for name in ['REPORTINGOWNER.tsv','NONDERIV_TRANS.tsv']:
  if not set(tables[name].ACCESSION_NUMBER)<=keys:raise SECInsiderAdmissionError('Orphan SEC transaction/owner accession:'+name)
 return dict(tables=tables,source_sha256=hashlib.sha256(payload).hexdigest(),source_columns=columns)


def admitted_family(paths,*,require_receipts=True):
 """Join complete original filing tables without multiplying transactions by owners.

 Dates are an explicit end-of-filing-day plus1hour research clock,not historical
 first-seen. CodePincludes private purchases. Reported value has no certified
 currency. Amendments are retained separately and never silently overwrite history.
 """
 groups={name:[] for name in TABLES};provenance=[]
 for path in map(Path,paths):
  data=read_quarter(path)
  if require_receipts:
   receipt=json.loads(path.with_suffix(path.suffix+'.receipt.json').read_text())
   if receipt.get('status')!='CAPTURED' or receipt.get('sha256')!=data['source_sha256']:raise SECInsiderAdmissionError('Original SEC family receipt/hash required')
   if valid_quarter_url(receipt['url'])!=path.name:raise SECInsiderAdmissionError('SEC family quarter/receipt mismatch')
  provenance.append(dict(path=str(path),sha256=data['source_sha256']))
  for name,frame in data['tables'].items():groups[name].append(frame)
 joined={name:pd.concat(frames,ignore_index=True) for name,frames in groups.items()}
 for name,frame in joined.items():
  if frame.duplicated(KEYS[name]).any():raise SECInsiderAdmissionError('Cross-quarter duplicate source keys:'+name)
 sub=joined['SUBMISSION.tsv'].copy();owners=joined['REPORTINGOWNER.tsv'].copy();tx=joined['NONDERIV_TRANS.tsv'].copy()
 for frame,field in [(sub,'ISSUERCIK'),(owners,'RPTOWNERCIK')]:
  if not frame[field].str.fullmatch(r'\d{1,10}').all() or frame[field].astype('int64').le(0).any():raise SECInsiderAdmissionError('Known positive numeric SEC issuer/owner CIK required')
  frame[field]=frame[field].str.zfill(10)
 if owners.duplicated(['ACCESSION_NUMBER','RPTOWNERCIK']).any():raise SECInsiderAdmissionError('Duplicate owner identity after CIK normalization')
 try:
  sub['filing_date']=pd.to_datetime(sub.FILING_DATE,format='%d-%b-%Y',errors='raise')
 except (ValueError,TypeError) as exc:raise SECInsiderAdmissionError('Known SEC filing date required') from exc
 # End-of-day plus1hour preserves calendar identities across DST/weekends.
 end=sub.filing_date+pd.Timedelta(hours=23,minutes=59,seconds=59,milliseconds=999)
 sub['available_at']=end.dt.tz_localize('America/New_York',ambiguous='raise',nonexistent='raise').dt.tz_convert('UTC')+pd.Timedelta(hours=1)
 owner_sets=owners.groupby('ACCESSION_NUMBER').RPTOWNERCIK.agg(lambda x:tuple(sorted(x)))
 metadata=sub[['ACCESSION_NUMBER','ISSUERCIK','DOCUMENT_TYPE','filing_date','available_at','DATE_OF_ORIG_SUB']]
 merged=tx.merge(metadata,on='ACCESSION_NUMBER',how='left',validate='many_to_one')
 if merged.ISSUERCIK.isna().any():raise SECInsiderAdmissionError('Unknown cross-quarter transaction issuer')
 original=merged.loc[merged.DOCUMENT_TYPE.eq('4')&merged.TRANS_CODE.eq('P')].copy()
 original['owner_ids']=original.ACCESSION_NUMBER.map(owner_sets)
 # Preserve unknown/contradictory facts as explicit per-row uncertainty.
 from decimal import Decimal,InvalidOperation
 def positive(value):
  try:
   x=Decimal(value)
   return x if x.is_finite() and x>0 else None
  except (InvalidOperation,ValueError,TypeError):return None
 def date(value):
  try:return pd.to_datetime(value,format='%d-%b-%Y',errors='raise')
  except (ValueError,TypeError):return pd.NaT
 original['reported_quantity']=original.TRANS_SHARES.map(positive)
 original['reported_unit_price']=original.TRANS_PRICEPERSHARE.map(positive)
 original['transaction_date']=original.TRANS_DATE.map(date)
 reasons=[];values=[]
 for r in original.itertuples(index=False):
  reason=[]
  if r.TRANS_ACQUIRED_DISP_CD!='A':reason.append('coded_P_not_acquisition')
  if r.reported_quantity is None:reason.append('unknown_nonpositive_quantity')
  if pd.isna(r.transaction_date) or r.transaction_date>r.filing_date:reason.append('unknown_or_future_transaction_date')
  if not isinstance(r.owner_ids,tuple) or not r.owner_ids:reason.append('unknown_reporting_owner')
  reasons.append('|'.join(reason));values.append(str(r.reported_quantity*r.reported_unit_price) if r.reported_quantity is not None and r.reported_unit_price is not None else None)
 original['uncertainty_reason']=reasons;original['reported_value']=values
 original['value_currency_certified']=False
 amendments=sub.loc[sub.DOCUMENT_TYPE.eq('4/A')].copy()
 return dict(original_coded_P=original,amendments=amendments,submission=sub,owners=owners,
             counts=dict(submissions=len(sub),owners=len(owners),nonderivative_transactions=len(tx),original_form4_coded_P=len(original),form4_amendments=len(amendments),uncertain_coded_P_rows=int(original.uncertainty_reason.ne('').sum()),coded_P_unknown_value=int(original.reported_value.isna().sum()),joint_reporting_owner_coded_P_rows=int(original.owner_ids.map(lambda x:isinstance(x,tuple) and len(x)>1).sum())),
             provenance=provenance,historical_first_seen_certified=False,reported_value_currency_certified=False)
