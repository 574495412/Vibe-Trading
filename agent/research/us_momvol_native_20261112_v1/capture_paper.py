from datetime import datetime,timezone
from common import HERE,save,sha
from backtest.loaders._http import throttled_get
url='https://www.lsvasset.com/pdf/research-papers/Price-Momentum-Trad-Vol-2000.pdf'
r=throttled_get(url,host_key='momvol_reference',min_interval=1.,timeout=(10,30));body=r.content;assert len(body)<10000000
path=HERE/'runtime/sources/Lee_Swaminathan_2000.pdf';path.write_bytes(body)
save(HERE/'paper_receipt.json',dict(url=url,status=r.status_code,content_type=r.headers.get('Content-Type'),path=str(path),sha256=sha(path),retrieved_at=datetime.now(timezone.utc).isoformat(),read_as_original_paper_reference_only=True))
print('PAPER',r.status_code,len(body),flush=True)
