from common import HERE,read,save,sha
from backtest.loaders.sec_insider import SECInsiderArchiveClient,read_quarter
p=read(HERE/'input_protocol.json');client=SECInsiderArchiveClient();receipts=[]
assert not (HERE/'capture_2019_receipts.json').exists()
for q,url in p['additional_original_archives'].items():
 path=HERE/'runtime/archives_2019'/(q+'_form345.zip')
 try:
  receipt=client.fetch(url,path);data=read_quarter(path);receipts.append(dict(quarter=q,status='CAPTURED',receipt=receipt,table_rows={k:len(v) for k,v in data['tables'].items()}))
 except Exception as exc:
  receipts.append(dict(quarter=q,status='FAILED',error=str(exc)));save(HERE/'capture_2019_receipts.json',receipts);raise
 save(HERE/'capture_2019_receipts.json',receipts);print('CAPTURED',q,flush=True)
save(HERE/'capture_2019_completion.json',dict(captured=4,expected=4,input_protocol_sha256=sha(HERE/'input_protocol.json'),no_classifications_or_economic_results=True))
