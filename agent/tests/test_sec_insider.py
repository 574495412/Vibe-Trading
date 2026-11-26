"""Native archive admission contracts;no live network in tests."""
import csv,io,zipfile,json
from pathlib import Path
import pytest
import backtest.loaders.sec_insider as owner

URL='https://www.sec.gov/files/structureddata/data/insider-transactions-data-sets/2023q1_form345.zip'
ACC='0000000001-23-000001'

def archive(changes=None):
 rows={
  'SUBMISSION.tsv':[dict(ACCESSION_NUMBER=ACC,FILING_DATE='03-JAN-2023',DOCUMENT_TYPE='4',ISSUERCIK='1',ISSUERTRADINGSYMBOL='A',DATE_OF_ORIG_SUB='')],
  'REPORTINGOWNER.tsv':[dict(ACCESSION_NUMBER=ACC,RPTOWNERCIK='2',RPTOWNER_RELATIONSHIP='DIRECTOR')],
  'NONDERIV_TRANS.tsv':[dict(ACCESSION_NUMBER=ACC,NONDERIV_TRANS_SK='1',SECURITY_TITLE='Common Stock',TRANS_DATE='02-JAN-2023',TRANS_CODE='P',TRANS_SHARES='10',TRANS_PRICEPERSHARE='20',TRANS_ACQUIRED_DISP_CD='A',DIRECT_INDIRECT_OWNERSHIP='D')]}
 if changes:changes(rows)
 result=io.BytesIO()
 with zipfile.ZipFile(result,'w',zipfile.ZIP_DEFLATED) as z:
  for name,records in rows.items():
   stream=io.StringIO();writer=csv.DictWriter(stream,fieldnames=owner.TABLES.get(name,['value']),delimiter='\t');writer.writeheader();writer.writerows(records);z.writestr(name,stream.getvalue())
 return result.getvalue()

class Response:
 def __init__(self,body,status=200):self.body=body;self.status_code=status;self.url=URL;self.closed=False
 def iter_content(self,n):
  for i in range(0,len(self.body),n):yield self.body[i:i+n]
 def close(self):self.closed=True


def test_capture_receipt_cache_and_selected_schema(tmp_path,monkeypatch):
 response=Response(archive());calls=[]
 def get(url,**kwargs):calls.append((url,kwargs));return response
 monkeypatch.setattr(owner,'throttled_get',get);p=tmp_path/'2023q1_form345.zip';client=owner.SECInsiderArchiveClient()
 first=client.fetch(URL,p);assert first['status']=='CAPTURED' and not first['historical_source_vintage_certified'] and response.closed
 assert client.fetch(URL,p)==first and len(calls)==1 and calls[0][1]['stream']
 data=owner.read_quarter(p);assert data['tables']['NONDERIV_TRANS.tsv'].TRANS_CODE.tolist()==['P']
 assert 'RPTOWNER_STREET1' not in data['tables']['REPORTINGOWNER.tsv']
 p.write_bytes(p.read_bytes()+b'corrupt')
 with pytest.raises(ValueError,match='hash mismatch'):client.fetch(URL,p)

@pytest.mark.parametrize('status',[403,429,500])
def test_denials_are_retained_without_retry_or_identity_rotation(tmp_path,monkeypatch,status):
 response=Response(b'error',status);calls=[]
 def get(url,**kwargs):calls.append(url);return response
 monkeypatch.setattr(owner,'throttled_get',get);p=tmp_path/'2023q1_form345.zip'
 with pytest.raises(ValueError,match='Non-200'):owner.SECInsiderArchiveClient().fetch(URL,p)
 receipt=json.loads(p.with_suffix('.zip.receipt.json').read_text());assert receipt['status']=='FAILED' and receipt['http_status']==status and len(calls)==1 and response.closed
 with pytest.raises(ValueError):owner.SECInsiderArchiveClient().fetch(URL,p)
 assert len(calls)==1 and p.with_suffix('.zip.failed').read_bytes()==b'error'


def test_stream_limit_invalid_zip_and_size_admission(tmp_path,monkeypatch):
 response=Response(archive());monkeypatch.setattr(owner,'throttled_get',lambda *a,**k:response)
 with pytest.raises(ValueError,match='compressed size'):owner.SECInsiderArchiveClient().fetch(URL,tmp_path/'2023q1_form345.zip',maximum_bytes=10)
 assert response.closed
 with pytest.raises(ValueError):owner.validate_archive_bytes(b'html')
 with pytest.raises(ValueError,match='uncompressed'):owner.validate_archive_bytes(archive(),maximum_uncompressed=1)

@pytest.mark.parametrize('change,match',[
 (lambda rows:rows['SUBMISSION.tsv'].append(rows['SUBMISSION.tsv'][0].copy()),'duplicate SEC source keys'),
 (lambda rows:rows['NONDERIV_TRANS.tsv'][0].update(ACCESSION_NUMBER='0000000003-23-000001'),'Orphan SEC'),
 (lambda rows:rows['REPORTINGOWNER.tsv'][0].update(ACCESSION_NUMBER='wrong'),'Malformed'),
])
def test_key_and_foreign_key_failures_preserve_unknown(tmp_path,change,match):
 p=tmp_path/'x.zip';p.write_bytes(archive(change))
 with pytest.raises(ValueError,match=match):owner.read_quarter(p)


def test_official_urls_do_not_guess_the_different_SEC_paths():
 latest=URL.replace('structureddata','datastandardsinnovation').replace('2023q1','2026q3')
 assert owner.official_quarter_urls(f'<a href="{URL}">old</a><a href="{latest}">new</a>')=={'2023q1':URL,'2026q3':latest}
 for url in [URL.replace('www.sec.gov','example.com'),URL+'?x=1',URL.replace('https:','http:')]:
  with pytest.raises(ValueError):owner.valid_quarter_url(url)
 with pytest.raises(ValueError,match='Conflicting'):owner.official_quarter_urls(f'<a href="{URL}">x</a><a href="{URL.replace("structureddata","datastandardsinnovation")}">y</a>')


def test_many_to_one_filing_join_does_not_multiply_joint_owner_trade_amount(tmp_path):
 def change(rows):rows['REPORTINGOWNER.tsv'].append(dict(ACCESSION_NUMBER=ACC,RPTOWNERCIK='3',RPTOWNER_RELATIONSHIP='TENPERCENTOWNER'))
 p=tmp_path/'fixture.zip';p.write_bytes(archive(change));family=owner.admitted_family([p],require_receipts=False);f=family['original_coded_P']
 assert len(f)==1 and f.reported_value.tolist()==['200'] and f.owner_ids.tolist()==[('0000000002','0000000003')]
 assert family['counts']['joint_reporting_owner_coded_P_rows']==1 and not family['reported_value_currency_certified']
 assert str(f.available_at.iloc[0])=='2023-01-04 05:59:59.999000+00:00'
 with pytest.raises(ValueError,match='Cross-quarter duplicate'):owner.admitted_family([p,p],require_receipts=False)


def test_amendments_unknown_prices_and_contradictions_are_not_silent_zero(tmp_path):
 def change(rows):
  rows['NONDERIV_TRANS.tsv'][0]['TRANS_PRICEPERSHARE']=''
 p=tmp_path/'fixture.zip';p.write_bytes(archive(change));f=owner.admitted_family([p],require_receipts=False)
 assert f['original_coded_P'].reported_value.iloc[0] is None and f['counts']['coded_P_unknown_value']==1
 def amend(rows):rows['SUBMISSION.tsv'][0]['DOCUMENT_TYPE']='4/A'
 p.write_bytes(archive(amend));f=owner.admitted_family([p],require_receipts=False)
 assert f['original_coded_P'].empty and len(f['amendments'])==1
 def invalid(rows):rows['NONDERIV_TRANS.tsv'][0].update(TRANS_ACQUIRED_DISP_CD='D',TRANS_DATE='04-JAN-2023')
 p.write_bytes(archive(invalid));f=owner.admitted_family([p],require_receipts=False)
 assert f['counts']['uncertain_coded_P_rows']==1 and f['original_coded_P'].uncertainty_reason.iloc[0]=='coded_P_not_acquisition|unknown_or_future_transaction_date'


def test_CIK_padding_does_not_create_two_reporting_people(tmp_path):
 def change(rows):rows['REPORTINGOWNER.tsv'].append(dict(ACCESSION_NUMBER=ACC,RPTOWNERCIK='0000000002',RPTOWNER_RELATIONSHIP='DIRECTOR'))
 p=tmp_path/'fixture.zip';p.write_bytes(archive(change))
 with pytest.raises(ValueError,match='after CIK normalization'):owner.admitted_family([p],require_receipts=False)


def test_source_year0024_is_preserved_unknown_without_guessing_2024(tmp_path):
 def change(rows):rows['NONDERIV_TRANS.tsv'][0]['TRANS_DATE']='23-MAY-0024'
 p=tmp_path/'fixture.zip';p.write_bytes(archive(change));family=owner.admitted_family([p],require_receipts=False)
 r=family['original_coded_P'].iloc[0]
 assert r.TRANS_DATE=='23-MAY-0024' and r.uncertainty_reason=='unknown_or_future_transaction_date'
 assert family['counts']['uncertain_coded_P_rows']==1
