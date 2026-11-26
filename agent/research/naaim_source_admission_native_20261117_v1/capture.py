"""Bounded official public-source intake, not an allocation or return engine."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,os,shutil
import requests
from bs4 import BeautifulSoup
from backtest.loaders._http import throttled_get

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
SOURCES={
 'official_index': 'https://naaim.org/programs/naaim-exposure-index/',
 'official_faq': 'https://naaim.org/programs/naaim-exposure-index/faqs/',
 'public_number': 'https://index.naaim.org/embeddable/number',
 'public_chart': 'https://index.naaim.org/embeddable/chart',
 'public_table': 'https://index.naaim.org/embeddable/table',
 'source_newsletter_2018': 'https://www.naaim.org/wp-content/uploads/2018/04/NAAIM_Active_Mgr_Mar-Apr2018_fnl.pdf',
}
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')


def main():
 assert not(HERE/'protocol.json').exists()
 owners=[ROOT/n for n in ['agent/src/skills/macro-analysis/SKILL.md','agent/src/skills/factor-research/SKILL.md',
         'agent/src/skills/strategy-dev-manager/SKILL.md','agent/src/tools/doc_reader_tool.py',
         'agent/backtest/loaders/_http.py','agent/backtest/loaders/cftc_positioning.py']]
 for path in owners:
  target=HERE/'owner_sources'/path.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,target)
 protocol=dict(frozen_at=datetime.now(timezone.utc).isoformat(),scope='Source/data feasibility before any trading hypothesis or account claim',
    before_any_direct_source_GET_or_native_state=True,prior_web_discovery_seen=True,sources=SOURCES,
    source_observations='Official current page says public3monthdelay/subscriberfullhistory;Wednesday is surveydate,not release clock;2018newsletter source currently404inbrowser',
    required_contract='Fulloriginal42USdecisionmonths2023Mar-2026Aug,datedweeklyvalues,provideridentity/measurement/version and conservativelyboundedpublicavailability;unknownpublication/historynotdateforwardfill',
    minimum_known_decisions=36,no_automatic_funded_strategy_on_date_coverage_only=True,
    no_economic_rule_selected=True,common_market_state_not_stock_Registry_alpha=True,
    native_path='Ifdata/sourceadmitted extend owningnativeinput module,validateavailabilitythenexplicitSignalEngine/hypothesis/config/backtest/link/SQLitebench;no externalNAV',
    current_native_version='0.1.18',head='915f2713e2d5476a26663c69f32c5a9a1d4bea64',
    owners={str(p):sha(p) for p in owners},resources=dict(minimum_free_bytes=300*1024**2,max_single_source_bytes=4*1024**2,max_total_source_bytes=16*1024**2,max_requests=6),
    access='Onlyalready-publishedpubliclinks;no signin/subscriptionpurchase/privateAPIorparameterchanges to exposecurrentrestricteddata',
    no_new_equity_SEC_dividend_action_requests=True,goal_CAGR=.5,goal_maximum_drawdown=-.25,goal_complete=False)
 save(HERE/'protocol.json',protocol)
 os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS']=str(HERE)
 from src.config.accessor import reset_env_config
 reset_env_config()
 from src.tools.doc_reader_tool import DocReaderTool
 receipts=[];documents=[];total=0
 for name,url in SOURCES.items():
  assert shutil.disk_usage(HERE).free>protocol['resources']['minimum_free_bytes']
  row=dict(name=name,url=url,requested_at=datetime.now(timezone.utc).isoformat());body=bytearray()
  try:
   with throttled_get(url,host_key='naaim_public_source',min_interval=1,timeout=30,stream=True) as response:
    row.update(status=response.status_code,final_url=response.url,content_type=response.headers.get('Content-Type'))
    for chunk in response.iter_content(65536):
     body.extend(chunk)
     if len(body)>protocol['resources']['max_single_source_bytes'] or total+len(body)>protocol['resources']['max_total_source_bytes']:
      raise ValueError('Frozen source-byte limit reached')
  except (requests.RequestException,ValueError) as error:row['error']=str(error)
  suffix='.pdf' if name=='source_newsletter_2018' and row.get('status')==200 and body.startswith(b'%PDF') else'.html'
  path=HERE/'references'/(name+suffix);path.write_bytes(body);total+=len(body)
  row.update(path=str(path),bytes=len(body),sha256=sha(path),completed_at=datetime.now(timezone.utc).isoformat(),complete='error' not in row)
  receipts.append(row);save(HERE/'source_receipts.json',receipts)
  if row.get('status') in [403,429]:raise RuntimeError('Source access rejection;receipt preserved,no alternate bypass')
  if row.get('status')!=200 or not row['complete']:continue
  if suffix=='.pdf':
   result=json.loads(DocReaderTool().execute(file_path=str(path)));documents.append(dict(name=name,result=result))
  else:
   soup=BeautifulSoup(bytes(body),'html.parser');text=soup.get_text('\n',strip=True)
   # The HTML itself remains SHA-pinned; reader receives complete human text,
   # not a lossy first15000-character excerpt or a web search summary.
   parts=[]
   for i,start in enumerate(range(0,len(text),12000)):
    q=HERE/'references'/f'{name}.part{i}.txt';q.write_text(text[start:start+12000])
    result=json.loads(DocReaderTool().execute(file_path=str(q)));assert result['status']=='ok' and not result['truncated']
    parts.append(dict(part=i,chars=len(text[start:start+12000]),result=result))
   documents.append(dict(name=name,parts=parts,chars=len(text),complete_text_parts=True,
      iframe_srcs=[n.get('src') for n in soup.find_all('iframe')],links=[a.get('href') for a in soup.find_all('a',href=True)]))
  save(HERE/'native_document_readback.json',documents)
  print('NAAIM_PUBLIC_SOURCE',name,row.get('status'),len(body),flush=True)
 for path,digest in protocol['owners'].items():assert sha(path)==digest,path
 print('NAAIM_SOURCE_INTAKE_COMPLETE',len(receipts),total,flush=True)

if __name__=='__main__':main()
